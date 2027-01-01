#!/usr/bin/env python3
"""Synthetic physical frame checks for Design #51, Specs 04 A3 and 07 K2.

Run with python3 -B scripts/model-takeover.py. Hardware outcomes are inputs.
Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
"""
from dataclasses import dataclass, replace

PAGE = 4096
LIMIT = 2**64 // PAGE
HIGH = 2**32 // PAGE
WINDOW = range(0x400, 0x800)
DEST = frozenset(range(0x401, 0x604))
READY = {"stack", "exceptions", "translations", "drained", "confined", "test retired"}
RETIRED = {"last reader", "CPU", "translations", "pins", "device", "drained", "confined"}


class Refusal(Exception):
    """First unmet prerequisite in this example."""


def need(condition, reason):
    if not condition:
        raise Refusal(reason)


def refused(reason, operation, *args, **kwargs):
    try:
        operation(*args, **kwargs)
    except Refusal as failure:
        assert str(failure) == reason, (reason, str(failure))
        return
    raise AssertionError(f"accepted despite {reason}")


def pages(size):
    return (size + PAGE - 1) // PAGE


def array_bytes(count):
    need(0 < count <= LIMIT, "frame count")
    return count + 16 * ((count + 63) // 64)


def physical(banks, index):
    for bank in banks:
        if 0 <= index < len(bank):
            return bank.start + index
        index -= len(bank)
    raise Refusal("index")


def compact(banks, frame):
    first = 0
    for bank in banks:
        if frame in bank:
            return first + frame - bank.start
        first += len(bank)
    raise Refusal("gap")


def covered(banks):
    end = 0
    for bank in banks:
        need(bank.step == 1 and end <= bank.start < bank.stop <= LIMIT, "range")
        end = bank.stop
    return frozenset().union(*banks)


class Inventory:
    """Import named claims. Issue reservations local to this inventory."""

    def __init__(self, banks, installed, excluded, claims, observed, ready=READY):
        managed = covered(banks)
        withheld = covered(excluded)
        need(not managed & withheld and managed | withheld == installed, "coverage")
        need(claims == observed, "live claims")
        free = managed
        for name, held in claims.items():
            need(type(name) is str and name not in {"arrays", "excluded"}, "claim key")
            need(held <= free, "conflict")
            free = free - held
        need(ready >= READY, "takeover")
        count = pages(array_bytes(len(managed)))
        # The examples precharge the directory and page tables in live claims.
        candidates = sorted(free.difference(WINDOW))
        need(len(candidates) >= count, "metadata")
        prefix = candidates[:count]
        self.mapping = dict(enumerate(prefix))  # consecutive kernel virtual pages
        backing = frozenset(self.mapping.values())
        need(len(backing) == count and backing <= free, "mapping")
        self.free = free - backing
        self.owners = {name: frozenset(held) for name, held in claims.items()}
        self.owners.update(arrays=backing, excluded=withheld)
        self.issuer = object()
        self.output = None
        self.serial = 0

    def snapshot(self):
        return self.free, self.owners.copy(), self.output, self.serial, self.mapping.copy()

    def reserve(self, owner, count, *, outside=False):
        need(type(owner) is str, "owner")
        choices = self.free.difference(WINDOW) if outside else self.free
        need(0 < count <= len(choices), "capacity")
        chosen = frozenset(sorted(choices)[:count])
        self.serial += 1
        key = (owner, self.serial, self.issuer)
        self.free -= chosen
        self.owners[key] = chosen
        self.output = key, tuple(sorted(chosen))
        return key

    def release(self, key, verified=frozenset()):
        releasable = isinstance(key, tuple) or key in {"workspace", "device", "source"}
        need(releasable and key in self.owners, "reservation")
        need(verified >= RETIRED, "retirement")
        self.free |= self.owners.pop(key)


def unchanged(book, reason, operation, *args, **kwargs):
    before = book.snapshot()
    refused(reason, operation, *args, **kwargs)
    assert book.snapshot() == before


def pressure(count=32768, held=False, sparse=False, subset=False, extra=0, pins=frozenset()):
    """The last 8 frames in A are free. Keep three short runs for the arrays."""
    banks = (range(count),)
    excluded = ()
    if sparse:
        banks = (range(16384), range(HIGH, HIGH + count - 16384))
    if subset:
        banks, excluded = (range(32768),), (range(32768, count),)
    installed = covered(banks + excluded)

    def span(start, end):
        return frozenset(physical(banks, i) for i in range(start, end))

    claims = {"reserved": span(0, 2300),
              "live": span(2304, 2305) | span(2308, 2309) | span(2312, 32728),
              "recovery": span(32728, 32760)}
    if held:
        claims["device"] = span(32767, 32768)
    if extra:
        claims["larger map"] = span(32760, 32760 + extra)
    # A second hold on the same backing costs no additional frame. Withhold
    # every newly pinned candidate before choosing even the first array page.
    need(pins <= installed, "pin")
    additional = pins.difference(covered(excluded), *claims.values())
    if additional:
        claims["pins"] = additional
    return Inventory(banks, installed, excluded, claims, claims)


def partition(book, installed):
    remaining = set(installed)
    for frames in book.owners.values():
        assert frames <= remaining
        remaining.difference_update(frames)
    assert book.free == remaining


def reservations():
    banks = (range(4096),)
    ram = frozenset(range(4096))
    for name in ("arrays", "excluded", ("kernel", 1)):
        claims = {name: frozenset({3000})}
        refused("claim key", Inventory, banks, ram, (), claims, claims.copy())
        assert claims == {name: {3000}}

    claims = {"kernel": frozenset({3000})}
    old = Inventory(banks, ram, (), claims, claims.copy())
    stale = old.reserve("kernel", 1)
    old.release(stale, RETIRED)
    book = Inventory(banks, ram, (), claims, claims.copy())
    partition(book, ram)
    key = book.reserve("kernel", 1)
    partition(book, ram)
    assert key[:2] == stale[:2] and book.owners["kernel"] == {3000}
    unchanged(book, "reservation", book.release, stale, RETIRED)
    unchanged(book, "reservation", book.release, ("another", *key[1:]), RETIRED)
    unchanged(book, "owner", book.reserve, [], 1)
    book.release(key, RETIRED)
    partition(book, ram)
    assert book.owners["kernel"] == {3000}
    print("claim names, reservation scope and full physical coverage checked")


def balances():
    # Independent physical intervals from the input layout. No subtraction of
    # model totals to obtain expected pages. Every frame must occur exactly once.
    stripes = [*range(2300, 2304), *range(2305, 2308), *range(2309, 2312)]
    cases = [
        ("A", {}, 32768, 40960, 2300, range(32760, 32768)),
        ("B", dict(held=True), 32768, 40960, 2301, range(32760, 32767)),
        ("C", dict(count=49152, held=True), 49152, 61440, 2301,
         [32765, 32766, *range(32768, 49152)]),
        ("round", dict(count=32769), 32769, 40977, 2300, range(32761, 32769)),
        ("sparse", dict(sparse=True), 32768, 40960, 2300, range(HIGH + 16376, HIGH + 16384)),
        ("subset", dict(count=49152, subset=True), 32768, 40960, 2300, range(32760, 32768)),
    ]
    for name, options, count, size, held, expected in cases:
        book = pressure(**options)
        assert array_bytes(count) == size and book.free == set(expected)
        assert list(book.mapping.values()) == stripes + list(range(32760, 32760 + pages(size) - 10))
        assert len(book.owners["live"]) == 30418 and len(book.owners["recovery"]) == 32
        assert sum(len(book.owners.get(k, ())) for k in ("reserved", "device")) == held
        installed = set(range(options.get("count", 32768)))
        if name == "sparse":
            installed = set(range(16384)) | set(range(1048576, 1064960))
        partition(book, installed)
        if name == "subset":
            assert book.owners["excluded"] == set(range(32768, 49152))
        if name == "A":
            # Keep the previous result live at precisely one page short.
            prior = book.reserve("kernel", 1)
            assert len(book.free) == 7
            unchanged(book, "capacity", book.reserve, "kernel", 8)
            assert book.output == (prior, (32760,)) and book.owners[prior] == {32760}
            book.release(prior, RETIRED)
        if name == "B":
            unchanged(book, "capacity", book.reserve, "kernel", 8)
            print("B refused eight, seven still free")
            unchanged(book, "retirement", book.release, "device", RETIRED - {"device"})
            book.release("device", RETIRED)
            unchanged(book, "reservation", book.release, "device", RETIRED)
            assert book.free == set(range(32760, 32768))
        before = book.free
        key = book.reserve("kernel", 8)
        taken = set(sorted(before)[:8])
        assert book.free == before - taken and book.owners[key] == taken
        print(name, "bytes", size, "free before eight", len(before), "after", len(book.free))
        unchanged(book, "reservation", book.release, ("another", *key[1:]), RETIRED)
        unchanged(book, "retirement", book.release, key, RETIRED - {"last reader"})
        book.release(key, RETIRED)
        unchanged(book, "reservation", book.release, key, RETIRED)
        new = book.reserve("kernel", 8)
        unchanged(book, "reservation", book.release, key, RETIRED)
        book.release(new, RETIRED)
        assert book.free == before


def bounds():
    banks = (range(16384), range(HIGH, HIGH + 16385))
    for index in (0, 16383, 16384, 32768):
        frame = physical(banks, index)
        assert compact(banks, frame) == index
    assert physical(banks, 32768) == 1064960
    refused("gap", compact, banks, HIGH - 1)
    for index in range(32769, 32832):  # final word has one usable bit
        refused("index", physical, banks, index)
    refused("range", covered, (range(100), range(99, 102)))
    refused("range", covered, (range(LIMIT, LIMIT + 1),))
    refused("frame count", array_bytes, LIMIT + 1)
    assert pages(array_bytes(1064960)) == 325
    for count in (4096, 16384, 32768, 32769, 49152, 2**28, 2**29):
        bitmap = ((count + 7) // 8 + 7) & ~7
        assert array_bytes(count) == count + 2 * bitmap
    print("range and bitmap bounds through 2 TiB, sparse gap and 63 tail bits checked")


def recovery():
    ram = frozenset(range(4096))
    claims = {"emergency": frozenset(range(2050, 2054)), "device": frozenset(range(2074, 2086)),
              "other": ram - set(range(2048, 2086))}
    book = Inventory((range(4096),), ram, (), claims, claims)
    assert book.free == set(range(2054, 2074))
    unchanged(book, "reservation", book.release, "emergency", RETIRED)
    unchanged(book, "retirement", book.release, "device")
    unchanged(book, "capacity", book.reserve, "recovery", 32)
    book.release("device", RETIRED)
    key = book.reserve("recovery", 32)
    assert not book.free and book.owners[key] == set(range(2054, 2086))
    unchanged(book, "capacity", book.reserve, "optional", 1)
    assert book.owners["emergency"] == set(range(2050, 2054))
    print("recovery 20 + 12 only after retirement, emergency intact")


def check_destination(available, live):
    need(DEST <= available and not DEST & live, "placement")


def place(available, live, target):
    check_destination(available, live)
    target[:] = b"K" * len(DEST)  # one marker per destination page


def movement():
    ram = frozenset(range(4096))
    hole = {0x480}
    target = bytearray(b"X" * 515)
    for available, live in ((ram - hole, set()), (ram, hole)):
        refused("placement", place, available, live, target)
        assert target == b"X" * 515
    place(ram, {0x604}, target)
    assert target == b"K" * 515

    # Only two pages for the arrays, 514 move candidates and a late release.
    # All costs outside the experiment (including new roots) stay charged.
    arrays = {0x810, 0x811}
    outside = set(range(0x820, 0xA22))
    workspace = frozenset({0xB00})
    claims = {"source": DEST, "workspace": workspace,
              "other": ram - arrays - outside - DEST - workspace}
    inputs = (range(4096),), ram, (), claims, claims.copy()
    for missing in sorted(READY):
        refused("takeover", Inventory, *inputs, ready=READY - {missing})
    refused("coverage", Inventory, (range(4095),), *inputs[1:])
    refused("coverage", Inventory, inputs[0], ram, (range(4000, 4096),), claims, claims)
    refused("live claims", Inventory, *inputs[:4], dict(claims, omitted={0x810}))
    duplicate = dict(claims, alias=DEST)
    refused("conflict", Inventory, *inputs[:3], duplicate, duplicate)
    tight = dict(claims, extra=outside | {0x811})
    refused("metadata", Inventory, *inputs[:3], tight, tight)

    book = Inventory(*inputs)
    assert book.owners["arrays"] == arrays and book.free == outside
    unchanged(book, "capacity", book.reserve, "move", 515, outside=True)
    for missing in sorted(RETIRED):
        unchanged(book, "retirement", book.release, "workspace", RETIRED - {missing})
    book.release("workspace", RETIRED)
    unchanged(book, "reservation", book.release, "workspace", RETIRED)
    new = book.reserve("move", 515, outside=True)
    assert book.owners[new] == outside | workspace and not book.free
    assert len(book.owners[new] | book.owners["source"]) == 1030
    for missing in sorted(RETIRED):
        unchanged(book, "retirement", book.release, "source", RETIRED - {missing})
    book.release("source", RETIRED)
    assert book.free == DEST and len(book.owners[new]) == 515
    print("fixed placement, readiness, 514 + 1, overlap 1030, retirement and return checked")


@dataclass(frozen=True)
class Snapshot:
    """Directory and platform are separate buffer capacities, in bytes."""

    key: int
    status: str = "success"
    descriptors: int = 682
    stride: int = 48
    held: bool = False
    pins: frozenset = frozenset()
    directory: int = 4096
    platform: int = 32768


def packed_size(fixed, count, stride, capacity):
    # Only the used bytes form the v1 record. Check the count before multiplying.
    need(type(count) is int and type(capacity) is int, "encoding")
    need(0 < count <= (capacity - fixed) // stride and capacity <= 65536, "encoding")
    return fixed + count * stride


def platform_size(current):
    # MDPH path 5. Use A2's two 32-byte identities and A4's 52-byte file path.
    # Charge seven headers, padded BLDS, EFIS, ACPI, VTDR, SERI and DISP bodies,
    # then one compact EFIM range per actual descriptor, without firmware padding.
    bodies = (8 + 2 * 32, 188 + 52, 8, 16, 4, 32)
    fixed = 24 + 7 * 16 + sum((size + 7) & ~7 for size in bodies)
    return packed_size(fixed, current.descriptors, 24, current.platform)


def directory_size(plan, capacity):
    # MDBH for the synthetic pressure map, without a hole. At handoff the
    # projected array backing is still kind 1. Keep each owner's runs separate.
    runs = [frames for name, frames in plan.owners.items() if name != "arrays"]
    runs.append(plan.free | plan.owners["arrays"])
    starts = {frame for frames in runs for frame in frames if frame - 1 not in frames}
    # Split the prepaid [0, 2300) into reserved RAM, A2's four sections,
    # reserved RAM, four stack pages, two 16-page record buffers and workspace.
    starts.update((0x401, 0x402, 0x403, 0x404, 0x604, 0x800, 0x804, 0x824))
    return packed_size(96 + 32, len(starts), 32, capacity)  # one kernel module


def transaction(trace, maps, *, probe=32736, spare=0, demand=8):
    # Eight pages already charged. Growing needs old and new buffers together.
    capacity = 8 * PAGE
    if probe > capacity:
        need(pages(probe) <= spare, "grow")
        capacity = pages(probe) * PAGE
        trace.append(("resize", capacity))
    for current in maps[:3]:
        trace.append(("map", current.key, capacity))
        need(current.stride >= 40 and current.stride % 8 == 0, "stride")
        need(0 < current.descriptors <= capacity // current.stride, "map size")
        platform_size(current)
        pins = frozenset(current.pins)
        check_destination(set(WINDOW), pins)
        # Project the mandatory eight at the limiting phase of this example.
        # Each retry builds a fresh hypothetical inventory. Never spend it here.
        plan = pressure(held=current.held, extra=capacity // PAGE - 8, pins=pins)
        directory_size(plan, current.directory)
        trace.append(("free", len(plan.free)))
        need(len(plan.free) >= demand, "capacity")
        trace.append(("exit", current.key))
        if current.status == "success":
            trace.append(("jump", current.key))
            return current
        need(current.status == "stale", "exit status")
    raise Refusal("attempts")


def unsafe_map(reason, current, free=None):
    # Try the same bad input first and on either retry. Only the preceding
    # stale maps may reach exit. No jump or change to the supplied snapshots.
    prefix = []
    for depth in range(3):
        maps = [Snapshot(i, "stale", descriptors=300) for i in range(depth)] + [current]
        before = maps.copy()
        trace = []
        refused(reason, transaction, trace, maps)
        end = [("map", current.key, 32768)]
        if free is not None:
            end.append(("free", free))
        assert maps == before and trace == prefix + end
        prefix.extend([("map", depth, 32768), ("free", 8), ("exit", depth)])


def pin_checks():
    candidates = set(range(2300, 2312)) - {2304, 2308} | set(range(32760, 32768))
    for frame in sorted(candidates):
        pins = frozenset({frame})
        plan = pressure(pins=pins)
        remaining = sorted(candidates - pins)
        assert plan.owners["pins"] == pins
        assert list(plan.mapping.values()) == remaining[:10] and plan.free == set(remaining[10:])
        partition(plan, range(32768))
        unsafe_map("capacity", Snapshot(42, pins=pins), 7)
    unsafe_map("metadata", Snapshot(42, pins=frozenset(range(2300, 2312))))
    unsafe_map("placement", Snapshot(42, pins=frozenset({0x480})))
    unsafe_map("pin", Snapshot(42, pins=frozenset({32768})))

    # Existing reserved, live and recovery backing costs nothing extra.
    existing = Snapshot(42, pins=frozenset({0x604, 2304, 32728}))
    trace = []
    assert transaction(trace, [Snapshot(41, "stale"), existing]) == existing
    assert trace[-3:] == [("free", 8), ("exit", 42), ("jump", 42)]
    same = Snapshot(42, held=True, pins=frozenset({32767}))
    unsafe_map("capacity", same, 7)
    trace = []
    assert transaction(trace, [same], demand=7) == same
    assert trace[-3:] == [("free", 7), ("exit", 42), ("jump", 42)]
    print("ten array and eight free candidates pinned in turn, duplicate and existing holds checked")


def encoding_checks():
    # 17 region runs plus one module. Seven framed records including the
    # four padding bytes after SERI. A pin inside a free run adds two regions.
    exact = Snapshot(42, directory=672, platform=16880)
    assert directory_size(pressure(), 65536) == 672 and platform_size(exact) == 16880
    trace = []
    assert transaction(trace, [Snapshot(41, "stale", descriptors=300), exact]) == exact
    assert trace[-2:] == [("exit", 42), ("jump", 42)]
    split = replace(exact, pins=frozenset({32763}))
    unsafe_map("encoding", split)
    assert directory_size(pressure(pins=split.pins), 65536) == 736
    for size in (96, 671, 672.5, 65537):
        unsafe_map("encoding", replace(exact, directory=size))
    for size in (4096, 16876, 16879, 65537):
        unsafe_map("encoding", replace(exact, platform=size))
    assert packed_size(128, 2044, 32, 65536) == 65536
    refused("encoding", packed_size, 128, 2045, 32, 65536)
    large = Snapshot(42, platform=65536, descriptors=2709)
    assert platform_size(large) == 65528
    refused("encoding", platform_size, replace(large, descriptors=2710))
    print("packed MDBH 672, MDPH 16880, changed runs and independent v1 limits checked")


def retries():
    stale = Snapshot(41, "stale", descriptors=300)
    success = Snapshot(42)
    trace = []
    refused("capacity", transaction, trace, [stale, replace(success, held=True)])
    assert trace == [("map", 41, 32768), ("free", 8), ("exit", 41),
                     ("map", 42, 32768), ("free", 7)]
    print("mandatory request, A to B", trace)
    unsafe_map("stride", replace(success, stride=41))
    unsafe_map("map size", replace(success, descriptors=683))
    trace = []
    refused("exit status", transaction, trace, [Snapshot(40, "error"), success])
    assert trace[-1] == ("exit", 40)
    trace = []
    tries = [Snapshot(i, "stale") for i in (1, 2, 3)]
    refused("attempts", transaction, trace, tries + [success])
    assert [event[1] for event in trace if event[0] == "exit"] == [1, 2, 3]
    assert trace[-1] == ("exit", 3)
    trace = []
    assert transaction(trace, tries[:2] + [success, stale]) == success
    assert trace[-2:] == [("exit", 42), ("jump", 42)]
    large = replace(success, descriptors=683)
    trace = []
    refused("grow", transaction, trace, [large], probe=32784, spare=8)
    assert not trace
    assert transaction(trace, [large], probe=32784, spare=9, demand=7) == large
    assert trace == [("resize", 36864), ("map", 42, 36864), ("free", 7),
                     ("exit", 42), ("jump", 42)]
    print("preparation growth, frozen map and encoding limits, third success and exhaustion checked")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions for the takeover model")
    bounds()
    reservations()
    balances()
    recovery()
    movement()
    pin_checks()
    encoding_checks()
    retries()
