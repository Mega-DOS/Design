# 04 · Execution ABI

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Draft for review** · Requires [01 Jobs and memory](01-jobs-and-memory.md) and [02 Reference machine](02-reference-machine.md) · Informs 06, 07, 08 and 09

The loader hands one physical image to the kernel. The assembler starts with a private address space and two file grants. This specification traces how the machine gets from the first boundary to the second.

**Must** identifies an invariant. [ADR 0006](../adr/0006-first-reference-machine.md) selects x86-64 first. [ADR 0014](../adr/0014-native-abi.md) chooses one native calling convention per CPU. A2 fixes the bootstrap formats, native record layout and placement rules. [A3](#a3--disk-loader-entry-and-kernel-entry) and [A5](#a5--program-launch) specify the machine state before the first C call. The remaining numeric assignments and proposed handoff and launch encodings can change before ABI 1. Trap registers remain open. [05 Boot policy](05-boot-policy.md) decides which image can run. The [glossary](../../GLOSSARY.md) defines the shared terms.

## A1 · Calls between C and assembly

Use little-endian LP64 on x86-64. A byte is 8 bits. See [serialized bit order](12-streams-and-pipes.md#byte-operations) for the convention within a byte. Plain `char` is signed. C `short` is 16 bits and `int` is 32. The distinct types `long` and `long long` are both 64 bits, as are pointers. Use `long` for `int64_t`, `intptr_t`, `ptrdiff_t` and `intmax_t`, `unsigned long` for `uint64_t`, `uintptr_t`, `uintmax_t` and `size_t`, and `int` for `wchar_t`. Shared records use explicitly sized unsigned fields. Keep compiler-specific layouts, bit fields and native pointers out of serialized records.

Follow the [System V AMD64 processor supplement](https://gitlab.com/x86-psABIs/x86-64-ABI) for calls between native modules, including aggregate classification and returns, register preservation and variadic calls. Use binary32 and binary64 for `float` and `double`, and 80-bit extended precision in 16 bytes for `long double`. Implement each facility with its final calling rules as the compiler grows. Disable the red zone throughout, including user programs.

Equal width leaves `long` and `long long` distinct in C. They have different conversion ranks and can select different `_Generic` associations. Match the declared type even when both values occupy a single register. A restricted compiler can reject a facility it cannot yet lower correctly. It must never give accepted calls a private, simpler layout.

| Boundary | Proposed rule |
| --- | --- |
| Published C interface to assembly or another language | Prefer fixed prototypes, explicitly sized integers and pointers, scalar results or caller-provided output buffers. Ordinary C modules can pass and return structures by value. A shared header alone creates no long-term compatibility promise. |
| Assembly helper | Document clobbers, preserve the native callee-saved set, align the stack for each call and keep no live data below the stack pointer. Account for return addresses, padding and outgoing arguments. |
| Floating-point and vector state | Keep the initial public interfaces integer-only. Preserve all enabled user state across a thread switch or deny access until restored. Include any state used implicitly by generated code. |
| Other language runtimes | Export a C entry point. Keep object ownership, unwinding and runtime metadata on the originating side. Translate failures into explicit status values. |

Confine the [UEFI x64 calling convention](https://uefi.org/specs/UEFI/2.11/02_Overview.html#x64-platforms) to the firmware adapter. This includes entry from firmware, firmware calls and any future callbacks. [A3](#preparing-to-leave-firmware) excludes callbacks during bootstrap. Isolate [UEFI runtime services](https://uefi.org/specs/UEFI/2.11/08_Services_Runtime_Services.html) in that adapter too. The Stage 1 reference port permits [restricted variable operations](02-reference-machine.md#m2--x86-64-reference-configuration) after independent startup. This does not extend boot services or permit firmware calls on the warm transfer path. The kernel, HAL outside that adapter, drivers, services and applications share one native calling convention. A future Arm binding can use [AAPCS64](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst) without changing the records.

A pointer passed within one process borrows the stated byte range until return. A callee that queues work must copy the data or acquire an explicit longer-lived grant before returning. A pointer from one process has no meaning in another.

### Comparing x86-64 calling conventions

**Native choice.** For a simple sequence of integer or pointer arguments use RDI, RSI, RDX, RCX, R8 and R9 in order. No mandatory home area is needed. With [Microsoft x64](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention), RCX, RDX, R8 and R9 carry the first four and the caller reserves 32 bytes of home space. The [Readable method](../../scripts/probe-readable.m) has five arguments counting the receiver and selector. All five fit in native argument registers. A kernel reached from a monitor can use the native convention without reproducing a firmware call.

For nine `uint64_t` arguments the caller aligns `RSP` to 16 bytes before `call`. On entry the return address is at `[RSP]` and arguments seven through nine are at offsets 8, 16 and 24. Return a single `uint64_t` in `RAX`. Restore `RBX`, `RBP`, `R12–R15` and the stack, and keep DF clear across calls. An asynchronous interrupt must preserve every interrupted value its handler can change, including caller-saved registers. Apply the full processor supplement for mixed classes and stronger alignment requirements.

**Bootstrap comparison.** Check the choice against Microsoft x64 using the same LP64 sources, no red zone and the same COFF and PE32+ requirements. Exercise integer and pointer calls in both directions across C and assembly. Include register exhaustion, structure arguments and returns, variadic calls and preservation of machine state. Measure stack bounds along whole paths, emitted code size, runtime helpers and changes required to the tools. Use small host fixtures for cases beyond the current native compiler. Record gaps before freezing ABI 1.

The [first host experiment](../../research/clang-coff.md) linked a freestanding C23 caller to two C++ objects. Clang's Windows MSVC target and its Cygwin target both emit AMD64 COFF but disagree about `long`. The [calling convention probe](../../research/abi-probes.md) varies the call separately while keeping the LP64 data model. [Wayfinder #23](https://github.com/Mega-DOS/Design/issues/23) tracks the remaining profile and conformance work.

**Later interoperability.** As facilities become available, exchange objects between the [base and extended builds](09-native-tools.md#one-suite-two-builds) in both directions. Test Objective-C dispatch. Exercise C++ exception handling within the C++ runtime and translate failure at a C entry point. The runtime ABIs remain separate choices. These tests add no Stage 0 prerequisites.

## A2 · Object files, static libraries and program units

The bootstrap uses the [PE/COFF formats](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) for the following stages of a single-target build. [Universal binaries](../adr/0013-coherent-representations.md#a-portable-file-keeps-its-bytes) and [installer packages](../future-goals.md#executables-and-installers) can come later.

| Extension | Format | Role |
| --- | --- | --- |
| `.OBJ` | Relocatable COFF object | The compiler or assembler emits sections, symbols and link-time relocations. |
| `.LIB` | Static COFF archive | The librarian indexes `.OBJ` members by symbol. The linker selects the members needed by the program. |
| `.EXE` | PE32+ image | The linker emits one serialized Mega-DOS program unit. |

For example, the linker can resolve a call from `COPY.OBJ` to a routine in `IO.LIB` and produce `COPY.EXE`. It resolves the COFF symbol references at link time and emits only the image base relocations needed at load time. The command runs without either build input. Renaming an object or archive to `.EXE` cannot make it executable.

**Compatibility boundary.** Aim for full, correct COFF and PE32+ support in the Buildchain. Follow the standard encodings and preserve their meanings. The [binary profile](../../GLOSSARY.md#building-and-checking-software) for experimental ABI 0 limits what the bootstrap tools must handle. Broaden format support as the tools mature. A reader can recognize a valid file and still diagnose an unsupported feature or an incompatible target.

A1 governs data widths and calling conventions. An AMD64 COFF machine tag alone cannot establish ABI compatibility. Give Mega-DOS extensions explicit identification and versioning. Keep native role, feature and [assurance checks](06-base-languages.md#checking-an-objects-roles) when widening the readers. Reading a foreign PE32+ image implies no ability to launch it.

**Bootstrap subset.** Start with ordinary sections, symbol and string tables, the [two AMD64 relocations](09-native-tools.md#amd64-link-time-relocations) and indexed static archives. Read selected members within a bounded workspace. Leave import libraries, implicit linker directives, COMDAT selection and Windows debugging records outside the initial requirements. Diagnose unsupported features that affect the link, including the archive member and relocation site where applicable.

**The loadable unit.** A native program unit has a manifest and typed streams for code, immutable data, writable data, relocations and its own resources. Flattening that unit produces a single [PE32+ image](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format). A self-contained command can run from that stream alone. An application can own multiple units and shared resources. Its [ZIP representation](../adr/0001-program-units-and-applications.md) belongs to application interchange.

**Minimum for self-hosting.** The only file types the base system needs to understand are executable units and text files. Basic properties are optional. The proposed first implementation stores each linked unit directly as a PE32+ stream and uses plain text for sources, headers and build instructions. The filesystem handles `.OBJ` and `.LIB` as ordinary byte streams. Only the build tools interpret their contents.

At Stage 0 the tools can exchange the same byte streams through memory or files and need only the formats their own build uses. Both Stage 1 offline builds must work without extended properties, a type registry, ZIP, a general serialization service or a filesystem that can split a unit into named streams. At Stage 1 the native toolchain must also produce every executable required for the next boot, including the platform loader.

### Loading a fixed image

Derive one bounded image description from the PE headers and section table. The same validation and mapping rules apply when a native unit manifest supplies the description directly. The disk and monitor paths can use the same checks with different byte sources.

- Check architecture, ABI, entry point, image size, section count, bounds and alignment before mapping. For each region distinguish initialized bytes, memory extent and permissions. [PE file alignment](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#section-table-section-headers) can round the raw size above the virtual size. Exclude padding, zero the uninitialized tail and clear unused bytes on exposed pages.
- Statically link the bootstrap units. Reject unsupported directories or fix-ups that affect loading, unresolved imports, overlapping mapped pages, writable executable aliases and entry points outside aligned, initialized executable code. Reject out-of-range relocations before applying them. Keep the firmware loader’s relocation requirements separate from the fixed placement of the first kernel.
- Use the linker’s declared virtual base for an ordinary user unit. Default to `0x40000000`. Reject a conflict in that address space. Two processes can use the same virtual addresses with private backing frames. Keep load-time rebasing of user units outside the first profile.
- Give the first independently linked kernel a fixed physical load address in the machine profile. Enter with the required [identity mappings](#a3--disk-loader-entry-and-kernel-entry). Once resident, copy the kernel, HAL and Monitor to other frames and remap their linked virtual addresses to the copies. Aliasing the same physical frames cannot free them. Keep the [next load area reclaimable](07-microkernel-and-hal.md#placing-and-starting-a-replacement). Use the [Q35 bounds](#fixed-placement-on-q35) for the first experiment.

**Experimental ABI 0 on AMD64.** Require COFF characteristics `0x0022` for an ordinary program and `0x0023` for the [first independent kernel](#first-independent-kernel). Only the kernel sets the relocations-stripped bit. Both native profiles require fixed placement and an empty base relocation directory. Reject a change to that bit even if every other field matches. Check the [EFI application](#a3--disk-loader-entry-and-kernel-entry) separately.

**Sections.** On the reference machine use 4 KiB memory alignment. Default to 512-byte file alignment and accept 4 KiB file alignment to facilitate direct mapping. Keep PE headers out of ordinary process mappings. Permit multiple pages per section within the target’s address and resource limits. Omit empty sections.

| Section | Contents | Mapped permissions |
| --- | --- | --- |
| `.text` | Initialized machine instructions, including entry | Read and execute |
| `.rdata` | Constants and immutable tables | Read |
| `.data` | Initialized mutable data | Read and write |
| `.bss` | Zero-initialized storage with zero raw size | Read and write |

Keep `.bss` available to the assembler. For ordinary programs emit it separately by default. An explicit build option can fold it into the zero-filled tail of `.data` if alignment and permissions agree. Record the choice and recompute all affected addresses before applying relocations. Emit zeros for any part of that tail covered by file alignment. A loader must zero the remaining virtual extent. Expose no file padding or residual frame contents. See the [PE section header rules](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#section-table-section-headers).

For example, put an eight-byte pointer at `0x40003000` in `.data` and let it point to a 4,088-byte zero-filled array with eight-byte alignment. A separate `.bss` puts the array at `0x40004000` and requires two writable pages in total. Folding puts it at `0x40003008` and needs one. At file alignment 512, the folded layout supplies the first 504 zero bytes in the file and leaves 3,584 for the loader. Verify the pointer and all 4,088 bytes in each layout.

06 defines source restrictions. [09 Native tools](09-native-tools.md#selecting-objects-and-library-members) covers selection and the evidence each tool supplies. Dynamic linking, plug-ins and [multi-target packaging](../future-goals.md#universal-binaries) are outside the bootstrap demonstration.

### Identifying a native binary

**Version the contract independently.** ABI 0 is experimental. Rebuild disposable fixtures when it changes. Never bless an old Microsoft x64 or LLP64 object by adding a label. Aim to freeze ABI 1 during Stage 0. A new compiler, OS release or optional feature alone does not change that generation. Advance it for an incompatible change. A consumer must explicitly support the given generation. It cannot infer compatibility from a smaller number.

Use the same **32-byte fixed record** for an object and a native image. Offsets below are hexadecimal. Multibyte integers are unsigned and little-endian, naturally aligned relative to the record. Decode from bytes. The record itself can start at an odd file offset.

| Offset | Size in bytes | Field |
| --- | ---: | --- |
| `00` | 8 | ASCII `Mega-DOS` without a terminator |
| `08` | 2 | Record schema version |
| `0A` | 2 | Record length in bytes, exactly 32 in the first schema |
| `0C` | 2 | ABI generation |
| `0E` | 2 | COFF machine, `0x8664` for AMD64 |
| `10` | 1 | Data model, LP64 on x86-64 |
| `11` | 1 | Calling convention, System V AMD64 under A1 on x86-64 |
| `12` | 1 | Binary role mask |
| `13` | 1 | Flags |
| `14` | 4 | Required CPU features |
| `18` | 4 | Required runtime features |
| `1C` | 4 | Required loader features |

**Ordinary AMD64 example.** For experimental ABI 0 use schema 1, LP64 ID 1 and A1 convention ID 1. The [`COPY.OBJ` example](09-native-tools.md#object-contents) carries the following program record at decimal offset 159. With the same role and no extra requirements, `COPY.EXE` carries these bytes at `0xA0`.

```text
4D 65 67 61 2D 44 4F 53  01 00 20 00 00 00 64 86
01 01 01 00 00 00 00 00  00 00 00 00 00 00 00 00
```

**Roles.** Use `0x01` for an ordinary program, `0x02` for a service, `0x04` for a driver, `0x08` for the microkernel, `0x10` for a platform loader and `0x20` for a shared library. Reserve `0x40` and `0x80`. Reserving a library role imposes no dynamic linking requirement. A role constrains the use of a binary. Only the launch or boot policy can give it authority.

An object must have at least one checked role. An image must have exactly one. For example, `0x09` on a checked arithmetic object permits use in either a program or the kernel. The selected image role must occur in every included object’s mask. [06 C1](06-base-languages.md#checking-an-objects-roles) defines how a producer checks the requested set. The [A4 module role](#a4--handoff-directory) describes startup responsibility and has its own encoding. For example, kernel role 1 in that directory corresponds to binary bit `0x08`. Never copy one field into the other.

For each of the three feature sets take the bitwise union over all included objects. Exclude unselected members. Reject a union exceeding the build target. For example, selecting a routine requiring AVX2 either adds the requirement to the executable or fails the build. The loader checks the result against available facilities before execution. An optional instruction in an unselected member cannot raise the baseline.

| Producer | Consumer check |
| --- | --- |
| Compiler through assembler, or hand-written assembly | Emit one link-only `.mdabi` section per native COFF object. Check it against the COFF machine and requested target. For a restricted build with the native tools also emit [`.mdcall`](09-native-tools.md#bootstrap-call-records). A [host cross-build](09-native-tools.md#qualifying-the-checker) can carry the proof separately. All native objects still need `.mdabi`. |
| Librarian and linker | Preserve the member records. Check every direct object and every selected member. Require compatible roles and the same ABI. Combine their requirements within the declared target limits and emit one canonical image record. Remove the input sections. |
| Native image writer | Use a Mega-DOS PE subsystem and put the image record at the end of the DOS stub immediately before `PE\0\0`. Preserve the standard PE offset. Emit a real EFI application for the firmware path in A3. |
| Inspector and loader | Require the subsystem **and** record for a native image. Check the requested role, machine, ABI and all requirements against the headers, actual target and available facilities. An image that only resembles a native image must fail before activation. |

Reject missing, duplicate, truncated or contradictory declarations, unsupported versions or required features and nonzero reserved fields. Bound all offset and length arithmetic before accessing a record. Report the affected input, expected target and mismatch. An explicit firmware build may use the adapter described in A3. Ordinary links must reject foreign objects. Neither these checks nor the signature bytes authenticate a publisher.

**Finding the record.** Validate the MZ header, read the little-endian `e_lfanew` at file offset `0x3c` and check the PE signature and header bounds there. Check for underflow and sufficient stub space before reading the fixed record at `e_lfanew − 32`. Never search for a matching string. A future schema can put bounded extension bytes immediately **before** this record, toward lower offsets. The fixed record stays in place. Reject extensions under the first schema.

**Sizing example.** A record at `0xa0` ends at a PE signature at `0xc0`. Add 4 signature bytes, a 20-byte file header, a 240-byte optional header and 40 bytes per section. One section ends the headers at 496 bytes. Four take 616 bytes, rounded up to 1 KiB at the default file alignment. Compute the actual size with checked arithmetic.

**Implementation boundary.** [Core #52](https://github.com/Mega-DOS/Core/issues/52) used the experimental 16-byte `MD0-SYSV-LP64-NR` marker at DOS header offset `0x24` and in [link-only inputs](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/tools/build/x86_native.py#L75-L106). Its [one-section program](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/monitor/docs/program.md#accepted-image) exercises a smaller profile. Rebuild those fixtures for the new record. The [first independent kernel](#first-independent-kernel) binds the experimental numbers below. [Wayfinder #23](https://github.com/Mega-DOS/Design/issues/23) retains the wider assignments, archive profile and independent tool exchange.

### Distinguishing Mega-DOS from Windows

Use a distinct [PE Subsystem](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#windows-subsystem) for native images. Windows `NATIVE` (1) already has a meaning. The candidate `0x444D` spells `MD` in file order. The [survey](../../research/abi-probes.md#subsystem-survey) found no matching assignment in the tables checked. This is **provisional**. Before adoption, repeat the check, request an assignment if there is a registry and otherwise announce the proposed use for collision review. Make no assumption about how a foreign loader will react to an unknown value.

Supply a replaceable, working 16-bit DOS stub. It must identify Mega-DOS and exit unsuccessfully under DOS. Preserve `MZ`, the pointer to the PE header and the reserved ABI record on replacement. The default message is

> This program requires Mega-DOS.
>
> Your DOS is insufficiently Mega.

**Before freezing ABI 1.** Publish the exact record and section layouts, relocations with range and overflow rules, archive indexes, placement constraints, rejection cases and complete byte examples. A second implementer must be able to assemble, link, inspect and load the examples using the documentation alone. Exchange inputs in both directions. Distinguish a well-formed unsupported target from a malformed file.

### First independent kernel

[Design #49](https://github.com/Mega-DOS/Design/issues/49) binds the first AMD64 kernel for [Q35 path 5](#q35-path-5). Build the [restricted outputs](06-base-languages.md#first-independent-kernel-build) separately. The disk loader prepares the in-memory image and jumps directly to the kernel’s entry stub. Image `go` does the same without firmware. [ADR 0008](../adr/0008-bootstrap-handoff.md#what-belongs-to-the-first-independent-kernel) explains the temporary driver packaging.

**One writer and two readers.** The writer reports the layout it emitted. One bounded reader operates on a stable byte source with an exact length, independent of EFI I/O and monitor buffers. Link it into each producer. A second, offline inspector decodes the file independently. Share the specification and fixtures. Neither reader uses the writer’s layout code or the other reader’s parser. Compare all three reports before publishing.

| Target | Identification |
| --- | --- |
| Outer firmware application | AMD64 PE32+, EFI subsystem **10**, EFIAPI entry. Check under A3, including its own relocation needs. Never accept it as the kernel. |
| Kernel file | AMD64 PE32+, provisional subsystem **`0x444D`**, only binary role **`0x08`**. Use the [allocation review](#distinguishing-mega-dos-from-windows) before adoption. Repeat the table and registry checks, seek allocation or public collision review and resolve conflicts before freezing. |
| Loaded kernel | One A4 module with a nonzero local ID, **directory role 1**, absolute stub entry and zero recipe fields. Map the meanings explicitly. The embedded driver is data here. |

**Header.** Use exactly the first 160 bytes of the [Core ABI 0 stub](https://github.com/Mega-DOS/Core/blob/542a3c1dd741ebc2d05e34d4844b1a269c149271/tools/build/program.py#L20-L34) for this experiment. At offset zero write `MZ`, followed by 13 little-endian 16-bit words (decimal) `160 1 0 4 16 65535 6 256 0 0 0 64 0`. Put a 32-bit `0xC0` at `0x3C`. At `0x40` put `0E 1F BA 0E 00 B4 09 CD 21 B8 01 4C CD 21` followed by the two default ASCII lines above, each ending in CR LF, then one `$`. Zero all other bytes through `0x9F`.

Require this [record](#identifying-a-native-binary) at `0xA0` and `PE\0\0` at `0xC0`. Use schema 1, length 32, ABI 0 and AMD64. Data model 1 means LP64. Convention 1 selects A1 System V AMD64 without a red zone. Set only the kernel role, with flags and all three masks zero. No extra CPU, runtime or loader features are admitted. Check the base machine requirements independently. Reject a selected object requiring more. Check the entire stub and reject extra declarations. Never search sections for the marker. Even a complete record in a resource cannot replace the canonical declaration.

```text
4D 65 67 61 2D 44 4F 53  01 00 20 00 00 00 64 86
01 01 08 00 00 00 00 00  00 00 00 00 00 00 00 00
```

**Exact PE subset.** Use little-endian values. All unprefixed offsets are decimal. Zero all unspecified header fields and header padding. Check every addition, alignment, count and span before use, including actual source length.

At file offset 196 put the 20-byte COFF header. Require machine `0x8664`, 1–4 sections, optional header length 240, characteristics `0x0023` (executable, large-address aware, relocations stripped). No timestamp or symbols. The following offsets are relative to the optional header at file offset 216.

| Offset | Field width | Value |
| --- | --- | --- |
| 0 | 16 bits | PE32+ magic `0x20B` |
| 4, 8, 12 | 32 bits each | Raw code size, sum of raw initialized data sizes, separate `.bss` virtual size. Absent sections contribute zero. |
| 16, 20 | 32 bits each | Entry RVA and code base RVA `0x1000` respectively |
| 24 | 64 bits | [Image base](#fixed-placement-on-q35) `0x400000` |
| 32, 36 | 32 bits each | Section alignment 4,096 and file alignment 512 or 4,096 |
| 56, 60 | 32 bits each | `SizeOfImage` and `SizeOfHeaders` |
| 68 | 16 bits | Native subsystem `0x444D` |
| 72, 80 | 64 bits each | Identical [bootstrap stack allocations](#initial-stack-size) |
| 88–239 | 152 bytes | All zero, including heap sizes, directory count and all directory slots. No imports, TLS or load fixups. |

Section headers start at file offset 456. For each 40-byte row use the zero-padded eight-byte name, then 32-bit virtual size, RVA, raw size and file offset at 8, 12, 16 and 20. Zero bytes 24–35. Require the exact 32-bit characteristics at 36. Use each section at most once in the following order. Require nonempty `.text`. Omit other empty sections.

| Name | Characteristics | Initialized length | A4 rights |
| --- | --- | --- | --- |
| `.text` | `0x60000020` | Virtual size | 5 (RX) |
| `.rdata` | `0x40000040` | Virtual size | 1 (R) |
| `.data` | `0xC0000040` | Smaller of raw and virtual sizes | 3 (RW) |
| `.bss` | `0xC0000080` | Zero | 3 (RW) |

Start the file walk at the section table end rounded up to file alignment (`SizeOfHeaders`). Pack raw spans consecutively to exact EOF. For `.text` and `.rdata`, raw size equals virtual size rounded up to file alignment. For `.data` allow a positive aligned raw size up to its own virtual size rounded up to file alignment. A folded zero tail starts with any zeros emitted inside the raw span. For `.bss` require raw size and file offset zero. Start the RVA walk at `0x1000` and advance by each virtual size rounded up to 4096. End exactly at `SizeOfImage`. Require the entry RVA inside initialized `.text`. Match the exact stub target against the checked build. No overlap, gap between sections, trailer, or rebasing.

**Build identity.** Each identity in A4 `BLDS` is the 32-byte raw SHA-256 digest of its own final file. The producer comes first, followed by the selected kernel. This gives a 72-byte body (8 + 32 + 32). Hash every byte including headers, padding and embedded data. On disk identify the final EFI file before firmware relocation, using separately recorded build evidence for the selected boot file. On warm entry identify the outgoing monitor by the original kernel digest retained in protected storage on admission. Never hash mutable live pages to recover a file identity. No file embeds its own digest.

For either origin, obtain the expected kernel length and digest from the independently checked build selection. Require them to match the complete stable input, even for an upload. Bind the driver’s own identity, extent and entry, link map, stack budgets and proofs to the selected artifacts in separate build evidence. Neither a recomputed label supplied by the candidate nor an ABI match establishes selection or authenticity. Compare the placed bytes and mappings separately under [A4](#last-check-before-the-jump).

**One description.** Compare file length and digest, ABI fields, subsystem, base, alignments, header and image sizes, absolute entry, stack bytes and ordered sections. For each compare name, file offset, raw size, RVA, initialized length, virtual size, page extent and rights. Verify all mapped bytes including zero-fill. Stage the candidate and its evidence separately. Replace the working set together only after agreement and the restricted build checks. On any error report the first failed check and preserve the previous file and evidence byte for byte. Preserve the [separate semantics of submitted `go`](07-microkernel-and-hal.md#placing-and-starting-a-replacement).

### Fixed placement on Q35

Limit the whole file to **2 MiB** so it fits the [empty upload pool](https://github.com/Mega-DOS/Core/blob/542a3c1dd741ebc2d05e34d4844b1a269c149271/monitor/docs/operator.md). Check actual free buffer space independently. Use the **4 MiB** physical and linked window [`0x400000`, `0x800000`). Both [captured Q35 layouts](https://github.com/Mega-DOS/Core/blob/542a3c1dd741ebc2d05e34d4844b1a269c149271/microkernel/docs/placement.md#repeat-the-two-q35-cases) show 1,024 conventional frames here, within [`0x382000`, `0x800000`) with attributes `0xF`. ACPI NVS begins at the limit. These are measurements of older boots. Repeat the check against actual ownership.

1. Require `ImageBase = 0x400000` and `SizeOfImage ≤ 0x400000` including the unmapped header page. The exact physical destination is [`0x401000`, `ImageBase + SizeOfImage`). Leave the header virtual page unmapped. Check incoming virtual conflicts separately. Keep permanent allocations outside the window. An unrelated physical pin beyond this destination stays charged and can block a larger replacement.
2. Before writing one byte, reclaim and reserve **every** destination frame under [K1](07-microkernel-and-hal.md#placing-and-starting-a-replacement). Reject a hole, unsafe RAM, a single remaining owner, a live source alias or insufficient capacity. Protect the active transfer code, stack, tables, exception path, handoff, scratch and device claims. When old and new kernels share linked addresses, use a transfer path reachable under both translations outside the conflicting virtual range. Keep current and incoming translations valid through the switch. Never assume a virtual address identifies free physical backing.
3. Clear destination pages with execution disabled. Copy only initialized bytes at the declared RVAs. Keep file padding private and zero the remaining virtual bytes and unused page tails. Remove writable aliases before making code executable. Verify final bytes, permissions and stub address. Only the mapped sections appear as identity-mapped A4 kind 6 pages. Keep the complete source stable for [A4’s last check](#last-check-before-the-jump).
4. After establishing the [native frame inventory](07-microkernel-and-hal.md#the-first-native-page) and before offering a prompt, reserve distinct backing outside the window for **all** mapped pages. Quiesce mutations and device access, copy the current contents, verify and switch all mappings together at unchanged linked addresses. Keep switch code, stacks, fault handling and tables safe during the change. Enforce the same permissions and alias checks. Retire stale translations and every remaining CPU and device reference before releasing the originals. Failure to establish a safe move stops startup.
5. Count unique physical frames in each phase under [M3](02-reference-machine.md#m3--physical-accounting). At full size charge up to 1,023 incoming frames plus 1,023 resident copies during the move. Add retained RAM and all other live backing including any previous system, source, new stacks, transfer state and tables. A source already inside the outgoing monitor pool adds no second charge. Release A4 workspace as a group under [its own rules](#firmware-ranges-and-current-ownership). Do not count reclaimed window space until it is actually free.

### Kernel byte example

Use this synthetic input for [Core #54](https://github.com/Mega-DOS/Core/issues/54). It traps deliberately. It exercises the format without supplying a working kernel, driver or stack proof. Use the exact header above with file alignment 512, entry RVA `0x1000`, both stack fields 16,384 and zero file padding. Four rows end at 616. Headers round to 1,024 bytes. The file is 2,560 bytes. `SizeOfImage` is `0x204000`.

| Section | File offset | Raw | RVA | Virtual bytes | Contents before padding |
| --- | ---: | ---: | --- | ---: | --- |
| `.text` | 1,024 | 512 | `0x1000` | 9 | `E8 02 00 00 00 0F 0B 0F 0B` |
| `.rdata` | 1,536 | 512 | `0x2000` | 32 | Copy the ABI record above with its role byte changed to `04` as inert test data |
| `.data` | 2,048 | 512 | `0x3000` | 3 | `11 22 33` |
| `.bss` | 0 | 0 | `0x4000` | 2,097,152 | No file bytes |

The file SHA-256 in hex is `eb9761271869cb425ca852cf637f2cd3b72f81b5f57a023f02b03ecb3b0800ac`. At `0x401000` the call targets `0x401007`, with a trap at the return site `0x401005`. The contiguous initialized and zeroed pages [`0x401000`, `0x604000`) hash to `6403ee141fd1e0af0a8ad11f15a12e84c89be1093bb4214e9cad27edec86805f`. The two image copies together occupy 1,030 frames. A separate page-aligned source takes one frame and the example stack four. These figures exclude all other live claims.

**Six separate refusals.** Start each with the original bytes. Offsets and replacement bytes below are hexadecimal. Test both parsers directly so a digest mismatch cannot hide a missed structural check.

| Fault | Change | First violated rule |
| --- | --- | --- |
| Stale ABI | `AC ← 01` | Generation must be zero |
| Substituted role | `B2 ← 01` | A command cannot enter as a kernel |
| Decoy | Copy the original 32 bytes at `A0` to `600`, then zero `A0` | The only declaration belongs immediately before PE |
| Unsafe permissions | `1EF ← E0` | Writable executable text |
| Entry past initialized code | `E8 ← 09` | RVA `0x1009` is the first byte of file padding |
| Load fixup | Put `06 00 00 00` at `144` and `00 20 00 00 0C 00 00 00` at `170` | A base relocation directory is unsupported |

### Initial stack size

For [restricted builds](06-base-languages.md#c1--what-the-bootstrap-must-build), require a check of the explicit stack budget before publication under [09 N3](09-native-tools.md#explicit-stack-budgets). Programs outside the proof requirement, including unselected Executive services and the native tools, supply a stack allocation size without a static proof. Both use the same launch interface. The call graph and proof stay in the build.

For a Mega-DOS user program, round the initial thread’s requested size up to a whole target page. [09 N2](09-native-tools.md#ordinary-program-stack-requests) resolves ordinary Stage 0 object requests before this step. Write that same byte count into both [PE32+ optional header fields](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#optional-header-windows-specific-fields-image-only), `SizeOfStackReserve` at offset 72 and `SizeOfStackCommit` at offset 80. Both are little-endian `u64` values relative to the optional header. A native unit manifest supplies the same size. Exclude the guard page.

The loader must reject truncated fields, zero, unequal or unaligned sizes, and any size that cannot be represented or mapped safely with its guard. A user module selected during boot carries the validated size in its A4 startup recipe so it can start after the loader retires. A5 uses this size for the initial thread only.

For the [first independent kernel](#first-independent-kernel) use those same two PE fields for the **bootstrap stack only**. Require both to match the checked build’s positive, page-rounded bootstrap budget. Each producer reserves exactly that much fresh usable backing as A4 kind 4 and leaves a separate lower virtual guard unmapped under Mega-DOS mappings. Verify capacity, guard and the A3 stack top before transfer. Budget the loader, later kernel stacks, separate entries and emergency stacks independently. No user launch recipe supplies this stack.

## A3 · Disk loader entry and kernel entry

The first Mega-DOS instruction belongs to a platform adapter. On x64 UEFI, emit the disk loader as a PE32+ [EFI application](https://uefi.org/specs/UEFI/2.11/02_Overview.html) with machine `0x8664` and subsystem `10`. Use the installed [named boot option](02-reference-machine.md#m2--x86-64-reference-configuration). The [removable-media default](https://uefi.org/specs/UEFI/2.11/03_Boot_Manager.html#removable-media-boot-behavior) is `EFI/BOOT/BOOTX64.EFI`. Accept the [EFI image handle and system table](https://uefi.org/specs/UEFI/2.11/04_EFI_System_Table.html#efi-image-entry-point) through `EFIAPI`. A native adapter documents its reset state and source of hardware information. Both supply the loader with a memory map, hardware description, boot I/O and the ability to finish that I/O. An adapter unable to persist an attempt must report that limitation to 05.

**Boot source.** Record `BootCurrent` when present and the actual [loaded image device and path](https://uefi.org/specs/UEFI/2.11/09_Protocols_EFI_Loaded_Image.html#efi-loaded-image-protocol). Resolve the device handle before leaving boot services. Copy the relevant device path, controller and namespace evidence, GPT disk GUID, ESP partition number and unique partition GUID into bounded handoff data alongside the selected installation identity. Keep the values needed to match the disk independently of firmware handles. A boot option number provides context only. Recovery may have a different source from the installation it inspects.

Finish policy selection and check completion of Mega-DOS’s own boot I/O requests, including those issued through firmware, before retiring platform services. Follow [the final transaction](#preparing-to-leave-firmware). A successful exit allows trusted startup code to take control. Check both stack budgets and [image placement](#fixed-placement-on-q35) independently of that result. Keep potentially reachable memory reserved until the HAL has contained inherited device access under [07 K2](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read).

**Early stacks.** Keep the firmware-provided stack for all UEFI execution. Check entry conditions and the loader’s own budget against the platform contract under [C6](06-base-languages.md#assembly-contracts). Keep its whole live backing protected through the final switch after successful exit. The loader must reserve the kernel’s separately budgeted bootstrap stack in the A4 physical map before handoff. Neither stack depends on the Executive reading a user program header. The link checks apply even before installing our page tables. Guard pages take effect only once Mega-DOS controls the active mappings.

**x86-64 kernel entry.** Keep paging active in 64-bit mode on one bootstrap CPU. [UEFI supplies initial mappings](https://uefi.org/specs/UEFI/2.11/02_Overview.html#x64-platforms). Reserve all live page tables, exception state and stacks until replaced. Apply [02 M4](02-reference-machine.md#m4--from-disk-loader-to-independent-operation) to firmware device queues and buffers before releasing any boot services memory. Keep fault handling available through the change of mappings.

- Enter at ring 0 in long mode with maskable interrupts disabled and the direction flag clear. Pass the physical handoff directory address in `RDI` and its exact byte length in `RSI`. Set `RSP` to the 16-byte-aligned top of the dedicated bootstrap stack. Zero every other general-purpose register, including `RBP`. A direct branch or a jump through RIP-relative memory can leave all scratch registers clear.
- **Jump to a kernel-owned assembly stub.** There is no saved return address, home area or continuation in the loader or monitor. The stub’s ordinary System V `call kernel_entry` pushes an eight-byte return address inside the kernel. At entry to the C routine, `RSP + 8` is aligned to 16 bytes. Account for the call in the stack proof and trap if the routine returns. A direct jump to an ordinary C function would give it the wrong stack alignment.
- Identity-map the kernel entry, handoff pages and bootstrap stack. Keep live transfer code, translation tables and exception state reachable until replaced. The kernel can build the rest of its mappings from the physical inventory.
- The kernel must install its exception vectors and protected mappings before enabling interrupts or starting user code. Check the directory before using it to free memory or issue grants. Stop or reset on failure. A reset after a recorded trial consumes that attempt.
- Retire loader memory only after the last reference and outstanding transfer end. Keep the bootstrap stack reserved through the stack switch. No peripheral driver retains a firmware callback.

### Preparing to leave firmware

**Platform (Q141, Q145).** Require the documented x64 entry state, stack provision, mappings, valid service tables and conforming execution of the selected services. For the [x64 controls](https://github.com/Mega-DOS/Core/blob/24ec61fa46941c7dbd547f635877763c8ce6daed/docs/tools/build.md#where-the-firmware-proof-stops) rely on at least 128 KiB available at entry. Preserve the required 4 KiB available at a runtime service call. These are capacity conditions. Use the designated application entry and normal service returns. Permit **no firmware callback into Mega-DOS** during bootstrap, including event handlers. Omit any operation that needs one. A future bootloader may revisit this with explicit entry and nesting proofs. Check handles, table and protocol versions, operation slots, alignment, buffer extents, status and returned lengths before use. Refuse an unsupported environment. Keep an independent, backed failure path through entry, service retirement and the change of stacks.

**Preparation (Q137, Q142).** Use firmware page or pool services for bounded loader work while boot services are intact. Reserve exact addresses for fixed sections. Request loader code pages for executable backing and loader data for input, I/O, writable sections, tables, stacks, fault handling, handoff, map and retry storage. Check actual permissions and enforce [A2](#fixed-placement-on-q35) before filling or executing a section. Use exclusive pages for claims that must survive transfer. Start the acquisition log in the loader image. Reserve a record before requesting storage. Record owner, actual extent and alignment, purpose, live references and last use. Track pool allocations inside shared backing without double charging a page. Check every size, allocation, returned address and overlap. Retire only owned, unused storage with confirmed release. If preparation fails, unwind only what is safe and preserve the working boot set. Never overwrite a disputed destination.

Probe and grow buffers during preparation with checked arithmetic and a finite size and attempt budget. Charge old and new storage while both exist. Allow for growth caused by the allocations themselves, descriptor stride, normalization, live records, output encoding and retry. Finish I/O and policy changes. Freeze **both allocation and release** before taking the map for the first exit attempt. Keep the buffer and all transfer state backed throughout.

**Final transaction (Q138).** Permit at most [three exit attempts](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/include/private/uefi/exit.h) in total.

1. Restore the full map buffer capacity. Call `GetMemoryMap`, validate the returned size, stride, version, ranges and key association, then rebuild the [ownership records](#firmware-ranges-and-current-ownership) in place. Check each independent encoding limit. A map that fits its buffer can still overflow a handoff record.
2. Reconcile current claims and [fixed placement](#fixed-placement-on-q35). Simulate each mandatory phase through takeover, including protection, early storage, inventory, relocation, recovery and selected startup obligations. Cover readiness for the path 5 prompt or the required independent read for a storage boot. Check exact usable ranges, alignment, mappings and simultaneous costs at each step. Back everything needed through transfer now. A later phase may depend on a specified earlier retirement only if that retirement itself fits without the released pages. Record the dependency and require verified retirement before spending a page. Count no speculative or circular release. Refuse a shortfall even on a retry. Identify the phase and limiting extent or budget in preallocated storage where safe.
3. With no intervening firmware calls, pass this map’s key and the original image handle to [ExitBootServices](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html#efi-boot-services-exitbootservices). On `EFI_INVALID_PARAMETER` from exit discard the stale key, map, derived records and plan. Retain actual acquisitions. Retry from step 1 only if an attempt remains. Firmware may already have shut down in part. After the first attempt permit only these two calls. No resize, console service, cleanup call or return to the boot manager.
4. Stop safely on any other failure, unsafe plan, exhausted bound or insufficient frozen space. Preserve live claims and apply [K7](07-microkernel-and-hal.md#k7--recovery-or-system-stop) if shutdown may have begun. Never jump on failure. Apply the [M4 handoff assumption](02-reference-machine.md#m4--from-disk-loader-to-independent-operation) only on `EFI_SUCCESS` from this exit attempt. Use only its final map, check all live reservations, make no more boot service calls and transfer once.

For example, eight 4 KiB pages hold 682 descriptors of stride 48 (32,736 bytes). A 683rd needs 32,784 bytes. Grow before freezing or stop. Keep the independent 65,536-byte v1 limits on `MDBH` and `MDPH`.

### EFI base relocations

The AMD64 EFI application must tolerate loading away from its preferred base. Keep `IMAGE_FILE_RELOCS_STRIPPED` clear. Derive the required sites from the [link-time relocations](09-native-tools.md#amd64-link-time-relocations) and final placement. Emit exactly one `DIR64` per `ADDR64` field whose target moves with the image. An internal `REL32` displacement and an ordinary integer stay unchanged when the image moves. Equal bytes at the preferred base cannot distinguish an integer from a pointer.

Group sites by the 4 KiB page containing their first byte. Order blocks by increasing page RVA and entries by increasing offset. Write the little-endian 32-bit page RVA and block size including the header, then 16-bit entries with type 10 in the high four bits and the page offset in the low twelve. Use a zero `ABSOLUTE` entry when needed for four-byte block alignment. Independently check the directory bounds and complete eight-byte sites against the expected set. Reject missing, extra, duplicate, overlapping, out-of-range or unsupported fixups.

Only when complete link evidence establishes that no address needs adjustment may the writer omit `.reloc` and give the directory RVA and size as zero. Reject a fixed-address EFI build. The [fixed native images](#loading-a-fixed-image) retain their separate rules.

**Test.** At preferred base `0x100000`, place an integer at RVA `0x2000` and a pointer at RVA `0x2008`, both with value `0x101010`. An internal call with field RVA `0x1005` and displacement +7 reaches the same routine at RVA `0x1010`. The directory at RVA `0x3000` contains one block.

```text
00 20 00 00  0C 00 00 00  08 A0  00 00
```

Apply the base difference independently at `0x300000` and `0x80000`. Expect the pointer to become `0x301010` and `0x81010` respectively. The integer and call displacement must stay unchanged. Replace the pointer in the source with a second integer of the same value and repeat with an empty directory. Qualify firmware loading separately from these byte checks.

## A4 · Handoff directory

### Bootstrap handoff

The [single linked Q35 image](https://github.com/Mega-DOS/Core/blob/439628222cadf7b34fa2d9222be6575455d88123/boot/docs/README.md#private-boundary-for-the-first-prompt) can use a private `QMD0` record internally. [Core at 4396282](https://github.com/Mega-DOS/Core/blob/439628222cadf7b34fa2d9222be6575455d88123/boot/stage0.h#L15) uses version 3. End that exception when the first startup process is loaded **or** the first independently built kernel is tried, whichever comes first. A later `run` or a built-in driver probe alone does not start the service chain.

**One entry.** The disk loader and [monitor go](07-microkernel-and-hal.md#placing-and-starting-a-replacement) use the same image checks, placement rules, fresh `MDBH` directory, A3 machine state and kernel entry. Identify every loaded module and its live extents. Use the same format even if one EFI file contains the whole set. A raw address experiment can ignore the directory.

**Migration from Stage 0.** [Core #52](https://github.com/Mega-DOS/Core/issues/52) exercised native kernel, driver and command entry with the private boot record. The current [raw address transfer](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/cpu/x86_64/handoff.S) supplies no directory. The [directory checker](https://github.com/Mega-DOS/Core/issues/53) and [frame planner](https://github.com/Mega-DOS/Core/issues/55) precede the independent kernel trials from [disk](https://github.com/Mega-DOS/Core/issues/56) and [monitor](https://github.com/Mega-DOS/Core/issues/58).

**Boot source and transfer origin.** The boot source identifies the device and file that started the machine. If the operator uploads the very same kernel and starts it with `go`, preserve that history. Set the monitor-origin bit for this transfer and identify the kernel actually selected from the buffer in the module inventory. The original path cannot establish that the disk is still present or authorize a write. A monitor transfer cannot select an installed pair, start or confirm a trial, or count as a disk boot.

On a warm transfer build the map from current ownership. Reserve the old execution path until the last instruction that needs it. Carry forward verified boot-source facts and still valid platform data, including the ACPI root and optional display description. Never pass an obsolete free list, a firmware handle or a live grant. Make no firmware calls. Reevaluate device state. Origin reports how control arrived and confers no authority.

**Proposed v1 encodings.** The selection rules apply independently of the final numbers. The [path 6 experiment](#path-6-startup-recipes) defines the first startup recipe layout. Installed and recovery profiles remain separate.

| Selected path | Required modules | Monitor |
| --- | --- | --- |
| Installed or recovery, 1–4 | One kernel and one initial process, plus selected modules | Only an explicitly armed developer boot may enter. Developer status alone is insufficient. Consumer images omit it. |
| Temporary kernel only, 5 | Exactly one kernel with its built-in monitor | Always armed |
| Temporary with startup modules, 6 | One kernel, one initial process and the other required modules | Always armed |

Select the profile before checking inventory. Missing or malformed modules fail that selection. Never infer path 5 from missing data. Paths 5 and 6 have no installation, policy generation, installed image, checkpoint or attempt references. Set those fields and the selection reason to zero. Keep the developer installation flag clear on these temporary paths. Describe the actual loaded modules separately. Every user module needs a valid recipe, even in the temporary package.

### Directory layout

**Common v1 header.** The boot directory, platform description and A5 launch record each begin on an 8-byte boundary. Bytes 0–3 are the four ASCII magic bytes in order. Bytes 4–5 hold version 1, 6–7 the fixed header size, 8–11 the entire record size in bytes and 12–15 zero. All numbers are little-endian. Limit each record to 65,536 bytes. Reject unknown header versions, unknown flags, nonzero reserved fields, truncation, trailing bytes or a mismatch with the supplied record length. Check each count against remaining bytes before multiplication.

**Boot header `MDBH`, 96 bytes.** Installation, image, checkpoint and attempt references are opaque numbers. A reference conveys no authority. Physical addresses use the suffix `_pa`.

| Byte offset | Fields in order | Meaning |
| --- | --- | --- |
| 16, 20 | `u32 region_count, module_count` | Region table follows the header. Module table follows the regions. |
| 24, 26, 28 | `u16 path, flags` and `u32 reason` | Path 1 accepted pair, 2 trial, 3 recovery, 4 local developer image, 5–6 [bootstrap](#bootstrap-handoff). Bits 0–4 report developer installation, reduced protection, armed independent watchdog, armed monitor and monitor origin respectively. Only paths 5–6 may report monitor origin. |
| 32, 40 | `u64 installation, policy_generation` | Current installation and accepted trust policy. |
| 48, 56, 64 | `u64 image, checkpoint, attempt` | Selected image and matching state. In Stage 1 the state identifier names the configuration branch. Bind the exact [takeover evidence](08-disk-and-recovery.md#reading-the-same-generation) separately. Recovery identifies its own image and has checkpoint zero. Only a trial carries a nonzero attempt. |
| 72, 80, 88 | `u64 platform_pa, platform_bytes, watchdog_deadline` | Bounded platform description and absolute timer deadline in platform ticks, zero if unarmed. |

Reason 0 means normal selection, 1 interrupted trial, 2 rejected candidate, 3 unavailable boot record, 4 no permitted pair, 5 failed recovery copy and 6 attempt write failed (including failed firmware consumption). Record the immediate cause in the header. Additional diagnostic history belongs to the boot log. Path 4 requires the developer flag. A developer installation keeps its flag even when running ordinary binaries.

| Table | 32-byte entry in field order | Validation |
| --- | --- | --- |
| Region | `u64 physical, bytes, virtual`, `u32 owner`, `u16 kind, rights` | Nonempty whole pages in physical order, disjoint across all banks. Cover every RAM frame once. Exclude device registers. |
| Module | `u32 id, role`, `u64 entry, recipe_pa, recipe_bytes` | Unique nonzero image-local ID. Role 1 kernel, 2 initial process, 3 driver, 4 service. Check the selected path’s inventory above. |

Region kinds are 1 free, 2 reserved, 3 loader workspace, 4 bootstrap stack, 5 handoff data and 6 module segment. Only segments carry a nonzero owner and a virtual address for that owner. Rights bits 0–2 mean read, write and execute. For other kinds set owner, virtual and rights to zero. Require exactly one bootstrap stack. Check each module’s entry point against its own executable segment. The kernel’s initial virtual address equals its physical address.

Place the directory, platform description and startup recipes wholly inside reserved handoff data, in disjoint ranges. Identify the description format explicitly. Include the copied A3 boot source, the module build identities and any validated [display information](02-reference-machine.md#first-local-display) in the versioned platform description. Associate identities with the image-local module IDs. On the PC capture the [ACPI root](https://uefi.org/specs/UEFI/2.11/04_EFI_System_Table.html) and reserve the external tables still needed. Validate each extent and checksum before use. Copying the root alone does not preserve those tables. A future port may pass a device tree. The [platform records](#platform-records) below bind Q35 path 5. [Path 6](#path-6-startup-recipes) adds user build identities. A recipe records the allowed device bindings, resources and initial connections for a user component selected by the bootstrap inventory or under 05. The kernel entry uses a zero recipe address and length. 07 defines how the initial process redeems these descriptions for restricted grants. Device discovery alone must confer no access.

**Early display.** Before leaving boot services, copy the active [UEFI graphics mode](https://uefi.org/specs/UEFI/2.11/12_Protocols_Console_Support.html#efi-graphics-output-protocol) into the platform description. Record the framebuffer physical base and byte extent, visible width and height, pixels per scan line, pixel format and any required channel masks. Pass values independent of firmware pointers. Represent an absent or unusable linear framebuffer explicitly. This adds no field to the fixed `MDBH` header. The HAL validates the description and establishes a bounded mapping under [02 M2](02-reference-machine.md#first-local-display).

**Encoding example for 04-D.** Eight regions and four modules require `96 + 8 × 32 + 4 × 32 = 480` bytes for the directory alone. Charge backing frames, recipes, platform data and page tables separately where they occupy distinct RAM. Use these synthetic values to compare encoders. They do not describe a bootable release.

- Use 4 KiB frames starting at `0x40000000`. The first seven regions occupy one frame each, in order — reserved, handoff data, stack, kernel, initial process, storage driver and file service. The eighth region contains the remaining 32,761 free frames. This contiguous fixture deliberately omits the real PC memory holes.
- Module IDs and roles are both 1, 2, 3 and 4 respectively. Each module has a single read-execute segment with its entry at the start. Use the physical address for the kernel and `0x10000` in each user address space.
- Put the directory at the start of the handoff frame. A placeholder for platform data occupies 128 bytes at offset `0x200` in that frame. Each user module has a 16-byte recipe at offsets `0x300`, `0x310` and `0x320` respectively.
- Use trial path 2, installation 1, policy 3, image 2, checkpoint 8 and attempt 41. Set flags, reason and deadline to zero.

### Platform records

Use the [common v1 header](#directory-layout) with magic `MDPH` and fixed size 24 at the physical `platform_pa`. Its total must equal `platform_bytes`, including framing and padding. Limit it independently to 65,536 bytes. The A3 register length covers **only** `MDBH`. At offset 16 put `u32 record_count` and at 20 a reserved zero `u32`. Start the first record at 24.

| Offset in record | Field | Rule |
| ---: | --- | --- |
| 0 | Four ASCII bytes | Type in file order. |
| 4, 6 | `u16 version, flags` | Nonzero version. Bit 0 means required. All other bits zero. |
| 8, 12 | `u32 body_bytes, reserved` | Length of body only, then zero. |
| 16 | Body | Follow with the minimum zero padding to an 8-byte boundary. |

Bound the count by the remaining length divided by 16. Check each header, body and padding against what remains before advancing. After the last record require an exact end. Reject duplicate types in v1. Skip an unknown type or unsupported version only when optional. Validate every understood body. Reject a missing, downgraded or unsupported requirement of the selected profile. A skipped record cannot change ownership, authority, required evidence or the interpretation of another record.

**Installed disk selection.** On the Stage 1 native disk paths 1–4 require a bounded selection record in `MDPH` with the [D16 facts](08-disk-and-recovery.md#reading-the-same-generation) for every boot-critical native partition used. Reject missing, duplicate, downgraded or conflicting bindings. Preserve the checked snapshot through the independent comparison. Include the record and all live copies in the handoff limits. The port must version its body before deployment. There is no corresponding requirement or new field on paths 5 and 6.

**Select the port independently.** The chosen [machine port](13-kernel-and-ports.md#what-a-port-owns) and boot path specify which records and versions are mandatory. The common header has no CPU or machine selector. Keep the same type and version when the body means the same thing. A different admissible route can use the same path encoding. A change in field meaning or layout requires a new version or type.

For instance, another Intel UEFI board could reuse the range and display records but admit a different controller topology. An AArch64 port could require device-tree evidence and its own serial and DMA bindings. No port needs dummy PC records. The following requirements apply only to the Q35 path 5 experiment.

#### Q35 path 5

Require one of each record below, version 1, flags 1, in any order. Fixed body lengths are exact. All integer fields are unsigned little-endian, in the order shown, with no implicit padding. General readers check framing. The machine port checks the available hardware and the selected profile's requirements.

| Type | Body in bytes | Fields and interpretation |
| --- | ---: | --- |
| `BLDS` | 8 + both lengths | `u32 module_id`, `u16 producer_bytes, kernel_bytes`, then producer and kernel identity bytes respectively. Each length is 1–256. |
| `EFIS` | 188 + file length | Copied [boot source](#path-5-boot-source) on the reference disk. |
| `EFIM` | 24 × range count | One or more [firmware ranges](#firmware-ranges-and-current-ownership), each `u64 physical`, `u32 pages, type`, `u64 attributes`. Derive the count by exact division. Page units are 4 KiB. |
| `ACPI` | 8 | `u64 rsdp_pa` locating the retained root. |
| `VTDR` | 16 | `u32 state`, `u16 segment, requester`, `u64 old_root_pa`. Disk state 1 with the remaining fields zero. Warm state 2 with segment zero, the observed requester and active empty root. |
| `SERI` | 4 | `u32 available` for the port's designated serial console. 0 absent, 1 candidate. |
| `DISP` | 32 | `u64 framebuffer_pa, bytes`, `u32 width, height, stride, format`. Stride in pixels. Format 0 absent, 1 RGBx, 2 BGRx in byte order. The last byte is unused. |

**Binding the kernel.** Select the path and required inventory before examining the supplied directory. Require path 5, exactly one kernel and no recipe. Accept only flags `0x08` on disk and `0x18` for image `go`. Both arm the monitor. They require full protection and zero watchdog deadline. All selection references and reason are zero. Match `BLDS.module_id` to its nonzero A4 ID. Record the producer of this handoff (loader on disk, outgoing monitor on warm entry) and the selected kernel as separate opaque build identities. Compare both with independent build evidence in qualification. The producer must check the selected identity before transfer. Keep the kernel identity distinct from the installed image field, which is zero here.

Before either jump, hold the complete selected input stable. Compare the kernel bytes with the checked selection, then verify the placed bytes, zero-fill, extents, permissions and entry against it. Keep the result protected through transfer. A matching label cannot excuse a changed byte, incomplete upload or conflicting selection. The [image contract](https://github.com/Mega-DOS/Design/issues/49) supplies the actual identity scheme and placement. These fields alone neither authenticate the producer nor prove the bytes in memory.

#### Last check before the jump

**Disk.** Complete the [final transaction](#preparing-to-leave-firmware). Compare the successful map and retained claims with the actual state before the jump. A late mismatch requires a safe stop.

**Image `go`.** Start with complete, verified input. Reclaim the destination under [K1](07-microkernel-and-hal.md#placing-and-starting-a-replacement), finish teardown, stabilize ownership and generate fresh records. Keep all still-live claims, including the code that executes the jump. Drop unknown optional records. Never replay the old directory or call firmware. Apply the same phase and placement checks to the stabilized inventory. A late conflict stops the transfer. The operator surrendered the machine at submission. Keep raw-address `go` separate.

**Both.** The trusted producer compares the final directory with its independent inventory immediately before transfer and prevents changes through the jump. Check the exact mapped spans, current and incoming translations, exception path and separate stack budgets. Establish one fresh, dedicated stack. Check its aligned exclusive end against the incoming stack pointer and guard the page below it when Mega-DOS controls mappings. Follow [A3](#a3--disk-loader-entry-and-kernel-entry) exactly. Keep live transfer code reachable across mapping changes and prohibit writable executable aliases.

The receiver checks the supplied span before following any physical reference. Validate `MDBH` against independently selected requirements and RAM banks, then bound and validate `MDPH`. Reconcile the entry, current stack, CPU mappings, hardware roots and all observable reservations before publishing the pool or issuing grants. Retire old translations and exception state only after verified replacement. An omitted private pin can look like ordinary free RAM. Test the producer against a separate observation of live ownership. A second copy of its output would miss the same error.

Never reinterpret a failed selection as path 5. Refuse known failures before jumping. After entry, stop or reset on invalid required evidence without issuing grants, releasing suspect frames or opening a prompt.

### Path 5 boot source

The `EFIS` body has a 108-byte prefix, then `device_bytes` and `file_bytes` bytes in order. For Q35 require the route below. Before the last map, resolve the loaded image's device and relative file through the UEFI adapter. Read the **whole disk's** logical block 1 through the parent device. Copy these fields into the platform description. Offsets here are decimal from the start of the boot source.

| Offset | Field | Rule |
| ---: | --- | --- |
| 0, 2 | `u16 have_current, boot_current` | Only 0 and 1 are valid presence values. If absent, set both fields to zero. If present, even option zero is meaningful. Use only for diagnostics. |
| 4, 6 | `u16 device_bytes, file_bytes` | Exactly 80 and at most 256 respectively, including each End Entire node. |
| 8 | `u64 disk_blocks` | Whole-disk capacity in 512-byte logical blocks. |
| 16 | 92 bytes | Primary GPT header, including the disk GUID at header offset 56 and both CRC fields. |
| 108 | 80 bytes | Complete device path to the ESP. |
| 188 | `file_bytes` bytes | Complete relative file path. The source ends here. |

Read unaligned node fields as little-endian bytes. Check each four-byte node header (type, subtype, inclusive `u16` length) against the remaining span before reading the body. Require the following [Q35 route](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/firmware/uefi/route.c), in order. The offsets below start at the **device path**. Preserve GUIDs and EUI bytes in their original order.

| Offset | Type, subtype, length in decimal | Required evidence |
| ---: | --- | --- |
| 0 | 2, 1, 12 | ACPI HID `0x0A0341D0`, UID 0. Segment and bus zero. |
| 12 | 1, 1, 6 | Function 0, slot 1–30. Expected requester is slot × 8. |
| 18 | 3, 23, 16 | `u32` namespace ID in 1…`0xFFFFFFFE`, then eight EUI bytes. All zero means unavailable. |
| 34 | 4, 1, 42 | `u32` one-based partition number, `u64` first LBA and block count, 16-byte unique partition GUID, GPT and GUID selectors both 2. |
| 76 | 127, 255, 4 | End Entire. |

Require one or more File Path nodes (4, 4) containing nonempty, NUL-terminated UTF-16LE strings with no embedded NUL, followed by End Entire. Reject an empty path, extra instances, trailing bytes, truncation or unsupported nodes. Never reconstruct the filename from a boot option. Derive the route and IDs from the copies. A firmware handle, callback, queue address or previous grant has no place in the boot source.

**Before transfer.** Check the primary GPT signature, revision 1.0, size 92, reserved zero, header CRC-32 with its own field zeroed, current LBA 1 and alternate at the final disk block. Require the [bounded table geometry](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/drivers/include/public/md/drivers/gpt.h). A power-of-two entry stride of at least 128 bytes times the count must equal 16 KiB. The primary array starts at LBA 2 or later and fits before the nonempty usable interval. Leave room for the backup array and header after it. Require a partition number within the count, a nonempty extent wholly within that interval and distinct nonzero disk and partition GUIDs. Use checked arithmetic. Repeat the byte checks on the protected copy for warm transfer without firmware I/O.

**Independent read.** The copied header cannot prove what the partition array contains. After fresh containment, compare the confined driver's controller identity with the new HAL probe. Match the namespace, capacity, block size and EUI evidence against the boot source. Have the driver read the primary header and full array independently. Retire device access before consuming its report. Validate both CRCs, the partitions and ESP type. Match the entire header, selected entry number, GUID and bounds before returning a requested block. Refuse a missing or contradictory match and withhold writes. Matching identifiers alone cannot authenticate a clone or authorize writes. [M4](02-reference-machine.md#m4--from-disk-loader-to-independent-operation) still applies.

### Firmware ranges and current ownership

Retain a compact copy of the map used for the **successful** firmware exit. For each descriptor preserve its physical base, page count, UEFI type and attributes. Preserve descriptor boundaries in increasing physical order. Omit the map key, virtual addresses and firmware padding. On `go`, carry this evidence and the boot source forward from a protected copy. Never rebuild either from a recent disk read or a monitor command line.

The firmware ranges describe the starting conditions. On disk validate source descriptor version 1, a stride of at least 40 bytes divisible by eight, and a whole number of descriptors before converting them. Reject zero or unrepresentable page counts, partial coverage, conflicts and wrapping extents. Require the reserved ECAM range and MMIO flash extent to match the board.

Build the A4 region table anew from the current board inventory, live claims and checked placement. On the 128 MiB Q35 reference run charge 32,768 installed frames. Use [M3](02-reference-machine.md#m3--physical-accounting) for other sizes. Describe any excluded RAM in kind 2, retaining the reason in the inventory. Exclude the 96-frame hole [`0xA0000`, `0x100000`) from both the RAM spans supplied to the decoder and the region table. Count it once in the installed total. Neither the PCI configuration window nor flash contributes RAM. Validate coverage, non-overlap, alignment and arithmetic independently for both descriptions.

- Keep low RAM below 1 MiB, runtime memory, ACPI reclaim, NVS and unknown or unsafe reservations in kind 2. On this board, only ordinary loader, boot-services or conventional RAM (types 1–4 or 7 with attributes exactly `0xF`) can supply reclaimable backing. A type alone never proves release.
- A kind 1 frame must be available under **current** ownership. Even a conventional page in the firmware map can now hold an active stack. Withhold the free pool until takeover checks pass.
- On path 5, kind 3 includes the outgoing monitor's temporary workspace as well as the disk loader's. Include live transfer code, old stacks, translation and exception tables, source or scratch still needed, and retiring queues or buffers on reclaimable backing. Release this group exactly once, only after all CPU references and old translations have retired, inherited device access has ended and fresh confinement has been proved. A frame whose release cannot be justified stays in kind 2. A failed containment check stops execution.
- Reserve the new bootstrap stack as kind 4 through the switch off it. Keep kind 5 immutable through the final reader of both records, including any borrowed decoder views. Release each only after its own last use and the CPU and device safety checks. Copy what must survive for later reads and `go` before release. Kind 6 belongs to the identified kernel. Charge actual backing once, including any overlap in time between old and new allocations.

**ACPI lifetime.** Keep the original physical RSDP and the pages backing its XSDT and children in place. Preserve their readable mappings or establish checked temporary mappings before use. The [Q35 walk](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/board/q35/discovery.c) checks the 36-byte revision 2 RSDP and both checksums, then the XSDT and at most 32 children. For each table, first bound its header, then the full table (36 to 65,536 bytes) within one ACPI reclaim or NVS range and kind 2 RAM. Check signature as applicable, length, checksum and disjointness before interpreting the contents.

Require consistent MCFG, MADT, FADT and DMAR evidence for this board and check any SPCR against the designated serial resources. Revalidate the backing and repeat discovery on warm entry. Drop temporary mappings after use. Keep these physical pages reserved until reset so that another warm start can walk the tables. A copied root address cannot preserve a page by itself.

### Monitor console and display

**The Q35 monitor requires COM1.** Record a candidate only when the Q35 port designates the UART and the early presence check succeeds. Check availability again on warm preparation. Refuse the selected monitor path if absent, even with a working screen. The incoming HAL independently verifies the board, ACPI console and interrupt evidence, native UART probe and route before the monitor can accept commands. Neither the HAL nor the microkernel requires COM1 or a framebuffer for its own work. Keep [client requirements](07-microkernel-and-hal.md#machine-monitor) out of common startup, protection and failure handling.

**Display is optional.** On disk capture the active supported linear GOP mode before exit. Translate GOP format 0 to `DISP` 1 and GOP 1 to `DISP` 2. On `go` retain a mode only if it is still known to be active and unchanged. For an absent, blit-only, unsupported or unverified mode emit zero for every display field and continue on serial. Never call firmware to restore it. A malformed present record or contradictory fields fail validation.

For a present mode require positive dimensions and extent, stride at least width and four bytes per pixel. Check `((height − 1) × stride + width) × 4` without wrap against the extent. Rediscover the VGA device, verify the base and size against its BAR and exclude RAM and other windows before mapping even one pixel. Map only the pages needed, with the page-rounded span checked as well. A safe device with no usable surface leaves serial available. An unsafe device fails containment.

### Device takeover on Q35

Check that the origin, `VTDR` state and observed hardware agree. On either entry the incoming HAL must rediscover the board, PCI functions and windows, interrupt routing, remapping unit and requester. Match the sole NVMe endpoint against the copied route. An unknown bus master, conflicting route or missing required device fails this profile. Never import a previous probe result as permission to use hardware.

**Disk.** Inspect the inherited NVMe controller after exit. A programmed queue address alone does not establish that a command is pending. Stop the controller, clear bus mastering, verify retirement and mask interrupt sources. Keep queue and data pages charged until the controller can no longer reach them. Refuse takeover on live evidence of pending transfers to memory or media. Require the [cold VT-d state](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/board/q35/dma/vtd.c) with no inherited root or translation, no active command or fault and delivery masked. Establish native isolation before native DMA or ordinary processes.

**Monitor.** Before the jump, block submissions, withdraw old access, stop and check devices, clear bus mastering and queue registers, quiesce interrupt routes, console and timer, and verify no pending or in-service APIC delivery. Confirm the saved outside-grant and revoked fault requester IDs match this live requester before discarding the old proof. Invalidate contexts and translations and drain reads and writes. Keep translation enabled with the old root empty. Pass the live requester and root address. Reserve the root's entire 4 KiB page in kind 3 and keep old tables charged until hardware can no longer reach them.

On arrival repeat the hardware checks. Match the requester to both the historical route and fresh enumeration. Check the nonzero page-aligned root address against the hardware and workspace before reading it. Verify that every word in the page is zero, translation is enabled, invalidations are idle, fault records are clear and fault delivery is masked. Only here may the [QEMU pending indicator](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/include/private/q35/vtd_root.h) remain latched with no active fault. Drain globally, publish a distinct empty kernel-owned root, switch without disabling translation, verify acknowledgement, invalidate and drain again. Recheck the active root. Never retry as a cold start.

Require a fresh containment proof on the new root before releasing workspace or starting ordinary work. Check permitted, outside-grant and revoked transfers with fresh buffers, fault requester and destination evidence, then retire the test access. On uncertainty quarantine affected backing and stop or reset under [K7](07-microkernel-and-hal.md#k7--recovery-or-system-stop).

### Two path 5 handoffs

Use these **synthetic encoding fixtures** for [Core #56](https://github.com/Mega-DOS/Core/issues/56) and [Core #58](https://github.com/Mega-DOS/Core/issues/58). Give both producers the same checked kernel input. For a byte comparison without an executable, use two pages of `A5` hex followed by two pages of `5A` hex as the expected placed bytes. Mutate one byte in a refusal test. Never execute this pattern. The addresses and 16 KiB stack below are examples. Actual image placement, build identities and stack proof come from the selected build.

**Shared fields.** Use v1, path 5, one module with ID 17, role 1 and entry `0x300060`. Zero all unspecified fields. The two kind 6 segments have owner 17, identity virtual addresses and rights 5 then 3. For the other regions owner, virtual and rights are zero. Each entry below means `first–limit kind`, with **hexadecimal 4 KiB frame numbers**, exclusive limits and decimal kinds. Encode in the given order.

```text
Disk
0000–00A0 2   0100–0300 3   0300–0302 6   0302–0304 6   0304–0305 5
0305–0306 3   0306–030A 4   030A–0400 3   0400–7E00 1   7E00–8000 2

Monitor
0000–00A0 2   0100–0200 1   0200–0280 3   0280–0300 1   0300–0302 6
0302–0304 6   0304–0480 1   0480–0481 2   0481–0530 1   0530–0531 5
0531–0532 1   0532–0536 4   0536–7E00 1   7E00–8000 2
```

**Disk.** The loader and potentially reachable boot pages remain charged. Of 32,672 RAM frames, 31,232 are free candidates and 759 belong to temporary workspace. Here frame `0305` is spare workspace. Leave the virtual page below the stack unmapped when installing the guard. The guard itself consumes no frame.

**Monitor.** After cold takeover, the old kernel has moved clear of the incoming segments. The monitor now holds frames `0200–0280` for transfer, including its stack, tables and empty VT-d root. It has also reserved frame `0480` (`0x480000`), previously free, beyond the lifetime of the workspace. The old handoff and stack have retired. There are 31,862 free candidates and 128 workspace frames. Neither count includes the hole. In both cases charge the hole separately to reach 32,768 installed frames.

| At the kernel stub unless indicated | Disk | Monitor |
| --- | ---: | ---: |
| Flags | `0x08` | `0x18` |
| Regions | 10 | 14 |
| Physical `MDBH` in RDI | `0x304000` | `0x530000` |
| RSI, `96 + 32 × (regions + 1)` | 448 | 576 |
| `platform_pa` | `0x304400` | `0x530400` |
| `platform_bytes` | 680 | 680 |
| RSP at jump | `0x30A000` | `0x536000` |
| RSP at first C instruction | `0x309FF8` | `0x535FF8` |

Each pair of records fits in one handoff frame. Charge the stack's four frames separately. Check CPL 0, IF and DF clear, all other general registers zero, no return address at the jump and the kernel's return address after the call. A returning body traps. No guard substitutes for the [C6 budget](06-base-languages.md#c6--recursion-and-assembly).

**Platform bytes.** At `platform_pa` encode `MDPH`, version 1, header 24, total 680, count 7. Record offsets and body sizes below are decimal. Use version 1 and flags `0x0001` (bit 0 set) throughout. Only `SERI` needs padding (four zeros). Build names are eight ASCII bytes apiece with no terminator.

| Offset | Type | Body bytes | Disk | Monitor |
| ---: | --- | ---: | --- | --- |
| 24 | `BLDS` | 24 | 17, 8, 8, `LDR00001`, `KRN00001` | 17, 8, 8, `MON00001`, `KRN00001` |
| 64 | `EFIS` | 240 | Source below | Same verified bytes |
| 320 | `EFIM` | 216 | Nine ranges below | Same historical ranges |
| 552 | `ACPI` | 8 | `0x7E00000` | Same retained root, checked again |
| 576 | `VTDR` | 16 | 1, 0, 0, 0 | 2, 0, 8, `0x250000` |
| 608 | `SERI` | 4 | 1 | 1 after recheck |
| 632 | `DISP` | 32 | `0x80000000`, 4096000, 1280, 800, 1280, 2 | All zero after loss of mode evidence |

For `EFIM` use the following tuples in hexadecimal. Multiply only the first column by 4096 for the physical address. The final two windows are external. Supply valid ACPI tables within the retained type 9 range for a discovery test.

```text
frame   pages  type  attributes
00000   00A0   7     F
00100   0100   1     F
00200   0100   4     F
00300   0100   2     F
00400   7A00   7     F
07E00   0100   9     F
07F00   0100   6     800000000000000F
E0000   10000  0     1
FFC00   0400   B     8000000000000001
```

For `EFIS` use 0, 0, 80, 52 and 135168 for the first five fields. Append the following bytes in order, ignoring whitespace. The first group is the [default disk's](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/tools/build/disk.py) header. The [device path](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/hal/test/firmware/uefi/test_route.c) selects slot 1, namespace 1, no EUI and partition 1 at LBA 2048 for 131072 blocks. The file is `\EFI\BOOT\BOOTX64.EFI`.

```text
4546492050415254000001005c000000dfcd1583000000000100000000000000
ff0f0200000000002200000000000000de0f0200000000003ba00c2251e1ab46
9a6b9a2f752d2d9902000000000000008000000080000000bbe52651

02010c00d041030a000000000101060000010317100001000000000000000000
000004012a000100000000080000000000000000020000000000e0ac1f6282e9
fa46869506b32c278c5d02027fff0400

040430005c004500460049005c0042004f004f0054005c0042004f004f005400
5800360034002e0045004600490000007fff0400
```

### Path 6 startup recipes

[Design #13](https://github.com/Mega-DOS/Design/issues/13) extends the temporary Q35 experiment to the [first service read](07-microkernel-and-hal.md#redeeming-a-startup-recipe). The checked kernel build pins a startup plan for the following **exact** set. Require IDs as given for this profile. Module table order is immaterial. An independent selection must authorize path 6, the producer and this kernel build before consulting the directory.

| ID | Component | A4 role | A2 binary role | Startup responsibility |
| ---: | --- | ---: | --- | --- |
| 1 | Kernel with armed monitor | 1 | `0x08` | A3 entry, no recipe. Keep the embedded path 5 probe out of the service chain. |
| 2 | Executive supervisor | 2 | `0x02` | Initial process and first client |
| 3 | Console driver | 3 | `0x04` | HAL byte stream only |
| 4 | Console service | 4 | `0x02` | Console calls through 3 |
| 5 | NVMe driver | 3 | `0x04` | Isolated controller access |
| 6 | File service | 4 | `0x02` | Verify the disk and release a checked sector |

Use A3, `MDBH` v1 and `MDPH` v1 unchanged. Require path **6**, flags `0x08` on disk or `0x18` on image `go`, reason, selection references and deadline zero. Apply the [Q35 path 5](#q35-path-5) rules for the kernel file, the seven mandatory record bodies, origin, final checks, retirement, containment and console. Replace only the path and inventory requirements and add the following eighth required report. Keep path 5 limited to its one kernel. Never infer either profile or downgrade after a failed check.

**User identities.** Add `USER` v1, flags `0x0001`, body 240 bytes. In ID order 2–6 put five 48-byte rows. At offsets 0 and 4 put `u32 id, binary_role`, at 8 `u64 file_bytes`, then at 16 the 32 raw SHA-256 bytes of the complete final user file. Use A2's role meanings even for the initial process. Keep `BLDS` for the producer and kernel. Do not include the kernel’s own digest in its build inputs.

For each user image the kernel’s plan commits to the file length and digest, ABI, both roles, entry, stack, ordered virtual page spans, final rights, digest of each full loaded span including zero-fill, and exact recipe bytes. Derive these independently at build time. Enforce the [critical build rules](06-base-languages.md#stage-0-critical-components). The producer checks each complete file, prepares disjoint kind 6 templates and rechecks placement. The kernel verifies the pinned plan against the directory, reports, actual page contents and machine before launching anyone. A substituted module plus matching altered recipe still fails.

For user templates the A4 segment virtual address and rights describe the **future process copy**. Keep the source pages immutable, supervisor-only and non-executable after preparation. Retain the five clean templates outside the kernel load window for this boot. Copy every selected page, including initial mutable state, into private backing on each launch or restart. Never borrow a prior instance’s pages. Copy all needed recipe, identity and platform evidence into protected storage before releasing handoff pages. Never pass firmware or directory pointers to a process.

#### Recipe bytes

Each user module points to one separate `MDSR` record in kind 5 memory. Apply the [common v1 header and extent rules](#directory-layout), including 8-byte alignment, checked arithmetic, little-endian fields and zero reserved bytes. The total must equal both `recipe_bytes` and `64 + 32 × row_count`. Check the count against remaining bytes before multiplication. Accept only this version and the exact rows below.

| Offset | Fields | Check |
| --- | --- | --- |
| 0–15 | Common header | Magic `MDSR`, version 1, header size 64 |
| 16, 20 | `u32 id, binary_role` | Match module, plan and `USER` |
| 24, 32 | `u64 entry, stack_bytes` | Exact user stub address in initialized executable code and checked A2 allocation excluding guard |
| 40, 44 | `u32 ordinary_pages, system_pages` | Separate per-instance limits, counting all backing in the [worked budget](07-microkernel-and-hal.md#path-6-balances) |
| 48 | `u64 job_bytes` | Same positive whole-page resident minimum and committed maximum for all five, admitted once |
| 56, 58, 60 | `u16 row_count, handle_limit`, `u32 zero` | Count includes mapping rows. Limit covers live and staged handles per process. |

Each row has `u32 role, peer, rights, flags` at 0, 4, 8 and 12, `u64 address` at 16 and `u32 pages, slot` at 24 and 28. Order by increasing role then peer. Parentheses below give peer IDs. Expand a list into separate rows. Other peers are zero. All flags and unspecified fields are zero. Use only the combinations shown. Reject missing, duplicate, reordered, widened, unknown or trailing entries.

| Recipient | Rows in order | Recipe bytes | Initial A5 grants and bytes |
| --- | --- | ---: | ---: |
| 2 | 16(3,4,5,6), 17, 18(5), 19, 21(4,6) | 352 | 9 grants, 192 bytes |
| 3 | 20, 22 | 128 | 2 grants, 80 bytes |
| 4 | 20, 21(3) | 128 | 2 grants, 80 bytes |
| 5 | 20, 23, 24, 25(6), 32, 33 | 256 | 4 grants, 112 bytes |
| 6 | 20, 21(5), 26(2), 27 | 192 | 4 grants, 112 bytes |

**Experimental grant roles.** Roles 16–27 each install one nondelegable kernel grant in [A5](#launch-record), in row order, with no arguments. Use the role, rights and flags and a newly allocated local handle. Repeated launch and connection roles are identified by their ordinal in this fixed list. Never interpret a peer ID as a handle. Roles 32–33 describe mappings under 23 and install no handle. Rights are 1 for the named operation set unless explicitly given below. All user data and device mappings are non-executable.

| Role | Allowed use and fixed row parameters |
| ---: | --- |
| 16 | Redeem one selected child recipe |
| 17 | Query the status of the four selected children |
| 18 | Request one NVMe replacement |
| 19 | Stop and revoke one of those four live child instances |
| 20 | Receive, publish one target and reply on this process’s own endpoint |
| 21 | Connect to the designated provider’s current published target |
| 22 | Read and write ordinary console bytes through the HAL, rights 3, slot 1. No UART, BREAK or monitor access. |
| 23 | Use, fence and rebind the selected NVMe resources, slot 2 |
| 24 | Wait and acknowledge for the bound completion source, slot 3 |
| 25 | Fill and issue the five-page CPU-only report to 6, rights 3, address `0x40207000`, pages 5 |
| 26 | Fill and issue one checked result page to 2, rights 3, address `0x40211000`, pages 1 |
| 27 | Read a private page of checked disk facts at `0x40210000`, pages 1 |
| 32 | Map the first two BAR0 pages read/write, rights 3, address `0x40200000`, pages 2, slot 2 |
| 33 | Pin the five [DMA slots](07-microkernel-and-hal.md#binding-the-q35-driver), address `0x40202000`, pages 5, slot 2. Rights 1 selects the exact CPU and device permission table. |

Roles returned later use rights 1. Role 28 calls a specific target, with A5 flags `provider_id << 8` for these four experimental v1 service descriptors (3–6, no optional bits). Roles 29 and 30 read a sealed report and sector respectively with flags zero. Neither can be delegated. Returned grants have fresh local handles. Stale numbers and edits to local records cannot change protected state.

For role 27 copy the checked `EFIS` body into the page at 0 and the 72-byte controller identity from the independent HAL probe at 512. Zero the rest. Read the variable file length from `EFIS`. For the [driver report](https://github.com/Mega-DOS/Core/blob/c7e43a5206a922698071ecff780c6c895339b617/drivers/include/public/md/drivers/nvme.h), use little-endian `u64 lba, blocks` at 0 and 8, `u32 mode, block_bytes, nsid, entries_bytes` at 16, 20, 24 and 28, controller identity at 32, eight EUI bytes at 104, primary sector at 112, requested sector at 624 and the 16 KiB entry array at 1,136. Mode 2 means read. The identity is the first 72 bytes of Identify Controller, including padding. Zero all unused bytes, including the result page after its first 512 bytes.

#### Path 6 encoding example

For a synthetic layout check use the [90-descriptor Q35 map](https://github.com/Mega-DOS/Core/blob/c7e43a5206a922698071ecff780c6c895339b617/microkernel/test/fixtures/q35.map), the [path 5 sample boot source](#two-path-5-handoffs), a 72-byte `BLDS` and the eight reports in table order with `USER` last. With 24 header bytes, eight 16-byte record headers and padded bodies of 72, 240, 2,160, 8, 16, 8, 32 and 240 bytes, `MDPH` occupies 2,928 bytes. Give the directory, platform description and packed recipes one frame each. The five recipes occupy 1,056 bytes at relative offsets 0, 352, 480, 608 and 864 in their frame.

For each user give the stub address `0x40001000`, one RX and one RW page there and immediately above, stack 4,096 bytes, handle limit 16 and job bytes 131,072. Use ordinary/system page pairs (4,10), (4,10), (4,10), (14,13), (6,10) in ID order. Place `MDLP` at `0x40003000`, leave the next page unmapped and start the stack at `0x40005000`. Validate the real build’s complete layout, limits, guards and proofs independently. These numbers only exercise encoding and accounting.

**Physical walkthrough.** Use [Core’s captured map](https://github.com/Mega-DOS/Core/blob/c7e43a5206a922698071ecff780c6c895339b617/microkernel/docs/placement.md#repeat-the-two-q35-cases) and hexadecimal frame indices. Exclude device windows and the 96-frame hole. Mark conventional RAM above the 1 MiB floor with attributes `0xF` free and conservatively reserve other RAM. Override the following free ranges, with exclusive upper limits. Coalesce adjacent identical descriptions within each bank, preserving linear virtual spans.

| Frames | Assignment |
| --- | --- |
| `383–387`, `387–393`, `393–396` | Bootstrap stack, workspace and handoff respectively. Put the three handoff records at frame starts in the order above. On warm entry reserve the old empty root at frame `387`. |
| `401–402`, `402–403`, `403–604` | Kernel identity segments RX, R, RW as in the [size example](#kernel-byte-example), entry `0x401000` |
| `1800–180A` | Five consecutive pairs of user template pages in ID order |

This gives 35 regions and six modules. `MDBH` occupies `96 + (35 + 6) × 32 = 1,408` bytes. For the structure test alone represent user file N by 1,024 repetitions of byte N, zero-extend to two pages and hash the file and both pages separately. Use the sample `EFIS`, RSDP address `0x7E54000`, serial candidate present, no display, and the cold or warm `VTDR` values for requester 8 (cold requester field zero). The two `BLDS` digests can use ASCII `adapter` or `old-monitor` and `selected-kernel`, without terminators. These placeholders test layout and substitution only. Never execute them or substitute them for A2 files or live hardware evidence.

## A5 · Program launch

After admission, create a private address space and install only the explicitly granted handles. Validate the complete record before making the process runnable. On failure unwind the partial launch and its new charges. Enter unprivileged code with a private aligned stack, a pointer to the read-only launch record in that process and its length. Clear unused general registers. Initialize or disable all other user-visible state. No loader addresses, parent handles or stale stack contents may leak. The startup stub calls C and exits through A6. The record remains valid until process exit.

**x86-64 process entry.** Start commands, drivers and services alike at their own startup stub. Set `RDI` to the process-local address of `MDLP`, `RSI` to its exact byte length and `RSP` to the 16-byte-aligned top of the stack. Zero every other general-purpose register and clear the direction flag. Supply no synthetic return address or home area. The stub makes the first ordinary System V call. The kernel never adjusts the stack specially for a driver. A3 uses a physical boot directory at ring 0. A user process receives only its own launch record at ring 3.

### Stack allocation and guard pages

The Executive takes the initial stack size from A2. For an additional thread, the creation request supplies an entry point and an explicit page-rounded size. Restricted builds use the linker-generated constant for that entry. Other programs can choose their worker stack sizes. No per-thread table or stack analysis is required at launch. The job guarantee in `MDLP` is unchanged.

Before the thread runs, validate its entry point, positive whole-page size and address range, including room for the guard. Allocate the entire usable stack and charge it once against the job’s available guarantee under [01 J5](01-jobs-and-memory.md#j5--admission-and-ordinary-allocation). If the allocation or guard cannot be provided, fail creation and unwind the new charges. Never shrink the allocation to make a thread fit. Keep the stack until the thread has stopped.

Where Mega-DOS controls the active page tables, each downward-growing stack must have one unmapped virtual page immediately below its usable range. Keep that page unavailable for other mappings for the lifetime of the stack. It consumes no backing frame. Account for any page-table storage separately. A guard access takes the [07 K4 fault path](07-microkernel-and-hal.md#waits-and-faults) without growing the stack. A large adjustment can skip the guard entirely, so restricted builds still require the link check.

### Launch record

**Launch header `MDLP`, 48 bytes.** Offsets 16 and 24 hold the [resident minimum and approved committed maximum](01-jobs-and-memory.md#j5--admission-and-ordinary-allocation) as two `u64` values in bytes for the entire job at launch. Check both against the admitted job. Offsets 32 and 36 hold `u32` grant and argument counts. Offset 40 holds a reserved zero `u64`. A later increase changes the live job guarantee. A launch record is a snapshot.

1. Each 16-byte grant entry contains four `u32` fields in order — role, local handle, rights and flags. Initial stream roles are 1 input, 2 output and 3 diagnostics. Rights bits 0 and 1 allow read and write. The flags encode delegation and the interface view below. 10 assigns additional roles and type-specific rights. Reject unrecognized combinations.
2. Each argument follows as a `u32` byte length and that many UTF-8 bytes, without embedded NUL or a terminator. Pad each argument with zeros to a multiple of four bytes. Supply no implicit arguments or environment.
3. A handle is a nonzero 32-bit identifier resolved against the recipient’s live grants. Never reuse a retired value in the same process. Exhaustion must fail cleanly. Bound handle table storage by live grants and reservations. Account separately for [revocation ancestry](01-jobs-and-memory.md#revocation-ancestry). Treat the delivered rights and view as a local description. Editing that copy cannot change the grant. Recheck the live grant, scope and lifetime on every operation.

**Stage 0.** The [machine monitor’s `run` operation](07-microkernel-and-hal.md#running-tools-from-memory) uses this same `MDLP` record. A role can refer to a stream backed by a monitor buffer before any file service exists. The monitor resolves the name and installs a grant for that stream. The program receives a process-local handle.

**Private object kinds.** Assign explicit numbers as the microkernel adds kinds. Zero is invalid and one identifies a monitor buffer internally. Keep these numbers out of launch records, persistent data and the Executive type registry. A kind confers no authority.

**Standard streams.** Accept each [standard role](12-streams-and-pipes.md#standard-roles) at most once. All three are optional. Use an opaque reference to the granted stream. The role selects its purpose independently of the local handle, any library descriptor and the IDL view. Apply [per-destination results](12-streams-and-pipes.md#independent-results) before handing a result to another tool. See [live pipes](12-streams-and-pipes.md#live-pipes) for concurrent producers and consumers.

**Proposed flags layout.** Bit 0 permits delegation. Bits 1–7 must be zero. Bits 8–15 identify an agreed, versioned [IDL descriptor](10-executive-and-dos.md#local-interface-discovery) and bits 16–31 select optional interface versions in it. Reserve descriptor zero and an empty mask for grants without service interfaces. Reject unknown encodings and unrepresentable views. Never truncate a view or reinterpret it by changing the role.

For the examples, descriptor 1 requires Inspectable v1. Its first four optional bits designate Readable v1, Readable v2, Seekable v1 and Writable v1 in that order. This allocation tests whether the existing word suffices. Measure the real contracts before fixing its widths.

**Assembler example.** A build requests 4–10 MiB and receives 7 MiB. Give the compiler a separate handle for launching the assembler in the same job. The compiler submits two grants with the launch request, one input and one output without onward delegation. The [launch worker](07-microkernel-and-hal.md#receiving-a-program-launch) checks the proposed roles. The kernel installs both grants directly in the child at commit. With no text arguments the assembler receives 80 bytes. Example grant entries are `(1, 11, 1, 0x00010100)` and `(2, 12, 2, 0x00080100)`. The assembler shares the same 7 MiB commitment. It can still use 11 after compiler exit. Cancelling the job expires both grants, including any derived mappings in surviving services. The output grant in this example permits writes alone. It cannot publish an atomic draft.

## A6 · Service calls and buffer lifetime

A service may implement operations in C23 or Objective-C23. The [interface contract](10-executive-and-dos.md#proposed-interface-contracts) uses the same handles, operations and bounded data in either case. Keep object pointers, selectors, class layouts, ownership conventions and exceptions within the process.

**A call must support up to four grants in the request and up to four in the reply, independently.** The caller chooses how many reply grants it will accept, including zero. A successful exchange delivers the reply bytes and all returned grants together. A transport failure delivers neither. A handle number in message bytes carries no authority. Request delivery and reply publication are separate atomic events. Losing a reply cannot undo work already performed by the service.

### Numbering grants and replies

[Design #14](https://github.com/Mega-DOS/Design/issues/14) separates two kinds of authority. Each process instance has two increasing sequences shared by all its threads. Check the full input width before lookup. Never truncate a token to a handle or accept a handle for a reply.

| Value | Range, inclusive | When a number is spent |
| --- | --- | --- |
| A5 grant handle | `1` through `0xFFFFFFFF` (unsigned 32-bit) | When made visible in the holder, including a provisional issuer handle |
| A6 reply token | `0x100000000` through `0xFFFFFFFFFFFFFFFF` (unsigned 64-bit) | On delivery to the receiving worker |

Start at the low end. A launch may install distinct sparse handles together. After installing 11 and 12, for example, issue 13 next and leave the lower gaps unavailable. Subsequent batches take consecutive values in publication order. Publish a whole batch or none. Closing, revoking or abandoning an exposed value frees no number. Free storage when its last use ends. Never wrap, reset a live sequence or keep a list of past numbers.

[Reserve capacity](07-microkernel-and-hal.md#reserving-numbers) before queueing. Reservations promise counts, without assigning values. Release unused promises. A cancelled queue entry spends no token. A call delivered without attachments consumes a token and no handle. A retirement notice consumes neither. A call that returns no grants spends none of its caller’s reserved numbers.

The receive result and the reply operation carry the **full token** outside the 336-byte record and the 16-byte A5 entries. Check the running process, receiving worker and exact delivery. Tokens cannot be delegated, attached, closed as grants or used to answer a different call. Zero cannot answer any call. Keep target ID, grant identity and token distinct even if their bits coincide. A fresh process may repeat numeric values. Never import a predecessor’s table, worker state or queued work, or interpret a saved number as inherited authority. See [ADR 0017](../adr/0017-reply-tokens.md).

### Shared targets

**A service grant must name a shared target.** A target binds one service endpoint instance to an opaque ID for one live object. The kernel obtains the target, effective rights and immutable interface view from the invoked grant. The caller supplies its handle and operation as before. It cannot select another target by copying an ID into the request. Keep the ID out of the A5 transfer record. Two grants to the same target can have different views, rights, lifetimes and delegation rules.

The service assigns an ID when issuing the first grant. In the proposed v1 layout use increasing nonzero 64-bit IDs per endpoint instance. Reject reuse and exhaustion. Delegation refers to the same target. Two independent opens of one file have different targets. A persistent file ID cannot identify an open.

For an [atomic writable open](08-disk-and-recovery.md#d12--atomic-saves-by-default), return the open and its transaction as two grants to distinct targets in the same reply. Only the open can be delegable. Budget two of the four reply slots. A read-only open still needs one. No partial pair may escape on failure.

**Proposed receive results.** Extend [07 K5](07-microkernel-and-hal.md#shared-target-lifetime) with kernel-supplied results outside the caller-controlled bytes. The receiving service knows the endpoint from its receive handle. The named results below specify order and meaning. Their x86-64 register or memory placement is open. Zero-extend 32-bit results. Preserve the user stack pointer and all registers designated as preserved by the trap ABI.

| Receive outcome | Status | Reply token | Capacity | Target | Rights | View | Grant identity | 336-byte record |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Call | 0 | Nonzero reply token | Reply grant capacity | Target ID | Effective rights | View | Grant identity | Request and attachments or [launch descriptions](#program-launch-requests) |
| Last reference | 0 | 0 | 0 | Retiring target ID | 0 | 0 | 0 | All zero |
| Failure | Status | 0 | 0 | 0 | 0 | 0 | 0 | Unchanged |

In this proposal the view carries `flags & 0xffffff00` from the invoked grant. Two grants can have identical views. To bind [inspection pages](10-executive-and-dos.md#inspection-and-info) to the original grant, try a server-only opaque 64-bit identity in the last result. Keep it stable for that grant and distinct within the endpoint instance while a stale continuation could refer to it. It confers no authority. Measure its storage separately before fixing the representation.

A successful receive with no reply token is a kernel retirement notice. It grants no authority, consumes no grant slot and takes no reply. Only the kernel can produce that result. An ordinary message containing the same bytes still arrives with a reply token. Receipt transfers cleanup to the service instance under [07 K5](07-microkernel-and-hal.md#worker-loss-and-service-teardown).

### Calling a service

**Exit.** Preserve an unsigned 64-bit exit status through process termination, supervision, scripts and diagnostics. Only zero indicates successful process completion. A language runtime converts its own result at the exit boundary. Keep [artifact and log completion](12-streams-and-pipes.md#independent-results) separate.

**Proposed synchronous trap.** Selector 0 exits with that full status and never returns. Selector 1 makes a call. A6 specifies ten ordered input values in addition to the selector. Zero-extend all 32-bit inputs. The [x86 entry study](../../research/x86-protection.md) compares entry instructions. Specify the binding, clobbers and return checks together. If a binding uses a memory descriptor, snapshot and validate it before using any address from it.

| Input positions | Call input |
| --- | --- |
| 0, 1 | Local handle and service operation, both 32-bit |
| 2, 3 | Request address in the caller and byte length |
| 4, 5 | Reply address in the caller and byte capacity |
| 6, 7 | Address of outgoing request grants in A5 format and entry count |
| 8, 9 | Address of writable reply grant entries in A5 format and capacity in entries |

Limit request and reply to 256 bytes each, excluding attachments. Each grant vector occupies 16 bytes per entry, at most 64 bytes in each direction. A zero length, count or capacity uses address zero.

**One reply page per call.** All nonempty inline outputs, including the full capacity for incoming grants, must fit in one private writable page of the caller. Either range may be empty. If both are empty, the call needs no reply page. Supply the two addresses separately. They need not be adjacent. The caller keeps these bytes private to the waiting call until return, including against access by sibling threads. Bulk data still uses explicit shared regions.

Check address arithmetic and the entire requested capacities before delivery. Reject any byte shared by the two outputs or by an input and an output, including through distinct virtual addresses that name the same backing bytes. Adjacent ranges are valid. A second user mapping of the output page, shared backing or device access would defeat its privacy. Resolve a private copy-on-write mapping before use and preserve that privacy for the call. Disjoint ranges in the same private mapping may coexist.

**Proposed library layout.** On the 4 KiB reference machine, aligning the start to 512 bytes leaves room for 256 reply bytes followed by four 16-byte grant entries even at the last such offset in a page. The [layout and cancellation probe](../../scripts/probe-reply-mapping.c) checks the 320-byte example. No dedicated page, fixed offset or 512-byte alignment is required by the ABI.

Return 6 for invalid ranges and 5 for insufficient reservation capacity before dispatch. Snapshot inputs and protect the output mapping under [07 K5](07-microkernel-and-hal.md#keeping-the-reply-page-stable). Removal of an admitted mapping cancels the affected call with 7 before delivery or 8 after delivery unless publication has already won.

**For ordinary attachments in either direction**, the kernel resolves each source handle in the sender, validates authority and publishes all attachments together with fresh recipient-local handles. Populate every live A5 entry, including a child’s, from the protected grant. Delegation keeps its descriptor and may clear optional bits. Reject the whole transfer if any entry widens the view or changes the descriptor. Preserve or narrow rights, scope, delegation and lifetime under [01 J2](01-jobs-and-memory.md#j2--delegation). The [program launch operation](#program-launch-requests) reserves its outgoing vector for the child. The launch worker sees descriptions only. The original caller receives any reply grants. [07 K5](07-microkernel-and-hal.md#k5--calls-delivery-and-replies) defines how a service returns a new grant and how cancellation competes with publication.

**Call result.** Return status, reply byte count and returned grant count in that order. Both counts are zero on transport failure. Write only the returned entries in sender order. Apply the same stack and register preservation rules as on receive. The caller treats condition flags as unspecified. A service refusal can be a successful exchange with an error in the payload and no grants. On a valid exchange, hidden and unknown service operations give the same [service result](10-executive-and-dos.md#local-interface-discovery). Codes 2 and 4 below concern the transport operation and authority to perform it.

The kernel must finish or abandon access to all caller buffers before returning. On failure after delivery, report that the operation may have taken effect. Never retry a write automatically. A queued operation needs its own copy or grant. For bulk data use a bounded shared region and check `offset ≤ size` and `length ≤ size − offset` before access. J4 in 01 governs revocation and outstanding DMA.

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1, 2 | Malformed input or unsupported version/operation, respectively |
| 3, 4 | Absent or expired handle, or insufficient rights, respectively |
| 5, 6 | Capacity unavailable, or invalid memory range, respectively |
| 7, 8 | Cancelled before delivery, or outcome uncertain after delivery, respectively |

### Program launch requests

A **program launch grant** selects a particular launcher, permitted program revision and destination job. Bind the launch operation to this grant in the kernel. Check the combination before handling any source vector. A caller cannot opt an ordinary endpoint into launch processing by changing an operation number or copying a header. Reject ordinary attachment delivery to the launch operation. The [startup recipe](07-microkernel-and-hal.md#redeeming-a-startup-recipe) and the monitor's direct `run` use A5 without this service call.

**Experimental version 1.** Keep A6 lengths, reply mapping and receive results. Reserve the launch operation for the checked grant on a launcher endpoint that refuses ordinary incoming grant vectors. This check precedes delivery. Use this 24-byte little-endian header inside the 256 request bytes. It describes one [numbered attempt](10-executive-and-dos.md#launching-a-tool).

| Offset | Field | Meaning |
| ---: | --- | --- |
| 0 | `u64` | Caller’s nonzero attempt number under this grant |
| 8, 10 | `u16` each | Version 1 and form (1 inline, 2 staged) |
| 12, 16, 20 | `u32` each | Total grants, argument count and total encoded A5 argument bytes including lengths and padding |

- **Inline.** Append exactly the declared argument bytes, at most 232. Supply the declared grants separately in the A6 source vector, zero to four. An assembler with two grants and no arguments takes 24 request bytes plus 32 vector bytes. The worker gets two descriptions. Only the assembler receives the 80-byte `MDLP`.
- **Staged.** The final A6 call carries only the matching header and an empty vector. The receive attachment count is zero. The worker reads the frozen arguments and descriptions in [bounded pieces](07-microkernel-and-hal.md#receiving-a-program-launch). A fifth inline entry is malformed even if the caller has spare bytes.
- **Both.** Check counts, offsets and `48 + 16 × grants + encoded argument bytes` without overflow against the record length field and admitted capacity. Validate the entire A5 argument encoding, including zero padding, before delivery. Reject unknown versions, forms, roles and rights, duplicate standard roles, trailing bytes and count disagreements. The header never enters `MDLP`. In this experiment reserve a four-byte reply with zero grant capacity. Return one little-endian `u32` service result, zero for committed and nonzero for refused. K5 transport errors leave that field untouched. Obtain identity and later results through status.

A launch description occupies the same 16 bytes as a grant entry. The kernel writes the checked role, **zero** in place of the handle, and the effective rights and flags. This is metadata only. Never accept zero as a source or child handle. A copied description or argument cannot select the destination, identify a source grant or authorize access. Use the [Executive bindings](10-executive-and-dos.md#launching-a-tool) and [K5 delivery rules](07-microkernel-and-hal.md#receiving-a-program-launch).

## Earlier AArch64 proposal

Retain the [original Arm binding](https://github.com/Mega-DOS/Design/blob/fa7ffe482e4b0db1eb65d33e9dbf15e9b6c21323/docs/specs/04-execution-abi.md) for a future port. It used AAPCS64 for C, a privileged EL1 kernel and EL0 processes. The loader and user entry stubs passed their respective record address and length in `x0` and `x1`.

The proposed `svc #0` used `x8` for the selector, `x0–x7` and `x9–x10` for the ten call inputs, and `x0–x2` for the results. Receive returned all seven values in `x0–x6`. The stack pointer and the registers above the last result were preserved. This illustrates one binding of A6 and places no register requirement on x86-64.

## Acceptance cases

| Case | Exercise | Required observation |
| --- | --- | --- |
| 04-A · A1–A2 | Check the x86-64 data model, including `static_assert(sizeof(size_t) == 8);`. Call assembly from C with nine integer arguments and call back into a distinct C helper. Check preserved registers, stack alignment and object relocations. | Both directions agree. An unsupported relocation names its input and fails the link. |
| 04-B · A2 | Load two drivers at the same virtual address. Test a valid padded PE section, then a truncated section, an executable alias of writable data and an entry in zero-fill. | Private backing differs. File padding stays outside the logical section. Each malformed image fails before execution. |
| 04-C · A3–A4 | Retire boot services and start the storage driver. Try a stale map key, overlapping frames, invalid counts and an unsupported header version separately. | Refresh a stale map within bounds. Reject unsafe handoffs. A valid boot reads a known block without loader I/O. |
| 04-D · A4–A5 | Encode the two examples independently in C and assembly. Truncate a record, set a role to an unknown value and set a reserved byte on separate runs. | Sizes are 480 and 80 bytes. Producers agree byte for byte. Invalid variants grant no access. |
| 04-E · A5–A6 | Run the assembler example. In a second run supply a test channel to a separate process. Send 11 as plain data, try onward delegation, then cancel during a call. | No new authority by copying. Delegation fails. Cancellation distinguishes undelivered work from uncertain completion. |
| 04-F · A1, A6 | Queue a borrowed buffer, return, overwrite the source and expire a separate shared grant during I/O. | Queued work uses a copy or a live grant. Expired access stops. Physical pages stay charged until device access ends. |
| 04-G · A2–A3 | Repeat both offline builds from 02 using only single-stream executable and text support. Omit optional properties and all package services. | A command copied as bytes still runs with explicit grants. The rebuilt disk loader starts the replacement system. |
| 04-H · A1–A2 | Link `COPY.OBJ` against `IO.LIB` containing one required member and one unrelated member. Run `COPY.EXE` with neither input present. Repeat the link with an unsupported relocation in the required member. | The link map includes only the required archive member. The command runs independently. The failed link identifies the member and fix-up without replacing the working executable. |
| 04-I · A2, A4–A5 | On the reference machine with 4 KiB pages, launch a user module with both stack fields set to 4,096. Repeat via a startup recipe. Try zero, unequal, unaligned and truncated fields separately. | Both valid launches give the initial thread one usable page. Malformed sizes fail before execution. |
| 04-J · A2, A5 | Start two workers requesting 8 KiB each alongside a 4 KiB initial thread. Repeat with only 4 KiB remaining for the second worker. | The three stacks use 20 KiB of backing plus three unmapped guard pages. In the second run, creation fails without changing existing stacks or charges. |
| 04-K · A3–A5 | Inspect the bootstrap stack before switching to kernel mappings. With protected mappings active, attempt to map the guard beneath a user stack, then write one byte below its usable range. | The physical bootstrap stack fits its budget without relying on a guard. The live guard stays unmapped. The write faults and adds no stack pages. |
| 04-L · A5–A6 | Exchange 256 bytes and four grants each way. Repeat with space for four reply grants and only one returned. Send a handle number in a payload with both grant counts zero. | The first call returns (0, 256, 4). Each vector uses at most 64 bytes. Only one output entry changes on the second call. The last exchange transfers no authority. |
| 04-M · A6 | Request five reply slots, alias the reply bytes and grant vector, then try four valid slots with only three handles available. | Reject the invalid layouts. The capacity shortage returns (5, 0, 0). No request reaches the service or changes either output. |
| 04-N · A5–A6 | Deliver requests through two differently authorized grants to one target and a grant to another target on the same endpoint. Put the other ID and stronger rights in the payload. | The first two receives report the same ID with their respective rights. The third has a different ID. Request bytes cannot choose either result. |
| 04-O · A6 | Send an empty request, receive a last-reference notice, then fail a receive. Inspect the results and the record each time. | Only the notice succeeds with a zero reply token. It delivers the retiring ID and a zeroed record. Failure leaves the record untouched. |
| 04-P · A6 | Request an atomic writable open with one reply slot, then two. Try to use the open to commit and to delegate the transaction. | The first request yields neither grant and retains no lock or name reservation. The second delivers both together. Only the transaction authorizes commit and it cannot be delegated. |
| 04-Q · A5–A6 | Launch with two equal-rights grants to target 91. Repeat by request and reply. Use descriptor 1 with masks 1 and 6. Copy the second entry into ordinary request bytes on the first call. | Each delivered entry carries its own view. The receives agree on target and rights, report views 0x00010100 and 0x00060100 respectively and distinguish the two grant identities. Forged bytes change none of these results. |
| 04-R · A6 | Terminate the service handling an ordinary call with attachments before delivery, after delivery and after reply commitment. | The receiver sees either the entire request with its grants or nothing. The caller gets status 7, 8 or the committed result respectively. Only the last case changes its reply buffers. |
| 04-S · A6 | Place both outputs exactly at the end of a private page. Try bytes alone, grants alone, neither, a one-byte spill, two separate pages and two aliases of the same bytes. Include an alias between input and output. | The valid layouts use at most one pin. Zero output capacity needs none. Invalid ranges return (6, 0, 0) before dispatch with no writes or new handles. |
| 04-T · A3–A4 | Enter the same kernel from disk and from the monitor with different reserved pages. Compare the entry trace, module identities and two maps. | One decoder and entry work in both cases. Each map covers its own live ranges. Only disk entry uses firmware services before transfer. |
| 04-U · A4 | Boot path 5 deliberately. Omit the initial process on paths 1–4 and 6, and omit a driver recipe on path 6. | Only the deliberate kernel-only image reaches the monitor. Invalid inputs cannot downgrade into a working bootstrap. |
| 04-V · A1–A2 | For each candidate pass a value greater than `UINT32_MAX` as `long` through an independently built caller and callee. Substitute a 32-bit `long` object, then a different calling convention with the same machine tag. | Matched pairs preserve the high bits. The tools reject both mismatches before publishing an image. Record unsupported object features separately. |
| 04-W · A3–A4 | Seed unused registers with nonzero values before preparing the transfer. Trace the first instruction and the first C call from both disk and image `go`. | Both paths pass only `RDI` and `RSI` on a fresh aligned stack. The other general registers are zero, IF and DF are clear and the first return address belongs to the kernel. A returning test body traps there. |
| 04-X · A5 | Launch a driver and an ordinary tool with different records. Inspect their stacks and registers before the first C call. | Both start through the same ABI. Each sees only its own record, no synthetic caller and no special driver frame. |
| 04-Y · A6 | Repeat the [wide exit test](https://github.com/Mega-DOS/Core/blob/19aae37051e5b32298490b2415b31a06dd95e5e2/test/q35/execution/check_program_image.py#L75-L89) with successful transfers and exit status 2⁴⁰. | The launcher reports 1099511627776. The output remains incomplete and the log complete. |
| 04-Z · A2 | Try a valid native command, an EFI image, a Windows image, a mismatched role, a missing marker, a duplicate object declaration, a bogus `e_lfanew` and a decoy signature in the payload. Execute the default stub under DOS. | Only the native command passes command admission. No failure grants authority or replaces a working output. DOS prints both lines and returns an error. |
| 04-AA · A2 | Link a `0x09` helper into a command and then a kernel. Try the same mask on an image, a reserved bit, an unsupported schema and a wrong CPU feature. | The helper works in both roles. Invalid inputs fail before use. Only selected members affect requirements. |
| 04-AB · A2 | Load four sections with both file alignments. Compare a separate `.bss` against a folded zero tail. Try a base conflict, a header entry and a required load fix-up in a fixed image. | Identical initialized and zeroed storage, no visible padding, no header mapping for a user image. Invalid cases fail without moving the image. |
| 04-AC · A3–A4 | Encode [both fixtures](#two-path-5-handoffs). Reorder the records. Add an optional unknown `TEST` v1 with one byte and seven zero pad bytes. Then require it, duplicate `ACPI`, remove or downgrade each required type, corrupt padding or lengths, or exceed 65,536 bytes. | Both directories decode with one selection. Reordering and the 704-byte optional variant preserve meaning. Every invalid variant fails before use. Warm re-encoding drops the unknown optional record. |
| 04-AD · A3–A4 | Change a reservation on a stale-key retry. Return three stale keys, another exit error or a new conflict separately. On warm entry replay the old map, then omit just the pin at `0x480000`. | Only a rechecked successful exit transfers. Compare the producer against live ownership even when structural decoding succeeds. A late conflict stops `go` without a firmware call. |
| 04-AE · A3–A4 | Keep ID 17 and the build name but change a kernel byte. Separately change the entry, overlap the handoff, misstate RSI or RSP, or substitute path 5 for an incomplete installed selection. | Reject before the jump. No substitute kernel, implicit monitor, grant or unsafe release. Check the [first call](#a3--disk-loader-entry-and-kernel-entry) separately under 04-W. |
| 04-AF · A4 | Truncate a path, change its namespace to zero, corrupt the primary header CRC or extend the ESP past the usable bounds. Separately change only the native partition array. | Bad source evidence fails admission. An array mismatch with a sound copied header fails the independent read. Withhold the block and writes. |
| 04-AG · A4 | Report an absent display with a zeroed `DISP` body, lose the mode on warm entry, then advertise a one-byte-short extent. Remove COM1 with and without a screen. Exercise the HAL and microkernel separately with both devices absent. | Serial alone supports the monitor. Malformed mode evidence fails. An absent UART prevents this monitor, even with a display. Core mechanisms and safe stop still work without either device. |
| 04-AH · A4 | Mark an XSDT child free, corrupt its checksum, advertise a warm root on disk or change the warm requester. Leave one root word nonzero, a pending APIC vector or a failed drain. Delay the final CPU reference separately. | Refuse unsafe evidence. Keep affected frames charged, with no prompt on failed takeover. Successful warm takeover keeps translation on, proves new walks and releases workspace only after both retirements. |
| 04-AI · A2 | Compare the writer and both readers on the [kernel byte example](#kernel-byte-example). Repeat with 4 KiB file alignment and a folded zero tail. Inspect the real EFI adapter separately. Try each of the six specified corruptions, a duplicate in the stub, a wrong machine, an ordinary command and the EFI application as a kernel. | All valid reports agree. The literal in constants is inert. Subsystem 10 stays distinct. Both readers reject each malformed or incompatible input independently of its digest. Keep the previous image and evidence unchanged. |
| 04-AJ · A2–A4 | Use the file and loaded limits exactly, then exceed each separately. Try the example on both Q35 layouts. Pin one page at `0x480000`, then only at `0x604000`. Retry the latter with a full-size image. Deny the resident copy or add a writable alias to live code. | A fitting destination succeeds if all other claims fit. The first pin blocks the example. The second costs one frame and blocks only the larger image. Reject each conflict before overwrite. Preserve the planner’s prior output on refusal. Count both sets of backing through the move. |
| 04-AK · A2–A4 | Change only file padding, only embedded data, an in-bounds entry, or both stack fields to a different valid allocation. Change one inspector result. Retry with a stale producer identity or a modified placed page. | Padding never becomes visible. Reject changed selection, evidence or placement even when the file parses. No failed build replaces the working artifacts. Require fresh stack backing and verify the original monitor build identity on image `go`. |
| 04-AL · A4–A5 | Encode the [path 6 example](#path-6-encoding-example) for disk and warm entry. Swap two driver identities and recipes, alter just a template byte, role, connection, stack, queue slot or final mapping. Drop one module or reuse the path 5 selection. | Accept only the independently selected plan. No substituted module, mixed selection, directory pointer or partial grant reaches user code. Each user gets only its own A5 record. |
| 04-AM · A5–A6 | Start with two numbers left in each sequence. Cancel a queued call, cancel a delivered one and try its token against a later call. Submit a token as a handle and a handle as a token. | Only delivery spends a token. No cross-use, truncation or reuse. The later worker can answer once. Retirement notices still succeed with zero. |
| 04-AN · A5–A6 | Reserve the last two grant numbers. Race another grant against that reservation. Return just one, then try a two-grant batch and a single grant. Abandon a separately exposed provisional handle. | Refuse overcommit with 5. Spend one on the first reply. Publish no partial batch. The single grant gets the final number. Abandonment never recycles the issuer’s value. |
| 04-AO · A5–A6 | Send the assembler request, then a four-entry request with 232 encoded argument bytes. Try a fifth entry, excess bytes, a zero source handle and a copied launch header on an ordinary call. | The launch worker sees only descriptions with zero handles. Only the committed child gets usable local handles. Refuse oversize or invalid launches. Ordinary delivery never selects a child. |
| 04-AP · A5–A6 | Compare the staged compiler with its 24-byte final request. Change a total, append trailing data, split an argument across batches and corrupt its final padding separately. | Accept only exact, well-formed totals. The worker receives no vector in the final call. Verify all five descriptions and the child’s ordered record independently. |
| 04-AQ · A3–A4 | Grow the map from 682 to 683 descriptors of stride 48 before freeze and on a stale-key retry. Change a previously sufficient map to [B](07-microkernel-and-hal.md#worked-takeover) with a mandatory request for eight. | Charge the buffer overlap during preparation. Neither frozen overflow nor seven available frames permits another exit. Retain actual claims and the independent failure path. |

For 04-T, 04-W and 04-AC–AH, separate host byte checks from live evidence. For [Core #56](https://github.com/Mega-DOS/Core/issues/56) and [#58](https://github.com/Mega-DOS/Core/issues/58) on each Q35 firmware pair, inspect the actual directory, payload, reservations, device state and entry independently of serial output. Require a fresh prompt and known-block comparison on each valid path. Record changed claims, stack bounds, peak frames and the first failed check. The [existing decoder](https://github.com/Mega-DOS/Core/blob/320aecfa4f19ea7800802e09d4773dbf23ee513f/microkernel/docs/handoff.md) checks directory shape and payload location only. A passing fixture cannot establish guest entry, device retirement or physical hardware behavior.

06 defines the C types and permitted declarations. 07 specifies service receive and reply operations, blocked threads, startup recipes and teardown. 08 defines persistent formats separately. 10 assigns service operations and defines how larger launches are prepared within bounded storage.
