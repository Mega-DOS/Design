# Can stock Clang link C++ with an LP64 Mega-DOS caller?

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Host experiment for [Wayfinder #23](https://github.com/Mega-DOS/MD-Design/issues/23).** Yes, for a small freestanding example. A C23 caller and two C++20 translation units linked with the [MD-Core entry stub](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/programs/start.S) into one AMD64 PE32+ file. The test used Apple Clang 21.0.0 (clang-2100.5.3.3) on arm64 macOS and LLD 19.1.7 through Zig. No Cygwin headers or runtime libraries entered the build.

This experiment predates [ADR 0014](../docs/adr/0014-native-abi.md). Its LP64 objects still use Microsoft x64 calls. See the [separate call and entry probes](abi-probes.md) for what a native toolchain must change.

## What the host showed

| Target | `sizeof(long)` | `sizeof(void *)` | Observation |
| --- | --- | --- | --- |
| `x86_64-pc-windows-msvc` | 4 | 8 | The [current MD-Core target](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/tools/ports.py#L25-L27) emits AMD64 COFF. A 32-bit `long` cannot carry the test value. |
| `x86_64-pc-cygwin` | 8 | 8 | The same object format can carry LP64 code. The disassembly passes the first integer argument in RCX and returns the 64-bit result in RAX. |

Both C++ files emitted the same template specialization in a COFF COMDAT section. LLD selected one copy. Both wrappers branched to it. The image had one `.text` section at `0x40001000`, 117 bytes of code and padding, and no imports. [04 A2](../docs/specs/04-execution-abi.md#a2--object-files-static-libraries-and-program-units) leaves COMDAT selection outside the proposed bootstrap subset.

Adding a throw introduced unresolved references including `__cxa_allocate_exception`, `__cxa_throw` and type information for `long`. Separately, compiling the [protocol probe](../scripts/probe-readable.m) in GNUstep 2.0 ARC mode emitted `objc_msgSend`, `__objc_load` and a `.CRT$XCLz` startup section. These are examples of [runtime and initialization work](https://clang.llvm.org/docs/Toolchain.html#runtime-libraries) a port must handle.

**Limits.** The probe stopped at link and disassembly. It did not run in the guest, check the monitor's image envelope, prove stack bounds, exercise a standard library or demonstrate exception handling. The Cygwin target is a convenient probe. [The native ABI comparison](../docs/specs/04-execution-abi.md#comparing-x86-64-calling-conventions) still needs both calling conventions, independently built callers and runtime tests. The amount of LLVM customization remains unknown.

## Reproduce on macOS

From MD-Design, use a sibling MD-Core checkout containing the pinned revision and its Zig tool. Run in a temporary directory. The final link is expected to fail because the C++ runtime is absent.

```sh
set -eu
design=$PWD
core=$(cd ../MD-Core && pwd)
work=$(mktemp -d)
cd "$work"
git -C "$core" show 439628222cadf7b34fa2d9222be6575455d88123:programs/start.S > start.S
clang --target=x86_64-pc-windows-msvc -c start.S -o start.obj
for target in x86_64-pc-windows-msvc x86_64-pc-cygwin; do
    echo "$target"
    clang --target="$target" -ffreestanding -dM -E -x c /dev/null |
        grep -E '__SIZEOF_(LONG|POINTER)__'
done
compile_probe() {
    clang --target=x86_64-pc-cygwin -ffreestanding -nostdinc -mno-red-zone \
        -mgeneral-regs-only -fno-asynchronous-unwind-tables -fno-unwind-tables -O2 "$@"
}
link_probe() {
    "$core/.build/tools/ziglang/zig" lld-link /entry:start /nodefaultlib /fixed \
        /base:0x40000000 /subsystem:native /stack:4096,4096 /timestamp:0 \
        "/out:$1" start.obj main.obj one.obj two.obj
}
compile_probe -std=c23 -c -x c - -o main.obj <<'C'
static_assert(sizeof(long) == 8 && sizeof(void *) == 8);
extern long one(long), two(long);
long program_main(const void *record, unsigned long length) {
    return one(0x100000000L + length) == two(length) + 0x100000000L ? 0 : 1;
}
C
for name in one two; do
    compile_probe -std=c++20 -fno-rtti -fno-exceptions -c -x c++ - -o "$name.obj" <<CPP
static_assert(sizeof(long) == 8 && sizeof(void *) == 8);
template<class T> [[gnu::noinline]] T add1(T x) { return x + 1; }
extern "C" long $name(long n) { return add1(n); }
CPP
done
link_probe probe.exe
xcrun llvm-objdump -t one.obj two.obj
xcrun llvm-objdump -p -h -d probe.exe
compile_probe -std=c23 -fobjc-runtime=gnustep-2.0 -fobjc-arc \
    -S "$design/scripts/probe-readable.m" -o - | grep -E 'objc_msgSend|__objc_load|CRT'
compile_probe -std=c++20 -fexceptions -fcxx-exceptions -c -x c++ - -o two.obj <<'CPP'
extern "C" long two(long n) { if (n > 80) throw n; return n + 1; }
CPP
if link_probe missing-runtime.exe 2> errors; then exit 1; fi
grep __cxa_throw errors
cat errors
```
