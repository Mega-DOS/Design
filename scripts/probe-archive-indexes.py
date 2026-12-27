"""Inspect two COFF indexes and LLD's choice between duplicate providers.

Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
Run with Python 3 from MD-Design on the host. No generated image is executed.
"""

import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


def member(name, payload):
    header = f"{name:<16}{0:<12}{0:<6}{0:<6}{'644':<8}{len(payload):<10}`\n"
    if len(header) != 60:
        raise ValueError("archive header overflow")
    return header.encode("ascii") + payload + (b"\n" if len(payload) % 2 else b"")


def archive(objects, order):
    # Both providers define just 'sum'. Keep physical order and the first
    # directory fixed. Only the two one-based symbol indices change.
    names = b"sum\0sum\0"
    tables = b"!<arch>\n"
    first = len(tables) + 60 + 12 + len(names) + 60 + 20 + len(names)
    second = first + len(objects[0])
    tables += member("/", struct.pack(">III", 2, first, second) + names)
    tables += member("/", struct.pack("<IIIIHH", 2, first, second, 2, *order) + names)
    if len(tables) != first:
        raise ValueError("incorrect archive offset")
    return tables + b"".join(objects)


def main():
    zig = shutil.which(os.getenv("ZIG", "../MD-Core/.build/tools/ziglang/zig"))
    if not zig:
        raise SystemExit("Set ZIG to the Zig executable")
    zig = str(Path(zig).absolute())
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        def run(*command, source=None):
            return subprocess.run(command, cwd=root, input=source, check=True,
                                  stdout=subprocess.PIPE, text=True).stdout

        print(run("clang", "--version").splitlines()[0])
        print(run(zig, "version").strip(), run(zig, "lld-link", "--version").strip())
        for name, code in [
            ("one", "int sum(void) { return 1; }"),
            ("two", "int sum(void) { return 2; }"),
            ("call", "extern int sum(void); int start(void) { return sum(); }"),
        ]:
            run("clang", "--target=x86_64-pc-windows-msvc", "-ffreestanding",
                "-fno-asynchronous-unwind-tables", "-O2", "-x", "c",
                "-c", "-", "-o", name + ".obj", source=code)

        inputs = ["one.obj", "two.obj"]
        for fmt in ("gnu", "coff"):
            run(zig, "ar", "--format=" + fmt, "rcs", fmt + ".lib", *inputs)
        objects = [member(name + "/", (root / name).read_bytes()) for name in inputs]
        for name, order in [("forward", (1, 2)), ("reverse", (2, 1))]:
            (root / (name + ".lib")).write_bytes(archive(objects, order))
        for name in ("gnu", "coff", "forward", "reverse"):
            library = name + ".lib"
            symbols = run("xcrun", "llvm-nm", "--print-armap", library)
            print(library, [line for line in symbols.splitlines() if line.startswith("sum in ")])
            if name in ("forward", "reverse"):
                run(zig, "lld-link", "/machine:x64", "/subsystem:native", "/timestamp:0",
                    "/entry:start", "/nodefaultlib", "/out:" + name + ".exe", "call.obj", library)
                print(run("xcrun", "llvm-objdump", "-d", name + ".exe"))


if __name__ == "__main__":
    main()
