#!/usr/bin/env python3
"""Design #24 host cases for C6 and N3. Run with python3 -B scripts/model-stack-proof.py.

Inputs are already decoded facts about small programs, including the independently
observed targets and platform state. See probe-mdcall.py for the COFF byte tests.
No guest code runs. Co-authored by Mega-DOS contributors and OpenAI Codex.
MIT, see scripts/LICENSE.
"""
from dataclasses import dataclass, replace
from graphlib import CycleError, TopologicalSorter

LIMIT = (1 << 64) - 1


class Refusal(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refusal(reason)


def byte_count(value):
    return type(value) is int and 0 <= value <= LIMIT


def add(a, b):
    require(byte_count(a) and byte_count(b) and b <= LIMIT - a, "overflow")
    return a + b


@dataclass(frozen=True)
class Site:
    held: int
    targets: tuple          # declared upper bound
    observed: tuple         # independent alternatives at this emitted site


@dataclass(frozen=True)
class Routine:
    peak: int               # local peak including outgoing return slots
    source: tuple = ()
    generated: tuple = ()
    erased: tuple = ()
    calls: tuple = ()


def call(target, held):
    return Site(held, (target,), (target,))


def select(direct, archive, demands):
    """Small N2 example with one archive. Only real demands select definitions."""
    selected = dict(direct)
    members = set()
    for symbol in demands:
        if symbol in direct:
            continue
        matches = [name for name, obj in archive.items() if symbol in obj]
        require(len(matches) == 1, "provider " + symbol)
        member, = matches
        if member not in members:
            obj = archive[member]
            require(selected.keys().isdisjoint(obj), "collision")
            members.add(member)
            selected.update(obj)
    return selected, members


def prove(routines, entries, observed_entries, *, outside=(), precise=True, space=LIMIT):
    """One budget per root here. Handler sharing and transitions are tested below."""
    require(routines.keys() >= entries.keys() and entries and entries.keys() == observed_entries,
            "entry coverage")
    require(len(routines) <= space, "checker capacity")
    edges = {}
    for name, body in routines.items():
        require(body is not None, "missing definition " + name)
        require(byte_count(body.peak), "frame " + name)
        # An erased dependency can close a cycle but cannot explain a live transfer.
        live = set(body.source + body.generated)
        edges[name] = live.copy()
        for target in body.erased:
            if target in routines or (name, target) not in outside:
                edges[name].add(target)
        for target in sorted(edges[name]):
            require(target in routines, f"required {name} -> {target}")
        for i, site in enumerate(body.calls):
            where = f"{name}[{i}]"
            require(byte_count(site.held) and site.held <= body.peak, "frame " + where)
            require(site.observed and set(site.observed) <= set(site.targets), "coverage " + where)
            # A generated operation can supply the only logical edge.
            for target in site.targets:
                require(target in live, f"transfer {where} -> {target}")

    try:
        order = list(TopologicalSorter(edges).static_order())
    except CycleError as error:
        path = list(reversed(error.args[1]))
        raise Refusal("cycle " + " -> ".join(path)) from None

    # Traverse only emitted sites for sizing. A source-only edge costs no bytes.
    reachable = set(entries)
    for name in reversed(order):
        if name in reachable:
            for site in routines[name].calls:
                reachable.update(site.targets)
    bound = {}
    for name in order:
        if name not in reachable:
            continue
        body = routines[name]
        peak = body.peak
        for site in body.calls:
            held = site.held if precise else body.peak
            peak = max(peak, add(held, max(bound[t] for t in site.targets)))
        bound[name] = peak
    for name, budget in entries.items():
        require(byte_count(budget) and budget > 0, "budget " + name)
        require(bound[name] <= budget, f"{name} needs {bound[name]} has {budget}")
        add(budget, 4095)  # reject overflow even if the byte comparison passed
    return {name: bound[name] for name in entries}


def copy_case(pointer=False, missing=False, *, direct=False, reverse_source=False):
    # The declaration alone never selects a provider. The CALL and pointer each do.
    edge = ("read_block",)
    caller = (Routine(8, source=edge, calls=(call("read_block", 8),)) if direct
              else Routine(8, erased=edge))
    reverse = (Routine(0, source=("copy",)) if reverse_source else
               Routine(8, generated=("copy",), calls=(call("copy", 8),)))
    library = {"READ.OBJ": {"read_block": reverse},
               "DEBUG.OBJ": {"dump": Routine(0, source=("dump",))}}
    chosen, members = select({"copy": caller}, library, edge if pointer or direct else ())
    outside = set()
    if not missing and "READ.OBJ" not in members and "read_block" in library["READ.OBJ"]:
        outside.add(("copy", "read_block"))
    result = prove(chosen, {"copy": 8}, {"copy"}, outside=outside)
    return sorted(members), result


def balance(blocks, calls=()):
    """Signed stack depths on a tiny graph. Require a single depth per join here."""
    work, visited, peak = [(0, 0)], {}, 0
    while work:
        pc, depth = work.pop()
        require(0 <= pc < len(blocks), "bad branch")
        if pc in visited:
            require(visited[pc] == depth, f"unproved depth at {pc}")
            continue
        visited[pc] = depth
        change, successors = blocks[pc]
        depth += change
        require(0 <= depth <= LIMIT, f"stack adjustment at {pc}")
        # This fixture starts aligned. Check the depth immediately before each CALL.
        if pc in calls:
            require(depth % 16 == 0, f"misaligned call at {pc}")
            peak = max(peak, add(depth, 8))
        peak = max(peak, depth)
        if not successors:
            require(depth == 0, f"unbalanced return at {pc}")
        work.extend((target, depth) for target in successors)
    return peak


def interrupt_frame(live, modified, saved, work):
    # This example has a 32-byte hardware frame and eight-byte register slots.
    require(live & modified <= saved, "missing interrupt save")
    return add(32 + 8 * len(saved), work)


def interrupted(base, handlers, levels, *, separate=False, reset=False, enforced=True,
                reentry_safe=True):
    """One bound per permitted activation, including saves and repeated use of a routine."""
    require(byte_count(base), "outgoing cost")
    require(handlers is not None, "handler cost")
    require(enforced and type(levels) is int and 0 <= levels <= len(handlers), "nesting")
    require(all(byte_count(size) for size in handlers), "handler cost")
    require(not levels or reentry_safe, "unsafe re-entry")
    # The interrupted frames remain live on their original backing across a switch.
    held = 0 if separate else base
    for size in sorted(handlers, reverse=True)[:levels]:
        require(not (reset and held), "parked frame overwritten")
        held = add(held, size)
    return (base, held) if separate else (held, 0)


def transition(kind, outgoing, *, authorized=True, returns=False, incoming=None):
    require(authorized and not returns and kind in ("image", "raw"), "terminal transfer")
    require(byte_count(outgoing), "outgoing cost")
    if kind == "raw":
        return (outgoing, None)
    require(isinstance(incoming, tuple) and len(incoming) == 2 and incoming[0] == "kernel_start"
            and byte_count(incoming[1]) and incoming[1] == 0, "handoff")
    # Only the first CALL is modeled. No home area on the native stack.
    return (outgoing, add(incoming[1], 8))


def bridge(operation="Blt", *, platform=True, callbacks=(), cost=96):
    require(platform and not callbacks, "UEFI boundary")
    require(operation in ("GetMemoryMap", "ExitBootServices", "Blt"), "unknown operation")
    require(cost is not None, "unknown bridge cost")
    # The display failure path has one extra local frame and one extra CALL.
    if operation == "Blt":
        require(cost == 88 + 8, "Blt bridge")
        return 40 + 184 + 88 + 1480 + 3 * 8 + cost
    require(cost == 40 + 8, "map or exit bridge")
    return 40 + 184 + 88 + 2 * 8 + cost


class Suite:
    """Compare to fixed expected facts, including the first failed prerequisite."""

    def __init__(self):
        self.working = None
        self.passed = self.refused = 0

    def check(self, label, expected, operation, *args, **kwargs):
        saved = self.working
        try:
            value = operation(*args, **kwargs)
            draft = (label, value)
        except Refusal as error:
            assert saved is not None and self.working is saved
            assert expected == str(error), (label, expected, str(error))
            self.refused += 1
            print("REFUSE", label, error)
            return
        assert value == expected, (label, expected, value)
        self.working = draft
        self.passed += 1
        print("PASS", label, value)


def cases():
    suite = Suite()
    check = suite.check
    main = {"entry": Routine(8, source=("work",), calls=(call("work", 8),)),
            "work": Routine(4088)}

    def build(label, expected, routines, budget=4096, **options):
        result = {"entry": expected} if isinstance(expected, int) else expected
        check(label, result, prove, routines, {"entry": budget}, {"entry"}, **options)

    build("exact", 4096, main)
    build("one byte short", "entry needs 4096 has 4095", main, 4095)
    build("zero budget", "budget entry", main, 0)
    build("missing budget", "budget entry", main, None)
    build("unknown frame", "frame work", dict(main, work=Routine(None)))
    build("addition overflow", "overflow", dict(main, work=Routine(LIMIT)))
    build("rounding overflow", "overflow", main, LIMIT)
    build("scratch exhausted", "checker capacity", main, space=1)
    build("fresh retry", 4096, main)
    check("outside", ([], {"copy": 8}), copy_case)
    check("no elimination evidence", "required copy -> read_block", copy_case, missing=True)
    check("pointer selects reverse edge", "cycle copy -> read_block -> copy", copy_case, True)
    cycle = "cycle copy -> read_block -> copy"
    check("unoptimized source cycle", cycle, copy_case, direct=True, reverse_source=True)
    check("erased source cycle", cycle, copy_case, pointer=True, reverse_source=True)
    check("declaration only", ({"entry": main["work"]}, set()), select,
          {"entry": main["work"]}, {"READ.OBJ": {"read_block": Routine(0)}}, [])
    build("selected unused", 4096, dict(main, dump=Routine(8192)))
    build("unused recursion", "cycle dump -> dump", dict(main, dump=Routine(0, source=("dump",))))
    build("missing leaf", "missing definition work", dict(main, work=None))
    check("missing vector", "entry coverage", prove, main, {"entry": 4096}, {"entry", "fault"})

    reader = Site(128, ("disk", "image"), ("disk",))
    dispatch = {"entry": Routine(128, source=reader.targets, calls=(reader,)),
                "disk": Routine(512), "image": Routine(1536)}
    build("conservative set", 1664, dispatch)
    build("larger alternative", "entry needs 1664 has 1024", dispatch, 1024)
    incomplete = replace(reader, targets=("disk",), observed=("disk", "image"))
    build("missing indirect", "coverage entry[0]",
          dict(dispatch, entry=replace(dispatch["entry"], calls=(incomplete,))))
    build("unknown assembly", "coverage entry[0]",
          dict(dispatch, entry=replace(dispatch["entry"], calls=(replace(reader, observed=()),))))
    build("undeclared emitted call", "transfer entry[0] -> work",
          dict(main, entry=Routine(8, calls=(call("work", 8),))))
    erased = Routine(8, erased=("leaf",))
    emitted = replace(erased, calls=(call("leaf", 8),))
    pair = {"entry": erased, "leaf": Routine(32)}
    build("selected erased only", 8, pair, 8)
    build("erased cannot justify transfer", "transfer entry[0] -> leaf",
          dict(pair, entry=emitted), 40)
    build("separate generated call", 40, dict(pair, entry=replace(emitted, generated=("leaf",))), 40)
    build("erased indirect alternative", "transfer entry[0] -> image",
          dict(dispatch, entry=replace(dispatch["entry"], source=("disk",), erased=("image",))))
    cleanup = {"entry": Routine(16, generated=("release",), calls=(call("release", 16),)),
               "release": Routine(32, generated=("destroy",), calls=(call("destroy", 32),))}
    build("missing ARC release", "required entry -> release", {"entry": cleanup["entry"]})
    build("missing ARC target", "required release -> destroy", cleanup)
    build("ARC cleanup", 112, dict(cleanup, destroy=Routine(64)))
    build("recursive destruction", "cycle release -> destroy -> release",
          dict(cleanup, destroy=Routine(64, generated=("release",))))

    timing = {"entry": Routine(1024, source=("work",), calls=(call("work", 96),)),
              "work": Routine(640)}
    build("whole frame", 1664, timing, precise=False)
    build("held at site", 1024, timing, 1024)
    for peak, expected in ((896, 896), (960, 960), (1032, "entry needs 1032 has 1024")):
        build("generation " + str(peak), expected, {"entry": Routine(peak)}, 1024)

    check("balanced loop", 16, balance, [(16, [1]), (-16, [0, 2]), (0, [])])
    check("bounded eight", 128, balance, [(16, [i+1]) for i in range(8)] + [(-128, [])])
    check("growing loop", "unproved depth at 0", balance, [(16, [0])])
    check("wrong return", "unbalanced return at 1", balance, [(32, [1]), (-24, [])])
    check("inline stack adjustment", 48, balance, [(48, [1]), (-48, [])])
    check("aligned call", 24, balance, [(16, [1]), (-16, [])], (0,))
    check("misaligned but balanced", "misaligned call at 0", balance, [(8, [1]), (-8, [])], (0,))
    check("unmatched inline adjustment", "unbalanced return at 0", balance, [(48, [])])
    check("inconsistent join", "unproved depth at 3", balance,
          [(0, [1, 2]), (8, [3]), (0, [3]), (0, [])])
    live = {"rax", "rdx"}
    check("interrupt saves", 256, interrupt_frame, live, live, live, 208)
    check("missing interrupt save", "missing interrupt save", interrupt_frame,
          live, live, {"rdx"}, 208)
    check("monitor control", (2087, 0), interrupted, 1824, [263], 1)
    check("ring transition", (48, 176), interrupted, 48, [176], 1, separate=True)
    build("driver control", 264, dict(main, work=Routine(256)))
    check("interrupt overlap", (1088, 0), interrupted, 640, [192+256], 1)
    check("two priorities", (3632, 0), interrupted, 3120, [256, 256], 2)
    check("unsafe overlap", "unsafe re-entry", interrupted, 3120, [256, 256], 2, reentry_safe=False)
    check("separate", (3120, 512), interrupted, 3120, [256, 256], 2, separate=True)
    check("unknown depth", "nesting", interrupted, 3120, [256, 256], None)
    check("unverified mask", "nesting", interrupted, 3120, [256, 256], 1, enforced=False)
    check("exclusive", (0, 1536), interrupted, 0, [1024, 1536], 1, separate=True)
    check("nested", (0, 2560), interrupted, 0, [1024, 1536], 2, separate=True)
    check("clobber", "parked frame overwritten", interrupted, 0, [1024, 1536], 2,
          separate=True, reset=True)
    check("first reset over base", "parked frame overwritten", interrupted, 1024, [1536], 1,
          reset=True)
    check("base retained", (2560, 0), interrupted, 1024, [1536], 1)
    check("fresh separate top", (1024, 1536), interrupted, 1024, [1536], 1,
          separate=True, reset=True)
    for bad in (None, -1, LIMIT + 1):
        check(f"invalid outgoing {bad}", "outgoing cost", interrupted, bad, [256], 1, separate=True)
        check(f"invalid alternative {bad}", "handler cost", interrupted, 128, [256, bad], 1,
              separate=True)
    check("shared overflow", "overflow", interrupted, LIMIT, [1], 1)
    check("separate overflow", "overflow", interrupted, 1, [LIMIT, 1], 2, separate=True)
    check("independent maxima", (LIMIT, LIMIT), interrupted, LIMIT, [LIMIT], 1, separate=True)
    check("raw go", (192, None), transition, "raw", 192)
    check("unproved outgoing", "outgoing cost", transition, "raw", None)
    check("unknown jump", "terminal transfer", transition, "jump", 192)
    check("returning handler", "terminal transfer", transition, "raw", 192, returns=True)
    check("unapproved raw", "terminal transfer", transition, "raw", 192, authorized=False)
    check("short handoff", "handoff", transition, "image", 328, incoming=("kernel_start",))
    check("missing incoming cost", "handoff", transition, "image", 328, incoming=("kernel_start", None))
    check("entry switch", (328, 8), transition, "image", 328, incoming=("kernel_start", 0))
    check("parked on new stack", "handoff", transition, "image", 328, incoming=("kernel_start", 40))
    for op in ("GetMemoryMap", "ExitBootServices"):
        check(op, 376, bridge, op, cost=48)
    check("unknown external", "unknown operation", bridge, "unclassified")
    check("missing adapter cost", "unknown bridge cost", bridge, cost=None)
    check("Blt local control", 1912, bridge)
    check("unknown platform", "UEFI boundary", bridge, platform=False)
    check("callback", "UEFI boundary", bridge, callbacks=("event",))
    check("missing return slot", "Blt bridge", bridge, cost=88)
    print(suite.passed, "accepted,", suite.refused, "expected refusals")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    cases()
