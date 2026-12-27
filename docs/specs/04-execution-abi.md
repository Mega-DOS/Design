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

Confine the [UEFI x64 calling convention](https://uefi.org/specs/UEFI/2.11/02_Overview.html#x64-platforms) to the firmware adapter. This includes entry from firmware, firmware calls and any callbacks. If a port later uses [UEFI runtime services](https://uefi.org/specs/UEFI/2.11/08_Services_Runtime_Services.html) after boot, isolate those calls in the adapter too. The kernel, HAL outside that adapter, drivers, services and applications share one native calling convention. A future Arm binding can use [AAPCS64](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst) without changing the records.

A pointer passed within one process borrows the stated byte range until return. A callee that queues work must copy the data or acquire an explicit longer-lived grant before returning. A pointer from one process has no meaning in another.

### Comparing x86-64 calling conventions

**Native choice.** For a simple sequence of integer or pointer arguments use RDI, RSI, RDX, RCX, R8 and R9 in order. No mandatory home area is needed. With [Microsoft x64](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention), RCX, RDX, R8 and R9 carry the first four and the caller reserves 32 bytes of home space. The [Readable method](../../scripts/probe-readable.m) has five arguments counting the receiver and selector. All five fit in native argument registers. A kernel reached from a monitor can use the native convention without reproducing a firmware call.

For nine `uint64_t` arguments the caller aligns `RSP` to 16 bytes before `call`. On entry the return address is at `[RSP]` and arguments seven through nine are at offsets 8, 16 and 24. Return a single `uint64_t` in `RAX`. Restore `RBX`, `RBP`, `R12–R15` and the stack, and keep DF clear across calls. An asynchronous interrupt must preserve every interrupted value its handler can change, including caller-saved registers. Apply the full processor supplement for mixed classes and stronger alignment requirements.

**Bootstrap comparison.** Check the choice against Microsoft x64 using the same LP64 sources, no red zone and the same COFF and PE32+ requirements. Exercise integer and pointer calls in both directions across C and assembly. Include register exhaustion, structure arguments and returns, variadic calls and preservation of machine state. Measure stack bounds along whole paths, emitted code size, runtime helpers and changes required to the tools. Use small host fixtures for cases beyond the current native compiler. Record gaps before freezing ABI 1.

The [first host experiment](../../research/clang-coff.md) linked a freestanding C23 caller to two C++ objects. Clang's Windows MSVC target and its Cygwin target both emit AMD64 COFF but disagree about `long`. The [calling convention probe](../../research/abi-probes.md) varies the call separately while keeping the LP64 data model. [Wayfinder #23](https://github.com/Mega-DOS/MD-Design/issues/23) tracks the remaining profile and conformance work.

**Later interoperability.** As facilities become available, exchange objects between the [base and extended builds](09-native-tools.md#one-suite-two-builds) in both directions. Test Objective-C dispatch. Exercise C++ exception handling within the C++ runtime and translate failure at a C entry point. The runtime ABIs remain separate choices. These tests add no Stage 0 prerequisites.

## A2 · Object files, static libraries and program units

The bootstrap uses the [PE/COFF formats](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) for the following stages of a single-target build. [Universal binaries](../adr/0013-coherent-representations.md#a-portable-file-keeps-its-bytes) and [installer packages](../future-goals.md#executables-and-installers) can come later.

| Extension | Format | Role |
| --- | --- | --- |
| `.OBJ` | Relocatable COFF object | The compiler or assembler emits sections, symbols and link-time relocations. |
| `.LIB` | Static COFF archive | The librarian indexes `.OBJ` members by symbol. The linker selects the members needed by the program. |
| `.EXE` | PE32+ image | The linker emits one serialized Mega-DOS program unit. |

For example, the linker can resolve a call from `COPY.OBJ` to a routine in `IO.LIB` and produce `COPY.EXE`. It resolves the COFF symbol references at link time and emits only the image base relocations needed at load time. The command runs without either build input. Renaming an object or archive to `.EXE` cannot make it executable.

**Compatibility boundary.** A1 governs data widths and calling conventions. An AMD64 COFF machine tag alone cannot establish ABI compatibility. Reuse standard encodings where they serve Mega-DOS. Omit unused features and give any Mega-DOS extension an explicit identifier and version so tools can reject unsupported requirements. Preserve the meaning of standard fields.

**Bootstrap subset.** Start with ordinary sections, symbol and string tables, the [two AMD64 relocations](09-native-tools.md#amd64-link-time-relocations) and indexed static archives. Read selected members within a bounded workspace. Leave import libraries, implicit linker directives, COMDAT selection and Windows debugging records outside the initial requirements. Diagnose unsupported features that affect the link, including the archive member and relocation site where applicable.

**The loadable unit.** A native program unit has a manifest and typed streams for code, immutable data, writable data, relocations and its own resources. Flattening that unit produces a single [PE32+ image](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format). A self-contained command can run from that stream alone. An application can own multiple units and shared resources. Its [ZIP representation](../adr/0001-program-units-and-applications.md) belongs to application interchange.

**Minimum for self-hosting.** The only file types the base system needs to understand are executable units and text files. Basic properties are optional. The proposed first implementation stores each linked unit directly as a PE32+ stream and uses plain text for sources, headers and build instructions. The filesystem handles `.OBJ` and `.LIB` as ordinary byte streams. Only the build tools interpret their contents.

At Stage 0 the tools can exchange the same byte streams through memory or files and need only the formats their own build uses. Both Stage 1 offline builds must work without extended properties, a type registry, ZIP, a general serialization service or a filesystem that can split a unit into named streams. At Stage 1 the native toolchain must also produce every executable required for the next boot, including the platform loader.

### Loading a fixed image

Derive one bounded image description from the PE headers and section table. The same validation and mapping rules apply when a native unit manifest supplies the description directly. The disk and monitor paths can use the same checks with different byte sources.

- Check architecture, ABI, entry point, image size, section count, bounds and alignment before mapping. For each region distinguish initialized bytes, memory extent and permissions. [PE file alignment](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#section-table-section-headers) can round the raw size above the virtual size. Exclude padding, zero the uninitialized tail and clear unused bytes on exposed pages.
- Statically link the bootstrap units. Reject unsupported directories or fix-ups that affect loading, unresolved imports, overlapping mapped pages, writable executable aliases and entry points outside aligned, initialized executable code. Reject out-of-range relocations before applying them. Keep the firmware loader’s relocation requirements separate from the fixed placement of the first kernel.
- Use the linker’s declared virtual base for an ordinary user unit. Default to `0x40000000`. Reject a conflict in that address space. Two processes can use the same virtual addresses with private backing frames. Keep load-time rebasing of user units outside the first profile.
- Give the first independently linked kernel a fixed physical load address in the machine profile. Enter with the required [identity mappings](#a3--disk-loader-entry-and-kernel-entry). Once resident, copy the kernel, HAL and Monitor to other frames and remap their linked virtual addresses to the copies. Aliasing the same physical frames cannot free them. Keep the [next load area reclaimable](07-microkernel-and-hal.md#placing-and-starting-a-replacement). The base and capacity still need measurement against both firmware maps.

**Sections.** On the reference machine use 4 KiB memory alignment. Default to 512-byte file alignment and accept 4 KiB file alignment to facilitate direct mapping. Keep PE headers out of ordinary process mappings. Permit multiple pages per section within the target’s address and resource limits. Omit empty sections.

| Section | Contents | Mapped permissions |
| --- | --- | --- |
| `.text` | Initialized machine instructions, including entry | Read and execute |
| `.rdata` | Constants and immutable tables | Read |
| `.data` | Initialized mutable data | Read and write |
| `.bss` | Zero-initialized storage with zero raw size | Read and write |

Keep `.bss` available to the assembler. A linker can fold it into the zero-filled tail of `.data` if alignment and permissions agree. Emit zeros for any part of that tail covered by file alignment. A loader must zero the remaining virtual extent. Expose no file padding or residual frame contents. See the [PE section header rules](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#section-table-section-headers).

06 defines source restrictions. [09 Native tools](09-native-tools.md#selecting-objects-and-library-members) covers selection and the evidence each tool supplies. Dynamic linking, plug-ins and [multi-target packaging](../future-goals.md#universal-binaries) are outside the bootstrap demonstration.

### Identifying a native binary

**Version the contract independently.** ABI 0 is experimental. Rebuild disposable fixtures when it changes. Never bless an old Microsoft x64 or LLP64 object by adding a label. Aim to freeze ABI 1 during Stage 0. A new compiler, OS release or optional feature alone does not change that generation. Advance it for an incompatible change. A consumer must explicitly support the given generation. It cannot infer compatibility from a smaller number.

Use the same **32-byte fixed record** for an object and a native image. Offsets below are hexadecimal. Multibyte integers are unsigned, naturally aligned and little-endian.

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

**Roles.** Use `0x01` for an ordinary program, `0x02` for a service, `0x04` for a driver, `0x08` for the microkernel, `0x10` for a platform loader and `0x20` for a shared library. Reserve `0x40` and `0x80`. Reserving a library role imposes no dynamic linking requirement. A role constrains the use of a binary. Only the launch or boot policy can give it authority.

An object must have at least one checked role. An image must have exactly one. For example, `0x09` on a checked arithmetic object permits use in either a program or the kernel. The selected image role must occur in every included object’s mask. [06 C1](06-base-languages.md#checking-an-objects-roles) defines how a producer checks the requested set. The [A4 module role](#a4--handoff-directory) describes startup responsibility and has its own encoding. For example, kernel role 1 in that directory corresponds to binary bit `0x08`. Never copy one field into the other.

For each of the three feature sets take the bitwise union over all included objects. Exclude unselected members. Reject a union exceeding the build target. For example, selecting a routine requiring AVX2 either adds the requirement to the executable or fails the build. The loader checks the result against available facilities before execution. An optional instruction in an unselected member cannot raise the baseline.

| Producer | Consumer check |
| --- | --- |
| Compiler through assembler, or hand-written assembly | Emit one link-only `.mdabi` section per native COFF object. Check it against the COFF machine and requested target. Keep restricted-build call evidence in [`.mdcall`](09-native-tools.md#n3--what-must-pass-before-publication) independently. |
| Librarian and linker | Preserve the member records. Check every direct object and every selected member. Require compatible roles and the same ABI. Combine their requirements within the declared target limits and emit one canonical image record. Remove the input sections. |
| Native image writer | Use a Mega-DOS PE subsystem and put the image record at the end of the DOS stub immediately before `PE\0\0`. Preserve the standard PE offset. Emit a real EFI application for the firmware path in A3. |
| Inspector and loader | Require the subsystem **and** record for a native image. Check the requested role, machine, ABI and all requirements against the headers, actual target and available facilities. An image that only resembles a native image must fail before activation. |

Reject missing, duplicate, truncated or contradictory declarations, unsupported versions or required features and nonzero reserved fields. Bound all offset and length arithmetic before accessing a record. Report the affected input, expected target and mismatch. An explicit firmware build may use the adapter described in A3. Ordinary links must reject foreign objects. Neither these checks nor the signature bytes authenticate a publisher.

**Finding the record.** Validate the MZ header, read the little-endian `e_lfanew` at file offset `0x3c` and check the PE signature and header bounds there. Check for underflow and sufficient stub space before reading the fixed record at `e_lfanew − 32`. Never search for a matching string. A future schema can put bounded extension bytes immediately **before** this record, toward lower offsets. The fixed record stays in place. Reject extensions under the first schema.

**Sizing example.** A record at `0xa0` ends at a PE signature at `0xc0`. Add 4 signature bytes, a 20-byte file header, a 240-byte optional header and 40 bytes per section. One section ends the headers at 496 bytes. Four take 616 bytes, rounded up to 1 KiB at the default file alignment. Compute the actual size with checked arithmetic.

**Implementation boundary.** [MD-Core #52](https://github.com/Mega-DOS/MD-Core/issues/52) used the experimental 16-byte `MD0-SYSV-LP64-NR` marker at DOS header offset `0x24` and in [link-only inputs](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/tools/build/x86_native.py#L75-L106). Its [one-section program](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/monitor/docs/program.md#accepted-image) exercises a smaller profile. Rebuild those fixtures for the new record. [Wayfinder #23](https://github.com/Mega-DOS/MD-Design/issues/23) still needs numeric schema, data-model and convention IDs, flag and feature assignments and complete independent byte fixtures.

### Distinguishing Mega-DOS from Windows

Use a distinct [PE Subsystem](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#windows-subsystem) for native images. Windows `NATIVE` (1) already has a meaning. The candidate `0x444D` spells `MD` in file order. The [survey](../../research/abi-probes.md#subsystem-survey) found no matching assignment in the tables checked. This is **provisional**. Before adoption, repeat the check, request an assignment if there is a registry and otherwise announce the proposed use for collision review. Make no assumption about how a foreign loader will react to an unknown value.

Supply a replaceable, working 16-bit DOS stub. It must identify Mega-DOS and exit unsuccessfully under DOS. Preserve `MZ`, the pointer to the PE header and the reserved ABI record on replacement. The default message is

> This program requires Mega-DOS.
>
> Your DOS is insufficiently Mega.

**Before freezing ABI 1.** Publish the exact record and section layouts, relocations with range and overflow rules, archive indexes, placement constraints, rejection cases and complete byte examples. A second implementer must be able to assemble, link, inspect and load the examples using the documentation alone. Exchange inputs in both directions. Distinguish a well-formed unsupported target from a malformed file.

### Initial stack size

For [restricted builds](06-base-languages.md#c1--what-the-bootstrap-must-build), the linker checks the explicit stack budget under [09 N3](09-native-tools.md#explicit-stack-budgets). Programs outside the proof requirement, including unselected Executive services and the native tools, supply a stack allocation size without a static proof. Both use the same launch interface. The call graph and proof stay in the build.

For a Mega-DOS user program, round the initial thread’s requested size up to a whole target page. Write that same byte count into both [PE32+ optional header fields](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#optional-header-windows-specific-fields-image-only), `SizeOfStackReserve` at offset 72 and `SizeOfStackCommit` at offset 80. Both are little-endian `u64` values relative to the optional header. A native unit manifest supplies the same size. Exclude the guard page.

The loader must reject truncated fields, zero, unequal or unaligned sizes, and any size that cannot be represented or mapped safely with its guard. A user module selected during boot carries the validated size in its A4 startup recipe so it can start after the loader retires. A5 uses this size for the initial thread only.

## A3 · Disk loader entry and kernel entry

The first Mega-DOS instruction belongs to a platform adapter. On x64 UEFI, emit the disk loader as a PE32+ [EFI application](https://uefi.org/specs/UEFI/2.11/02_Overview.html) with machine `0x8664` and subsystem `10`. Use the installed [named boot option](02-reference-machine.md#m2--x86-64-reference-configuration). The [removable-media default](https://uefi.org/specs/UEFI/2.11/03_Boot_Manager.html#removable-media-boot-behavior) is `EFI/BOOT/BOOTX64.EFI`. Accept the [EFI image handle and system table](https://uefi.org/specs/UEFI/2.11/04_EFI_System_Table.html#efi-image-entry-point) through `EFIAPI`. A native adapter documents its reset state and source of hardware information. Both supply the loader with a memory map, hardware description, boot I/O and the ability to finish that I/O. An adapter unable to persist an attempt must report that limitation to 05.

**Boot source.** Record `BootCurrent` when present and the actual [loaded image device and path](https://uefi.org/specs/UEFI/2.11/09_Protocols_EFI_Loaded_Image.html#efi-loaded-image-protocol). Resolve the device handle before leaving boot services. Copy the relevant device path, controller and namespace evidence, GPT disk GUID, ESP partition number and unique partition GUID into bounded handoff data alongside the selected installation identity. Keep the values needed to match the disk independently of firmware handles. A boot option number provides context only. Recovery may have a different source from the installation it inspects.

Finish policy selection and all boot storage operations before retiring platform services. On UEFI, obtain the current memory map and call [ExitBootServices](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html#efi-boot-services-exitbootservices). If the map key is stale, refresh the map and retry within a fixed bound using only permitted services. Recheck placement. On exhaustion stop or reset. Never branch on a failed exit. A successful exit allows trusted startup code to take control. Keep potentially reachable memory reserved until the HAL has contained inherited device access under [07 K2](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read).

**Early stacks.** Check the loader’s entry budget against the platform’s stack contract. The loader must reserve the kernel’s separately budgeted bootstrap stack in the A4 physical map before handoff. Neither stack depends on the Executive reading a user program header. The link checks apply even before installing our page tables. Guard pages take effect only once Mega-DOS controls the active mappings.

**x86-64 kernel entry.** Keep paging active in 64-bit mode on one bootstrap CPU. [UEFI supplies initial mappings](https://uefi.org/specs/UEFI/2.11/02_Overview.html#x64-platforms). Reserve all live page tables, exception state and stacks until replaced. Apply [02 M4](02-reference-machine.md#m4--from-disk-loader-to-independent-operation) to firmware device queues and buffers before releasing any boot services memory. Keep fault handling available through the change of mappings.

- Enter at ring 0 in long mode with maskable interrupts disabled and the direction flag clear. Pass the physical handoff directory address in `RDI` and its exact byte length in `RSI`. Set `RSP` to the 16-byte-aligned top of the dedicated bootstrap stack. Zero every other general-purpose register, including `RBP`. A direct branch or a jump through RIP-relative memory can leave all scratch registers clear.
- **Jump to a kernel-owned assembly stub.** There is no saved return address, home area or continuation in the loader or monitor. The stub’s ordinary System V `call kernel_entry` pushes an eight-byte return address inside the kernel. At entry to the C routine, `RSP + 8` is aligned to 16 bytes. Account for the call in the stack proof and trap if the routine returns. A direct jump to an ordinary C function would give it the wrong stack alignment.
- Identity-map the kernel entry, handoff pages and bootstrap stack. Keep live transfer code, translation tables and exception state reachable until replaced. The kernel can build the rest of its mappings from the physical inventory.
- The kernel must install its exception vectors and protected mappings before enabling interrupts or starting user code. Check the directory before using it to free memory or issue grants. Stop or reset on failure. A reset after a recorded trial consumes that attempt.
- Retire loader memory only after the last reference and outstanding transfer end. Keep the bootstrap stack reserved through the stack switch. No peripheral driver retains a firmware callback.

## A4 · Handoff directory

### Bootstrap handoff

The [single linked Q35 image](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/boot/docs/README.md#private-boundary-for-the-first-prompt) can use a private `QMD0` record internally. [MD-Core at 4396282](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/boot/stage0.h#L15) uses version 3. End that exception when the first startup process is loaded **or** the first independently built kernel is tried, whichever comes first. A later `run` or a built-in driver probe alone does not start the service chain.

**One entry.** The disk loader and [monitor go](07-microkernel-and-hal.md#placing-and-starting-a-replacement) use the same image checks, placement rules, fresh `MDBH` directory, A3 machine state and kernel entry. Identify every loaded module and its live extents. Use the same format even if one EFI file contains the whole set. A raw address experiment can ignore the directory.

**Migration from Stage 0.** [MD-Core #52](https://github.com/Mega-DOS/MD-Core/issues/52) exercised native kernel, driver and command entry with the private boot record. The current [raw address transfer](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/cpu/x86_64/handoff.S) supplies no directory. The [directory checker](https://github.com/Mega-DOS/MD-Core/issues/53) and [frame planner](https://github.com/Mega-DOS/MD-Core/issues/55) precede the independent kernel trials from [disk](https://github.com/Mega-DOS/MD-Core/issues/56) and [monitor](https://github.com/Mega-DOS/MD-Core/issues/58).

On a warm transfer build the map from current ownership. Reserve the old execution path until the last instruction that needs it. Carry forward verified boot-source facts and still valid platform data, including the ACPI root and optional display description. Never pass an obsolete free list, a firmware handle or a live grant. Boot services have already ended. Reevaluate device state. Origin is diagnostic. A monitor transfer cannot select an installed pair, start or confirm a trial, or count as a disk boot.

**Proposed v1 encodings.** The selection rules apply independently of the final numbers. [Startup recipes](https://github.com/Mega-DOS/MD-Design/issues/13) still need a byte layout and validation fixtures.

| Selected path | Required modules | Monitor |
| --- | --- | --- |
| Installed or recovery, 1–4 | One kernel and one initial process, plus selected modules | Only an explicitly armed developer boot may enter. Developer status alone is insufficient. Consumer images omit it. |
| Temporary kernel only, 5 | Exactly one kernel with its built-in monitor | Always armed |
| Temporary with startup modules, 6 | One kernel, one initial process and the other required modules | Always armed |

Select the profile before checking inventory. Missing or malformed modules fail that selection. Never infer path 5 from missing data. Paths 5 and 6 have no installation, policy generation, installed image, checkpoint or attempt references. Set those fields and the selection reason to zero. Keep the developer installation flag clear on these temporary paths. Describe the actual loaded modules separately. Every user module needs a valid recipe, even in the temporary package.

### Directory layout

**Common v1 header.** Both records in A4 and A5 begin on an 8-byte boundary. Bytes 0–3 are the four ASCII magic bytes in order. Bytes 4–5 hold version 1, 6–7 the fixed header size, 8–11 the entire record size in bytes and 12–15 zero. All numbers are little-endian. Limit each record to 65,536 bytes. Reject unknown versions, flags, nonzero reserved fields, truncation, trailing bytes or a mismatch with the supplied record length. Check each count against remaining bytes before multiplication.

**Boot header `MDBH`, 96 bytes.** Installation, image, checkpoint and attempt references are opaque numbers. A reference conveys no authority. Physical addresses use the suffix `_pa`.

| Byte offset | Fields in order | Meaning |
| --- | --- | --- |
| 16, 20 | `u32 region_count, module_count` | Region table follows the header. Module table follows the regions. |
| 24, 26, 28 | `u16 path, flags` and `u32 reason` | Path 1 accepted pair, 2 trial, 3 recovery, 4 local developer image, 5–6 [bootstrap](#bootstrap-handoff). Bits 0–4 report developer installation, reduced protection, armed independent watchdog, armed monitor and monitor origin respectively. Only paths 5–6 may report monitor origin. |
| 32, 40 | `u64 installation, policy_generation` | Current installation and accepted trust policy. |
| 48, 56, 64 | `u64 image, checkpoint, attempt` | Selected image and matching state. Recovery identifies its own image and has checkpoint zero. Only a trial carries a nonzero attempt. |
| 72, 80, 88 | `u64 platform_pa, platform_bytes, watchdog_deadline` | Bounded platform description and absolute timer deadline in platform ticks, zero if unarmed. |

Reason 0 means normal selection, 1 interrupted trial, 2 rejected candidate, 3 unavailable boot record, 4 no permitted pair, 5 failed recovery copy and 6 attempt write failed. Record the immediate cause in the header. Additional diagnostic history belongs to the boot log. Path 4 requires the developer flag. A developer installation keeps its flag even when running ordinary binaries.

| Table | 32-byte entry in field order | Validation |
| --- | --- | --- |
| Region | `u64 physical, bytes, virtual`, `u32 owner`, `u16 kind, rights` | Nonempty whole pages in physical order, disjoint across all banks. Cover every RAM frame once. Exclude device registers. |
| Module | `u32 id, role`, `u64 entry, recipe_pa, recipe_bytes` | Unique nonzero image-local ID. Role 1 kernel, 2 initial process, 3 driver, 4 service. Check the selected path’s inventory above. |

Region kinds are 1 free, 2 reserved, 3 loader workspace, 4 bootstrap stack, 5 handoff data and 6 module segment. Only segments carry a nonzero owner and a virtual address for that owner. Rights bits 0–2 mean read, write and execute. For other kinds set owner, virtual and rights to zero. Require exactly one bootstrap stack. Check each module’s entry point against its own executable segment. The kernel’s initial virtual address equals its physical address.

Place the directory, platform description and startup recipes wholly inside reserved handoff data, in disjoint ranges. Identify the description format explicitly. Include the copied A3 boot source, the module build identities and any validated [display information](02-reference-machine.md#first-local-display) in the versioned platform description. Associate identities with the image-local module IDs. On the PC capture the [ACPI root](https://uefi.org/specs/UEFI/2.11/04_EFI_System_Table.html) and reserve the external tables still needed. Validate each extent and checksum before use. Copying the root alone does not preserve those tables. A future port may pass a device tree. The description encoding remains open. A recipe records the allowed device bindings, resources and initial connections for a user component selected by the bootstrap inventory or under 05. The kernel entry uses a zero recipe address and length. 07 defines how the initial process redeems these descriptions for restricted grants. Device discovery alone must confer no access.

**Early display.** Before leaving boot services, copy the active [UEFI graphics mode](https://uefi.org/specs/UEFI/2.11/12_Protocols_Console_Support.html#efi-graphics-output-protocol) into the platform description. Record the framebuffer physical base and byte extent, visible width and height, pixels per scan line, pixel format and any required channel masks. Pass values independent of firmware pointers. Represent an absent or unusable linear framebuffer explicitly. This adds no field to the fixed `MDBH` header. The HAL validates the description and establishes a bounded mapping under [02 M2](02-reference-machine.md#first-local-display).

**Encoding example for 04-D.** Eight regions and four modules require `96 + 8 × 32 + 4 × 32 = 480` bytes for the directory alone. Charge backing frames, recipes, platform data and page tables separately where they occupy distinct RAM. Use these synthetic values to compare encoders. They do not describe a bootable release.

- Use 4 KiB frames starting at `0x40000000`. The first seven regions occupy one frame each, in order — reserved, handoff data, stack, kernel, initial process, storage driver and file service. The eighth region contains the remaining 32,761 free frames. This contiguous fixture deliberately omits the real PC memory holes.
- Module IDs and roles are both 1, 2, 3 and 4 respectively. Each module has a single read-execute segment with its entry at the start. Use the physical address for the kernel and `0x10000` in each user address space.
- Put the directory at the start of the handoff frame. A placeholder for platform data occupies 128 bytes at offset `0x200` in that frame. Each user module has a 16-byte recipe at offsets `0x300`, `0x310` and `0x320` respectively.
- Use trial path 2, installation 1, policy 3, image 2, checkpoint 8 and attempt 41. Set flags, reason and deadline to zero.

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
3. A handle is a nonzero 32-bit identifier resolved against the recipient’s live grants. Never reuse a retired value in the same process. Exhaustion must fail cleanly. Bound storage by the number of live grants. Treat the delivered rights and view as a local description. Editing that copy cannot change the grant. Recheck the live grant, scope and lifetime on every operation.

**Stage 0.** The [machine monitor’s `run` operation](07-microkernel-and-hal.md#running-tools-from-memory) uses this same `MDLP` record. A role can refer to a stream backed by a monitor buffer before any file service exists. The monitor resolves the name and installs a grant for that stream. The program receives a process-local handle.

**Private object kinds.** Assign explicit numbers as the microkernel adds kinds. Zero is invalid and one identifies a monitor buffer internally. Keep these numbers out of launch records, persistent data and the Executive type registry. A kind confers no authority.

**Standard streams.** Accept each [standard role](12-streams-and-pipes.md#standard-roles) at most once. All three are optional. Use an opaque reference to the granted stream. The role selects its purpose independently of the local handle, any library descriptor and the IDL view. Apply [per-destination results](12-streams-and-pipes.md#independent-results) before handing a result to another tool. See [live pipes](12-streams-and-pipes.md#live-pipes) for concurrent producers and consumers.

**Proposed flags layout.** Bit 0 permits delegation. Bits 1–7 must be zero. Bits 8–15 identify an agreed, versioned [IDL descriptor](10-executive-and-dos.md#local-interface-discovery) and bits 16–31 select optional interface versions in it. Reserve descriptor zero and an empty mask for grants without service interfaces. Reject unknown encodings and unrepresentable views. Never truncate a view or reinterpret it by changing the role.

For the examples, descriptor 1 requires Inspectable v1. Its first four optional bits designate Readable v1, Readable v2, Seekable v1 and Writable v1 in that order. This allocation tests whether the existing word suffices. Measure the real contracts before fixing its widths.

**Assembler example.** A build requests 4–10 MiB and receives 7 MiB. Give the compiler a separate handle for launching the assembler in the same job. The compiler submits two grants with the launch request, one input and one output without onward delegation. The launch service installs them directly in the child. With no text arguments the assembler receives 80 bytes. Example grant entries are `(1, 11, 1, 0x00010100)` and `(2, 12, 2, 0x00080100)`. The assembler shares the same 7 MiB commitment. It can still use 11 after compiler exit. Cancelling the job expires both grants, including any derived mappings in surviving services. The output grant in this example permits writes alone. It cannot publish an atomic draft.

## A6 · Service calls and buffer lifetime

A service may implement operations in C23 or Objective-C23. The [interface contract](10-executive-and-dos.md#proposed-interface-contracts) uses the same handles, operations and bounded data in either case. Keep object pointers, selectors, class layouts, ownership conventions and exceptions within the process.

**A call must support up to four grants in the request and up to four in the reply, independently.** The caller chooses how many reply grants it will accept, including zero. A successful exchange delivers the reply bytes and all returned grants together. A transport failure delivers neither. A handle number in message bytes carries no authority. Request delivery and reply publication are separate atomic events. Losing a reply cannot undo work already performed by the service.

### Shared targets

**A service grant must name a shared target.** A target binds one service endpoint instance to an opaque ID for one live object. The kernel obtains the target, effective rights and immutable interface view from the invoked grant. The caller supplies its handle and operation as before. It cannot select another target by copying an ID into the request. Keep the ID out of the A5 transfer record. Two grants to the same target can have different views, rights, lifetimes and delegation rules.

The service assigns an ID when issuing the first grant. In the proposed v1 layout use increasing nonzero 64-bit IDs per endpoint instance. Reject reuse and exhaustion. Delegation refers to the same target. Two independent opens of one file have different targets. A persistent file ID cannot identify an open.

For an [atomic writable open](08-disk-and-recovery.md#d12--atomic-saves-by-default), return the open and its transaction as two grants to distinct targets in the same reply. Only the open can be delegable. Budget two of the four reply slots. A read-only open still needs one. No partial pair may escape on failure.

**Proposed receive results.** Extend [07 K5](07-microkernel-and-hal.md#shared-target-lifetime) with kernel-supplied results outside the caller-controlled bytes. The receiving service knows the endpoint from its receive handle. The named results below specify order and meaning. Their x86-64 register or memory placement is open. Zero-extend 32-bit results. Preserve the user stack pointer and all registers designated as preserved by the trap ABI.

| Receive outcome | Status | Reply handle | Capacity | Target | Rights | View | Grant identity | 336-byte record |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Call | 0 | Nonzero reply handle | Reply grant capacity | Target ID | Effective rights | View | Grant identity | Request and attachments |
| Last reference | 0 | 0 | 0 | Retiring target ID | 0 | 0 | 0 | All zero |
| Failure | Status | 0 | 0 | 0 | 0 | 0 | 0 | Unchanged |

In this proposal the view carries `flags & 0xffffff00` from the invoked grant. Two grants can have identical views. To bind [inspection pages](10-executive-and-dos.md#inspection-and-info) to the original grant, try a server-only opaque 64-bit identity in the last result. Keep it stable for that grant and distinct within the endpoint instance while a stale continuation could refer to it. It confers no authority. Measure its storage separately before fixing the representation.

A successful receive with no reply handle is a kernel retirement notice. It grants no authority, consumes no grant slot and takes no reply. Only the kernel can produce that result. An ordinary message containing the same bytes still arrives with a reply handle. Receipt transfers cleanup to the service instance under [07 K5](07-microkernel-and-hal.md#worker-loss-and-service-teardown).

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

**In either direction**, the kernel resolves each source handle in the sender, validates authority and publishes all attachments together with fresh recipient-local handles. Populate each delivered A5 entry from the resulting protected grant, including at launch. Delegation keeps its descriptor and may clear optional bits. Reject the whole transfer if any entry widens the view or changes the descriptor. Preserve or narrow rights, scope, delegation and lifetime under [01 J2](01-jobs-and-memory.md#j2--delegation). For launch, install the request grants directly in the child. The launcher never acquires a transferable copy. The original caller receives any reply grants. [07 K5](07-microkernel-and-hal.md#k5--calls-delivery-and-replies) defines how a service returns a new grant and how cancellation competes with publication.

**Call result.** Return status, reply byte count and returned grant count in that order. Both counts are zero on transport failure. Write only the returned entries in sender order. Apply the same stack and register preservation rules as on receive. The caller treats condition flags as unspecified. A service refusal can be a successful exchange with an error in the payload and no grants. On a valid exchange, hidden and unknown service operations give the same [service result](10-executive-and-dos.md#local-interface-discovery). Codes 2 and 4 below concern the transport operation and authority to perform it.

The kernel must finish or abandon access to all caller buffers before returning. On failure after delivery, report that the operation may have taken effect. Never retry a write automatically. A queued operation needs its own copy or grant. For bulk data use a bounded shared region and check `offset ≤ size` and `length ≤ size − offset` before access. J4 in 01 governs revocation and outstanding DMA.

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1, 2 | Malformed input or unsupported version/operation, respectively |
| 3, 4 | Absent or expired handle, or insufficient rights, respectively |
| 5, 6 | Capacity unavailable, or invalid memory range, respectively |
| 7, 8 | Cancelled before delivery, or outcome uncertain after delivery, respectively |

## Earlier AArch64 proposal

Retain the [original Arm binding](https://github.com/Mega-DOS/MD-Design/blob/fa7ffe482e4b0db1eb65d33e9dbf15e9b6c21323/docs/specs/04-execution-abi.md) for a future port. It used AAPCS64 for C, a privileged EL1 kernel and EL0 processes. The loader and user entry stubs passed their respective record address and length in `x0` and `x1`.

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
| 04-O · A6 | Send an empty request, receive a last-reference notice, then fail a receive. Inspect the results and the record each time. | Only the notice succeeds with a zero reply handle. It delivers the retiring ID and a zeroed record. Failure leaves the record untouched. |
| 04-P · A6 | Request an atomic writable open with one reply slot, then two. Try to use the open to commit and to delegate the transaction. | The first request yields neither grant and retains no lock or name reservation. The second delivers both together. Only the transaction authorizes commit and it cannot be delegated. |
| 04-Q · A5–A6 | Launch with two equal-rights grants to target 91. Repeat by request and reply. Use descriptor 1 with masks 1 and 6. Copy the second entry into ordinary request bytes on the first call. | Each delivered entry carries its own view. The receives agree on target and rights, report views 0x00010100 and 0x00060100 respectively and distinguish the two grant identities. Forged bytes change none of these results. |
| 04-R · A6 | Terminate the service handling a call with attachments before delivery, after delivery and after reply commitment. | The receiver sees either the entire request with its grants or nothing. The caller gets status 7, 8 or the committed result respectively. Only the last case changes its reply buffers. |
| 04-S · A6 | Place both outputs exactly at the end of a private page. Try bytes alone, grants alone, neither, a one-byte spill, two separate pages and two aliases of the same bytes. Include an alias between input and output. | The valid layouts use at most one pin. Zero output capacity needs none. Invalid ranges return (6, 0, 0) before dispatch with no writes or new handles. |
| 04-T · A3–A4 | Enter the same kernel from disk and from the monitor with different reserved pages. Compare the entry trace, module identities and two maps. | One decoder and entry work in both cases. Each map covers its own live ranges. Only disk entry uses firmware services before transfer. |
| 04-U · A4 | Boot path 5 deliberately. Omit the initial process on paths 1–4 and 6, and omit a driver recipe on path 6. | Only the deliberate kernel-only image reaches the monitor. Invalid inputs cannot downgrade into a working bootstrap. |
| 04-V · A1–A2 | For each candidate pass a value greater than `UINT32_MAX` as `long` through an independently built caller and callee. Substitute a 32-bit `long` object, then a different calling convention with the same machine tag. | Matched pairs preserve the high bits. The tools reject both mismatches before publishing an image. Record unsupported object features separately. |
| 04-W · A3–A4 | Seed unused registers with nonzero values before preparing the transfer. Trace the first instruction and the first C call from both disk and image `go`. | Both paths pass only `RDI` and `RSI` on a fresh aligned stack. The other general registers are zero, IF and DF are clear and the first return address belongs to the kernel. A returning test body traps there. |
| 04-X · A5 | Launch a driver and an ordinary tool with different records. Inspect their stacks and registers before the first C call. | Both start through the same ABI. Each sees only its own record, no synthetic caller and no special driver frame. |
| 04-Y · A6 | Repeat the [wide exit test](https://github.com/Mega-DOS/MD-Core/blob/19aae37051e5b32298490b2415b31a06dd95e5e2/test/q35/execution/check_program_image.py#L75-L89) with successful transfers and exit status 2⁴⁰. | The launcher reports 1099511627776. The output remains incomplete and the log complete. |
| 04-Z · A2 | Try a valid native command, an EFI image, a Windows image, a mismatched role, a missing marker, a duplicate object declaration, a bogus `e_lfanew` and a decoy signature in the payload. Execute the default stub under DOS. | Only the native command passes command admission. No failure grants authority or replaces a working output. DOS prints both lines and returns an error. |
| 04-AA · A2 | Link a `0x09` helper into a command and then a kernel. Try the same mask on an image, a reserved bit, an unsupported schema and a wrong CPU feature. | The helper works in both roles. Invalid inputs fail before use. Only selected members affect requirements. |
| 04-AB · A2 | Load four sections with both file alignments. Compare a separate `.bss` against a folded zero tail. Try a base conflict, a header entry and a required load fix-up in a fixed image. | Identical initialized and zeroed storage, no visible padding, no header mapping for a user image. Invalid cases fail without moving the image. |

06 defines the C types and permitted declarations. 07 specifies service receive and reply operations, blocked threads, startup recipes and teardown. 08 defines persistent formats separately. 10 assigns service operations and defines how larger launches are prepared within bounded storage.
