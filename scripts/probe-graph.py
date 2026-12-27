"""Host capacity experiment. Co-authored by Mega-DOS contributors and OpenAI Codex.
MIT, see LICENSE. Run with python3 -B scripts/probe-graph.py from MD-Design.
Use a private temporary directory. The generated AMD64 code is never run.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
from struct import unpack_from
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
N = 86016
BLOCK = 2048


def linker():
    lld = os.environ.get("LLD_LINK") or shutil.which("lld-link")
    if lld:
        return [lld]
    local = HERE.parents[1] / "MD-Core/.build/tools/ziglang/zig"
    return [local if local.is_file() else "zig", "lld-link"]


def assemble(clang, obj, start):
    # All routines are externally visible. No inline or dead-code removal.
    # System V AMD64 aligns the stack before each call. No red zone.
    lines = [".text"]
    for i in range(start, start + BLOCK):
        lines.extend((f".globl f{i}", f"f{i}:"))
        if i < N // 2:
            lines.append("pushq %rax")
            first = min(2 * i + 1, N - 16)
            lines.extend(f"callq f{j}" for j in range(first, first + 16))
            lines.append("popq %rax")
        lines.append("retq")
    run([clang, "--target=x86_64-pc-windows-msvc", "-x", "assembler", "-c", "-",
         "-o", obj], input="\n".join(lines) + "\n", text=True, check=True)


def read_text(image):
    data = image.read_bytes()
    pe, = unpack_from("<I", data, 60)
    signature, machine, sections = unpack_from("<4sHH", data, pe)
    optional, = unpack_from("<H", data, pe + 20)
    header = pe + 24
    magic, = unpack_from("<H", data, header)
    entry, = unpack_from("<I", data, header + 16)
    name, size, rva, raw, offset = unpack_from("<8sIIII", data, header + optional)
    if ((signature, machine, sections, magic) != (b"PE\0\0", 0x8664, 1, 0x20b)
            or name.rstrip(b"\0") != b".text" or entry != rva
            or size != 42 * N or size > raw or offset + raw > len(data)):
        raise ValueError("Unexpected layout of synthetic PE32+ image")
    print(f"PE32+ {len(data)} bytes, .text {size} bytes, SHA-256 {sha256(data).hexdigest()}", flush=True)
    return data[offset:offset + size]


def core_counts(root):
    """Observe the Stage 0 checker's two graphs without replacing a build product."""
    os.chdir(root)
    sys.path.insert(0, str(root))
    from tools.build import build

    port = build.selected(q35_only=True)
    original_calls, original_bounds = build.calls, build.bounds
    sites = {True: 0, False: 0}

    def count_calls(code, early):
        graph = original_calls(code, early)
        # Count repeated sites before x86_stack.calls folds them into sets.
        for line in code.splitlines():
            if early:
                match = re.search(r"\bcall [^(@]*@([\w.]+)\(", line)
                if match and " asm " not in line and not match[1].startswith("llvm."):
                    sites[True] += 1
            elif re.match(r"\s+call", line):
                sites[False] += 1
        return graph

    def observe(graph, frames):
        early = not any(frames.values())
        # The EFI graph includes four manual assembly edges, the driver has none.
        stubs = sum(len(targets) for _, targets in build.ASM.values()) if "efi_entry" in graph else 0
        edges = sum(len(targets) for targets in graph.values())
        print("EFI" if stubs else "driver", "early" if early else "final",
              len(graph), "names,", edges, "pairs,", sites[early]+stubs, "sites")
        sites[early] = 0
        return original_bounds(graph, frames)

    # check_kernel_stack calls bounds in its own module, so observe its final
    # input separately. Leave all checks in place and suppress publication.
    check_kernel = build.check_kernel_stack

    def kernel(stack, graph, frames):
        observe(graph, frames)
        check_kernel(stack, graph, frames)

    with TemporaryDirectory(dir=port.output) as work, patch.object(build, "publish"), \
            patch.object(build, "calls", count_calls), patch.object(build, "bounds", observe), \
            patch.object(build, "check_kernel_stack", kernel):
        build.compile_image(port, Path(work))
        data = (Path(work) / "monitor.efi").read_bytes()
        print("monitor.efi", len(data), "bytes, SHA-256", sha256(data).hexdigest())


def main(work):
    checker = work / "measure-graph"
    run([os.environ.get("CC", "cc"), "-std=c23", "-Wall", "-Wextra", "-Werror",
         "-O2", HERE / "measure-graph.c", "-o", checker], check=True)
    run([checker], check=True)
    objects = []
    for start in range(0, N, BLOCK):
        obj = work / f"part{start // BLOCK:02}.obj"
        assemble(os.environ.get("CLANG", "clang"), obj, start)
        objects.append(obj)
    image = work / "linked.exe"
    run([*linker(), "/entry:f0", "/subsystem:native", "/fixed", "/nodefaultlib",
         "/timestamp:0", "/opt:noref,noicf", f"/out:{image}", *objects], check=True)
    text = read_text(image)
    run([checker, "--linked"], input=text, check=True)
    # Change a displacement by one byte. No graph should be accepted for it.
    bad = text[:2] + bytes([text[2] ^ 1]) + text[3:]
    failure = run([checker, "--linked"], input=bad, capture_output=True)
    if failure.returncode != 1 or failure.stderr != b"graph experiment failed\n":
        raise ValueError("Did not reject the wrong call target cleanly")
    print("Wrong call destination rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, help="Also build and count a local MD-Core Q35 checkout")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        main(Path(directory))
    if args.core:
        core_counts(args.core.resolve())
