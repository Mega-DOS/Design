"""Small, fixed C6/N3 proof exchange for the ABI 0 COPY example.

Use python3 -B scripts/probe-mdcall.py [new-directory] with LLVM on the host.
This checks the two specified routines and the entry CALL only. The shared
profile supplies ordinary COFF and PE fixtures. No image is executed.
Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
"""
from argparse import ArgumentParser
from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from runpy import run_path
from struct import pack, unpack_from
from subprocess import check_output
from tempfile import TemporaryDirectory

profile = run_path(str(Path(__file__).with_name("probe-binary-profile.py")))
section, member, change = (profile[k] for k in ("section", "member", "replace"))


def records(*rows):
    body = b"".join(pack("<6IQ", *row) for row in rows)
    return pack("<4sHHII", b"MDC\0", 1, 32, len(rows), 16 + len(body)) + body


def objects(value):
    main = records((1, 1, 0, 0, 11, 1, 16), (2, 1, 1, 2, 0, 2, 0), (5, 1, 4, 2, 0, 2, 16))
    leaf = records((1, 1, 0, 0, 8, 1, 0))
    caller = (pack("<HHIIIHH", 0x8664, 4, 0, 363, 2, 0, 0)
              + section(b".text", 11, 180, 0x60300020, 343)
              + section(b".rdata", 8, 191, 0x40400040, 353)
              + section(b".mdcall", len(main), 199, 0x00100A00)
              + section(b".mdabi", 32, 311, 0x00100800)
              + profile["CALLER"] + bytes(8) + main + profile["ABI"] + profile["caller"]()[191:])
    code = change(profile["READ"], 3, bytes([value]))
    reader = (pack("<HHIIIHH", 0x8664, 3, 0, 228, 1, 0, 0)
              + section(b".text", 8, 140, 0x60300020)
              + section(b".mdcall", len(leaf), 148, 0x00100A00)
              + section(b".mdabi", 32, 196, 0x00100800)
              + code + leaf + profile["ABI"] + profile["provider"](code, b"read_block")[140:])
    return caller, reader


def library(reader):
    name = b"read_block\0"
    return (b"!<arch>\n" + member("/", pack(">II", 1, 174) + name)
            + member("/", pack("<IIIH", 1, 174, 1, 1) + name) + member("READ.OBJ/", reader))


class Refusal(Exception):
    pass


def require(condition, fact):
    if not condition:
        raise Refusal(fact)


def inspect_object(obj, caller):
    """Independent expectations for just these fixed objects and their origins."""
    header, pos, size = (100, 199, 112) if caller else (60, 148, 48)
    require(len(obj) == (427 if caller else 261), "object extent")
    require(obj[header:header+8] == b".mdcall\0", "missing .mdcall")
    require(unpack_from("<IIIIHHI", obj, header+16) == (size, pos, 0, 0, 0, 0, 0x100A00),
            "section contract")
    raw = obj[pos:pos+size]
    require(raw[:8] == bytes.fromhex("4d444300 0100 2000"), "record version")
    count, extent = unpack_from("<II", raw, 8)
    require(16 + count*32 == extent == len(raw), "record extent")
    rows = [unpack_from("<6IQ", raw, 16+i*32) for i in range(count)]
    require(all(1 <= r[0] <= 7 for r in rows), "unknown kind")
    require(len(rows) == len(set(rows)), "duplicate row")
    require(rows[0][:6] == (1, 1, 0, 0, 11 if caller else 8, 1), "definition")
    if not caller:
        require(obj[140:143] == b"\x48\xc7\xc0" and obj[144:148] == b"\0\0\0\xc3", "leaf code")
        return rows[0][6]
    require(rows[1] == (2, 1, 1, 2, 0, 2, 0), "source site")
    require(rows[2][:6] == (5, 1, 4, 2, 0, 2), "machine site")
    require(obj[180:199] == bytes.fromhex("55 4889e5 e800000000 c9 c3") + bytes(8), "caller code")
    require(unpack_from("<IIHIIH", obj, 343) == (5, 1, 4, 0, 1, 1), "object relocations")
    # push rbp + CALL, followed by leave and ret. No home space here.
    require(rows[0][6] >= rows[2][6] >= 16, "caller frame")
    return rows[0][6]


def result(exe):
    """Follow the two linked CALLs and the stored address to the constant leaf."""
    require(len(exe) == 2048 and exe[214:216] == b"\x22\0", "image extent or flags")
    require(b".mdcall" not in exe, "proof in image")
    require(exe[1024] == 0xE8 and exe[1029:1033] == b"\xcd\x80\x0f\x0b", "entry stub")
    main = 1029 + unpack_from("<i", exe, 1025)[0]
    require(main == 1044, "entry target")
    require(exe[main:main+5] == b"\x55\x48\x89\xe5\xe8" and exe[main+9:main+11] == b"\xc9\xc3",
            "linked caller")
    read = main + 9 + unpack_from("<i", exe, main+5)[0]
    require(read == 1036, "REL32 target")
    require(unpack_from("<Q", exe, 1536)[0] == 0x40001000 + read - 1024, "ADDR64 target")
    require(exe[read:read+3] == b"\x48\xc7\xc0" and exe[read+7] == 0xc3, "linked leaf")
    return unpack_from("<i", exe, read+3)[0]


@dataclass
class Check:
    # The first verification or submission assigns a position on one output.
    sequence: count | None = None
    number: int = 0
    issued: tuple | None = None
    retired: bool = False


@dataclass(frozen=True)
class Attempt:
    selected: tuple
    retained: tuple
    image: bytes
    budget: int = 24        # Synchronous chain only, not a complete image budget.
    # Constructing a replacement starts a fresh attempt, even for identical bytes.
    check: Check = field(default_factory=Check, init=False, repr=False, compare=False)


def example(value):
    inputs = objects(value)
    return Attempt(inputs, inputs, change(profile["image"](), 1039, bytes([value])))


def checked_peak(attempt):
    # The saved verdict and current output may share only immutable input bytes.
    require(type(attempt.image) is bytes and
            all(type(pair) is tuple and len(pair) == 2 and all(type(b) is bytes for b in pair)
                for pair in (attempt.selected, attempt.retained)), "immutable inputs")
    require(attempt.selected == attempt.retained, "local record")
    caller, reader = attempt.selected
    peak = 8 + inspect_object(caller, True) + inspect_object(reader, False)
    require(result(attempt.image) == reader[143], "selected code")
    # Fixed layout, symbols, permissions and all untouched bytes of this case.
    require((caller, reader) == objects(reader[143]), "object binding")
    require(change(attempt.image, 1039, b"\x2a") == profile["image"](), "image binding")
    require(type(attempt.budget) is int and peak <= attempt.budget < 1 << 64, "stack budget")
    return peak


class Publication:
    """One local writer. Prechecked drafts can wait until a decision supersedes them."""

    def __init__(self, working):
        self.current = (working, checked_peak(working))
        self.sequence = count(1)
        self.latest = 0

    def _begin(self, candidate):
        check = candidate.check
        require(not check.retired, "retired attempt")
        if check.sequence is None:
            check.sequence = self.sequence
            check.number = next(self.sequence)
        require(check.sequence is self.sequence, "different publication")
        if check.number <= self.latest:
            self._retire(check)
            raise Refusal("superseded attempt")
        return check

    def _retire(self, check):
        self.latest = max(self.latest, check.number)
        check.retired = True
        check.issued = None

    def verify(self, candidate):
        check = self._begin(candidate)
        if check.issued is None:
            try:
                check.issued = (candidate, checked_peak(candidate))
            except Refusal:
                # A failed verification ends the attempt before publish can run.
                self._retire(check)
                raise
        return check.issued

    def publish(self, candidate, verdict):
        # A single publication decision consumes the attempt, even on refusal.
        check = self._begin(candidate)
        issued = check.issued
        self._retire(check)
        require(issued is not None and verdict is issued and issued[0] is candidate,
                "missing or stale verdict")
        self.current = issued


def probe(directory):
    old, draft = example(42), example(43)
    copy, read = old.selected
    files = {"COPY.OBJ": copy, "READ.OBJ": read, "IO.LIB": library(read),
             "COPY.EXE": old.image, "NEXT.EXE": draft.image}
    for name, data in files.items():
        (directory/name).write_bytes(data)
        print(name, len(data), "bytes")
    extracted = check_output(["llvm-ar", "p", directory/"IO.LIB", "READ.OBJ"])
    assert extracted == read
    recovered = ((directory/"COPY.OBJ").read_bytes(), extracted)
    restored = replace(old, selected=recovered, image=(directory/"COPY.EXE").read_bytes())
    assert checked_peak(restored) == 24
    report = check_output(["llvm-readobj", "--sections", "--relocations",
                           directory/"COPY.OBJ", directory/"READ.OBJ", directory/"COPY.EXE"])
    (directory/"inspection.txt").write_bytes(report)
    # .mdabi is also discarded. Check flags on each .mdcall section in isolation.
    _, caller_report, reader_report, image_report = report.split(b"File: ")
    for obj in (caller_report, reader_report):
        assert obj.count(b"Name: .mdcall") == 1
        proof = obj.split(b"Name: .mdcall")[1].split(b"Name: .mdabi")[0]
        assert b"IMAGE_SCN_LNK_INFO" in proof and b"IMAGE_SCN_LNK_REMOVE" in proof
    assert b"Name: .mdcall" not in image_report
    for kind in (b"REL32", b"ADDR64"):
        assert any(kind in line and b"read_block" in line for line in report.splitlines())
    print("PASS memory and archive, peak 24, leaf result 42")

    output = Publication(old)
    verify = output.verify
    original = output.current
    failures = 0

    def refuse(expected, candidate, gate=verify):
        nonlocal failures
        prior = output.current
        saved = prior[0]
        value = result(saved.image)
        try:
            output.publish(candidate, gate(candidate))
        except Refusal as error:
            assert str(error) == expected, (expected, str(error))
            assert candidate.check.retired and output.current is prior
            held, peak = output.current
            assert held.image is saved.image and held.retained is saved.retained
            assert len(held.image) == 2048 and held == example(value)
            assert result(held.image) == value and peak == 24
            print("REFUSE", expected, "preserved", value)
            failures += 1
        else:
            raise AssertionError(expected)

    # These structural tests assume a faulty producer with a matching local record.
    for i, offset, data, why in (
        (0, 100, b".other", "missing .mdcall"),
        (0, 136, b"\0\x08", "section contract"),
        (0, 203, b"\2", "record version"),
        (0, 207, b"\xff"*4, "record extent"),
        (1, 164, b"\x08", "unknown kind"),
        (1, 168, b"\0", "definition"),
        (0, 247, copy[215:247], "duplicate row"),
        (0, 259, b"\3", "source site"),
        (0, 287, b"\5", "machine site"),
        (0, 303, b"\x08", "caller frame"),
        (0, 347, b"\0", "object relocations"),
        (0, 189, b"\x90", "caller code"),
        (1, 147, b"\x90", "leaf code"),
        (1, 250, b"X", "object binding"),
    ):
        pair = list(draft.selected)
        pair[i] = change(pair[i], offset, data)
        refuse(why, replace(draft, selected=tuple(pair), retained=tuple(pair)))
    for offset, data, why in (
        (1025, b"\x0e", "entry target"), (1049, b"\xf0", "REL32 target"),
        (1536, b"\x0d", "ADDR64 target"), (1045, b"\x90", "linked caller"),
        (1039, b"\x2a", "selected code"), (495, b"\xe0", "image binding"),
        (512, b".mdcall", "proof in image"),
    ):
        refuse(why, replace(draft, image=change(draft.image, offset, data)))
    refuse("image extent or flags", replace(draft, image=draft.image[:-1]))
    refuse("local record", replace(draft, retained=old.retained))
    # Validate the target before reporting a dependent budget error.
    refuse("REL32 target", replace(draft, image=change(draft.image, 1049, b"\xf0"), budget=23))
    for budget in (None, -1, 0, 23, 1 << 64):
        refuse("stack budget", replace(draft, budget=budget))
    refuse("immutable inputs", replace(draft, image=bytearray(draft.image)))
    refuse("immutable inputs", replace(draft, retained=(copy, bytearray(read))))

    missing = "missing or stale verdict"
    refuse(missing, example(43), lambda _: original)
    other_result = verify(draft)
    refuse(missing, replace(draft, budget=23), lambda _: other_result)
    refuse(missing, example(43), lambda _: other_result)
    for partial in ((), (None,), (0,), (24,)):
        refuse(missing, replace(draft, budget=23), lambda a: (a,) + partial)
    refuse(missing, example(43), lambda _: ())
    refuse(missing, example(43), lambda a: (a, 24))  # correct numbers, no successful check

    failed = example(43)
    real = verify(failed)
    refuse(missing, failed, lambda _: None)
    refuse("retired attempt", failed, lambda _: real)
    refuse("retired attempt", failed)
    assert output.current is original

    # The new attempt can fail while evaluating verify(), before publish() is called.
    # This invalidates all older pending results on this output alone.
    separate = Publication(example(42))
    independent = example(43)
    independent_result = separate.verify(independent)
    for failure in ("same bytes", "different bytes", "bad relocation", "missing", "stale"):
        first, waiting = example(43), example(43)
        first_result = verify(first)
        waiting_result = verify(waiting)
        later = replace(waiting) if failure == "same bytes" else example(44)
        if failure in ("same bytes", "different bytes"):
            refuse("stack budget", replace(later, budget=23))
        elif failure == "bad relocation":
            refuse("REL32 target", replace(later, image=change(later.image, 1049, b"\xf0")))
        else:
            refuse(missing, later, lambda _: None if failure == "missing" else waiting_result)
        refuse("superseded attempt", first, lambda _: first_result)
        refuse("superseded attempt", waiting, lambda _: waiting_result)
        assert output.current is original
        print("PASS pending verdicts superseded after", failure)
    separate.publish(independent, independent_result)
    assert separate.current is independent_result and result(separate.current[0].image) == 43
    print("PASS independent publication")

    pending = example(43)
    pending_result = verify(pending)
    fresh = replace(waiting)
    valid = verify(fresh)
    output.publish(fresh, valid)
    assert output.current is valid and result(output.current[0].image) == 43
    print("PASS fresh replacement 43")
    newer = example(44)
    output.publish(newer, verify(newer))
    assert result(output.current[0].image) == 44
    refuse("retired attempt", fresh, lambda _: valid)
    refuse("superseded attempt", pending, lambda _: pending_result)
    print(failures, "expected refusals, PASS 44 survives replay of 43")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path)
    root = parser.parse_args().directory
    if root is None:
        with TemporaryDirectory() as temporary:
            probe(Path(temporary))
    else:
        root.mkdir()
        probe(root)
