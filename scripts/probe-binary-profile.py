"""Reproduce the ABI 0 COPY fixtures in 04 A2 and 09 N2.

Run with Python 3 and LLVM's llvm-ar and llvm-readobj. An optional new
directory retains the fixtures. No generated image is executed.
Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
"""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
from subprocess import check_output
from tempfile import TemporaryDirectory


ABI = bytes.fromhex("4d6567612d444f53 0100200000006486 01010100") + bytes(12)
CALLER = bytes.fromhex("55 4889e5 e800000000 c9 c3")
READ = bytes.fromhex("48c7c02a000000 c3")
WRITE = bytes.fromhex("48c7c042000000 c3")


def section(name, size, start, flags, relocation=0):
    return pack("<8s8xIII4xH2xI", name, size, start, relocation, bool(relocation), flags)


def symbol(offset, index):
    return pack("<IIIhHBB", 0, offset, 0, index, 0, 2, 0)


def caller():
    return b"".join([
        pack("<HHIIIHH", 0x8664, 3, 0, 211, 2, 0, 0),
        section(b".text", 11, 140, 0x60300020, 191),
        section(b".rdata", 8, 151, 0x40400040, 201),
        section(b".mdabi", 32, 159, 0x00100800),
        CALLER, bytes(8), ABI,
        pack("<IIH", 5, 1, 4), pack("<IIH", 0, 1, 1),
        symbol(4, 1), symbol(17, 0), pack("<I", 28), b"program_main\0read_block\0",
    ])


def provider(code, name):
    return b"".join([
        pack("<HHIIIHH", 0x8664, 2, 0, 140, 1, 0, 0),
        section(b".text", 8, 100, 0x60300020),
        section(b".mdabi", 32, 108, 0x00100800),
        code, ABI, symbol(4, 1), pack("<I", 5 + len(name)), name, b"\0",
    ])


def member(name, payload):
    mode = 0 if name == "/" else 644
    head = f"{name:<16}{0:<12}{0:<6}{0:<6}{mode:<8}{len(payload):<10}`\n"
    return head.encode("ascii") + payload + (b"\n" if len(payload) % 2 else b"")


def library(read, write, reverse=False):
    # Both object payloads occupy 174 bytes after padding.
    names = b"read_block\0write_block\0"
    objects = [member("READ.OBJ/", read), member("WRITE.OBJ/", write)]
    physical_names, ordinals = names, (1, 2)
    if reverse:
        objects.reverse()
        physical_names, ordinals = b"write_block\0read_block\0", (2, 1)
    return (b"!<arch>\n" + member("/", pack(">III", 2, 208, 442) + physical_names)
            + member("/", pack("<IIIIHH", 2, 208, 442, 2, *ordinals) + names)
            + b"".join(objects))


def image():
    # Fixed reference bytes. The DOS stub and entry prefix follow the
    # Mega-DOS Core and Buildchain ABI 0 examples. All gaps are zero.
    stub = (bytes.fromhex("4d5aa00001000000 04001000ffff0600 0001").ljust(24, b"\0")
            + pack("<H34xI", 64, 192)
            + bytes.fromhex("0e1fba0e00b409cd21b8014ccd21")
            + b"This program requires Mega-DOS.\r\nYour DOS is insufficiently Mega.\r\n$")
    headers = b"".join([
        stub.ljust(160, b"\0"), ABI, b"PE\0\0",
        pack("<HHIIIHH", 0x8664, 2, 0, 0, 0, 240, 0x22),
        pack("<H2xIIIIIQII", 0x20b, 512, 512, 0, 4096, 4096, 0x40000000, 4096, 512),
        pack("<16xII4xH2xQQ152x", 12288, 1024, 0x444d, 16384, 16384),
        pack("<8sIIII12xI", b".text", 31, 4096, 512, 1024, 0x60000020),
        pack("<8sIIII12xI", b".rdata", 8, 8192, 512, 1536, 0x40000040),
    ])
    text = bytes.fromhex("e80f000000 cd80 0f0b cccccc 48c7c02a000000c3 554889e5 e8efffffff c9c3")
    return (headers.ljust(1024, b"\0") + text.ljust(512, b"\0")
            + bytes.fromhex("0c10004000000000").ljust(512, b"\0"))


def replace(data, at, field):
    return data[:at] + field + data[at + len(field):]


def check_archive(lib):
    # Only the two one-symbol members of this example. Compare each
    # directory independently with the names in the objects themselves.
    positions = (208, 442)
    actual = []
    for at in positions:
        size = int(lib[at+48:at+58])
        obj = lib[at+60:at+60+size]
        if size % 2 and lib[at+60+size:at+61+size] != b"\n":
            return "padding"
        actual.append((obj[162:-1], at))  # 140 + one symbol + length
    first = list(zip(lib[80:102].split(b"\0"), unpack_from(">II", lib, 72)))
    ordinals = unpack_from("<HH", lib, 180)
    if not all(1 <= i <= 2 for i in ordinals):
        return "ordinal"
    offsets = unpack_from("<II", lib, 168)
    second = list(zip(lib[184:206].split(b"\0"), (offsets[i-1] for i in ordinals)))
    return "ok" if first == actual and second == sorted(actual) else "index"


def check_targets(exe):
    # Independent of the reference image construction. Both instructions
    # use the address immediately after the four-byte field as their origin.
    base, = unpack_from("<Q", exe, 240)
    text, _, code = unpack_from("<III", exe, 468)
    data, = unpack_from("<I", exe, 516)
    start = base + text
    main = start + 5 + unpack_from("<i", exe, code + 1)[0]
    call = main + 9 + unpack_from("<i", exe, code + 25)[0]
    pointer, = unpack_from("<Q", exe, data)
    return (main == start + 20 and call == pointer == start + 12
            and exe[code+12:code+20] == READ)


def probe(root):
    copy = caller()
    read, write = provider(READ, b"read_block"), provider(WRITE, b"write_block")
    lib = library(read, write)
    exe = image()
    vectors = {"COPY.OBJ": copy, "READ.OBJ": read, "WRITE.OBJ": write,
               "IO.LIB": lib, "COPY.EXE": exe, "REVERSE.LIB": library(read, write, True)}
    # One changed fact per refusal. Keep all originals intact.
    failures = {
        "ABI.OBJ": (replace(copy, 159 + 12, b"\x01"), "unsupported ABI generation"),
        "KIND.OBJ": (replace(copy, 209, b"\x02"), "unsupported ADDR32 at .rdata+0"),
        "RANGE.OBJ": (replace(copy, 145, pack("<i", -(2**31))), "REL32 result -2147483665"),
        "UNDER.OBJ": (replace(copy, 151, pack("<q", -0x4000100d)), "ADDR64 result -1"),
        "PAD.LIB": (replace(lib, 441, b"\0"), "invalid object padding"),
        "INDEX.LIB": (replace(lib, 180, pack("<H", 2)), "misdirected read_block"),
        "STACK.EXE": (replace(exe, 296, pack("<Q", 8192)), "unequal stack fields"),
        "WRONG.EXE": (replace(exe, 1536, b"\x14"), "pointer names program_main"),
    }
    for name, data in vectors.items():
        (root / name).write_bytes(data)
        if (root / name).read_bytes() != data:
            raise ValueError(name)
        print(name, len(data), sha256(data).hexdigest())
    for name, (data, why) in failures.items():
        (root / name).write_bytes(data)
        print(name, why)

    for name, expected in (("IO.LIB", "ok"), ("REVERSE.LIB", "ok"),
                           ("PAD.LIB", "padding"), ("INDEX.LIB", "index")):
        if check_archive((root / name).read_bytes()) != expected:
            raise ValueError(name)
    for archive in ("IO.LIB", "REVERSE.LIB"):
        for name in ("READ.OBJ", "WRITE.OBJ"):
            if check_output(["llvm-ar", "p", root / archive, name]) != vectors[name]:
                raise ValueError((archive, name))
    rows = check_output(["llvm-readobj", "--relocations", root / "COPY.OBJ"])
    for kind in (b"REL32", b"ADDR64"):
        if not any(kind in row and b"read_block" in row for row in rows.splitlines()):
            raise ValueError(kind)
    if not check_targets(exe) or check_targets(failures["WRONG.EXE"][0]):
        raise ValueError("independent link inspection")
    if sha256(exe).hexdigest() != "6796170dc9ebb66a9346d97917a47b678a96e47a7e99ff8ad26ca2fe70cb913a":
        raise ValueError("reference PE bytes changed")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, help="create and retain this directory")
    args = parser.parse_args()
    if args.directory is None:
        with TemporaryDirectory() as temporary:
            probe(Path(temporary))
    else:
        args.directory.mkdir()
        probe(args.directory)
