# Native calls, archives and kernel entry

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

Host experiments for [Wayfinder #23](https://github.com/Mega-DOS/MD-Design/issues/23) separate the data model, argument registers and choice of archive member. They inform [ADR 0014](../docs/adr/0014-native-abi.md) and the [binary profile](../docs/specs/04-execution-abi.md#a2--object-files-static-libraries-and-program-units). No program ran in a guest.

Run [the script](../scripts/probe-abi.sh) from MD-Design on macOS with Xcode. The recorded run used arm64 macOS, Apple Clang 21.0.0 (`clang-2100.5.3.3`), Apple LLVM 21 tools and Zig 0.14.1 with LLD 19.1.7. It uses the sibling MD-Core checkout’s Zig by default. Set `ZIG` to override the path. Inspect the disassembly and archive maps in the output. The script prints the temporary directory containing the fixtures.

```sh
bash scripts/probe-abi.sh
```

## One message with five arguments

Compile [`read_chunk`](../scripts/probe-readable.m) to LP64 LLVM IR with ARC, `-O2` and no red zone. Give the wrapper, call and external declaration the same explicit LLVM convention, either `win64cc` or `x86_64_sysvcc`. Emit AMD64 COFF for each. Repeat with `-fno-optimize-sibling-calls` as in the [Stage 0 flags](https://github.com/Mega-DOS/MD-Core/blob/19aae37051e5b32298490b2415b31a06dd95e5e2/tools/build/ports.py#L25-L33).

| Calls | Sibling calls | Wrapper `.text` | Stack adjustment by wrapper | Final dispatch |
| --- | --- | ---: | ---: | --- |
| Microsoft x64 | Allowed | 70 bytes | 40 bytes | Call |
| System V AMD64 | Allowed | 49 bytes | 0 bytes | Tail jump |
| Microsoft x64 | Disabled | 65 bytes | 40 bytes | Call |
| System V AMD64 | Disabled | 52 bytes | 8 bytes | Call |

The receiver and selector take two slots before the three explicit arguments. Microsoft x64 needs one stack argument in addition to its home space. System V AMD64 can pass all five in registers. The stack column excludes the caller’s frame, hardware return address and any dispatch work. The code sizes exclude runtime registration sections. This single dispatch says little about complete system cost. Editing the fixture’s IR isolates register assignment. It cannot establish correct front-end lowering for aggregates or variadic calls.

## Two definitions in one archive

Use the Windows targets here to isolate the stock tools’ archive behavior. Give `read_block` the constant result 64 on AMD64 and 88 on ARM64. Link a separate caller per machine. Make one COFF library with AMD64 first and another with ARM64 first.

In both orders `llvm-nm --print-armap` put the ARM64 definition in the ordinary archive map and AMD64 in the EC map. The ARM64 link succeeded. Both AMD64 links extracted the ARM64 member and failed with `machine type arm64 conflicts with x64`. Compare the [COFF index](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#second-linker-member), LLVM 19’s [COFF index writer](https://github.com/llvm/llvm-project/blob/llvmorg-19.1.7/llvm/lib/Object/ArchiveWriter.cpp#L801-L820) and [LLD’s archive reader](https://github.com/llvm/llvm-project/blob/llvmorg-19.1.7/lld/COFF/InputFiles.cpp#L93-L100).

**Control.** Extract the intended member by name, compare it byte for byte with the input and create an ordinary single-target archive. All four links succeeded. Fixing the PE timestamp at zero gave identical output across input orders for each CPU. This tests target selection **before** ordinary archive lookup. It leaves the [universal directory](../docs/future-goals.md#universal-binaries) unimplemented.

## Two indexes and one ambiguous symbol

Run `python3 -B scripts/probe-archive-indexes.py` from MD-Design with the tools above. [The fixture](../scripts/probe-archive-indexes.py) builds two AMD64 COFF objects. Each defines `sum`. One returns 1 and the other 2. A third object calls `sum`. Construct the ordinary archives with Zig’s `ar`, then construct two archives by hand. Inspect the directory with Apple LLVM 21 `llvm-nm --print-armap` and inspect LLD 19.1.7’s linked output with `llvm-objdump -d`.

| Archive | Providers shown for `sum` | Linked return constant |
| --- | --- | --- |
| GNU writer | `one.obj`, `two.obj` | Index inspection only |
| COFF writer | `one.obj` | Index inspection only |
| Both indexes, symbol indices 1 then 2 | `one.obj`, `two.obj` | 1 |
| Both indexes, symbol indices 2 then 1 | `two.obj`, `one.obj` | 2 |

The two hand-built archives keep the same physical member order, first index, second member-offset table and symbol names. Only the two little-endian 16-bit indices for equal names change. Each archive still lists both definitions in both directories. Stock LLD linked both successfully and selected different code. This experiment uses ordinary host COFF objects and the stock subsystem for inspection. It exercises neither Microsoft LINK nor a native Mega-DOS linker.

[LLVM’s COFF writer](https://github.com/llvm/llvm-project/blob/llvmorg-19.1.7/llvm/lib/Object/ArchiveWriter.cpp#L692-L710) skips a repeated name. Checking two indexes against one another alone can therefore miss a definition. [LLVM’s reader](https://github.com/llvm/llvm-project/blob/llvmorg-19.1.7/llvm/lib/Object/Archive.cpp#L785-L845) recognizes the COFF form by the second `/` member. The [Mega-DOS contract](../docs/specs/09-native-tools.md#writing-and-checking-a-library) keeps both indexes. Its librarian retains every definition and its linker must reject the ambiguous demand in both orders.

## A jump followed by a native call

The [earlier C++ trial](clang-coff.md) showed that Cygwin gives LP64 and still passes the first integer argument in `RCX`. On the Clang build above, `-mabi=sysv` failed for both the Windows MSVC and Cygwin targets. A two-argument `long` addition with `__attribute__((sysv_abi))` used `EDI` and `ESI` on MSVC, retaining its 32-bit `long`. Cygwin diagnosed an ignored attribute under `-Werror`. A direct `x86_64-unknown-none-coff` build rejected non-Windows COFF in the backend.

For this one freestanding C23 routine, generate LP64 System V assembly with `x86_64-unknown-none-elf`. Remove the ELF `.type`, `.size` and GNU stack note directives and assemble the resulting instructions as AMD64 COFF. Link a nonreturning transfer adapter, a separate kernel stub and the C body. The adapter takes three test values in Microsoft registers to expose any accidental dependence on them.

The linked image shows `cli`, `cld`, a fresh stack from `R8`, address and length moved to `RDI` and `RSI`, clearing of all other general registers and a direct jump. The stub contains `call` followed by `ud2`. The C body compares the 64-bit length in `RSI` and reads the magic through `RDI`. With a 16-byte-aligned incoming stack the call itself accounts for the first eight bytes.

This narrow translation leaves relocations, section names, metadata and helper generation in real programs to be qualified. The script uses LLD’s stock `/subsystem:native` for inspection only. These files lack Mega-DOS identity. It neither boots firmware nor validates a live handoff, a complete compiler port or a kernel stack bound.

## Subsystem survey

The [PE specification](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#windows-subsystem), [Windows SDK definitions](https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/winnt.h#L19159-L19174), [LLVM](https://github.com/llvm/llvm-project/blob/main/llvm/include/llvm/BinaryFormat/COFF.h#L614-L631), [GNU binutils mirror](https://github.com/RTEMS/sourceware-mirror-binutils-gdb/blob/master/include/coff/pe.h#L154-L164), [Wine](https://github.com/wine-mirror/wine/blob/master/include/winnt.h#L3368-L3382) and [EDK II](https://github.com/tianocore/edk2/blob/master/MdePkg/Include/IndustryStandard/PeImage.h#L19-L25) tables checked did not list `0x444D` as a PE subsystem. The survey located no public allocation procedure. Private uses can be invisible. Keep the value provisional and [repeat the review before adoption](../docs/specs/04-execution-abi.md#distinguishing-mega-dos-from-windows).
