# 09 · Native tools

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Opening draft** · Requires [06 Base languages](06-base-languages.md) and [08 Disk and recovery](08-disk-and-recovery.md) · Informs [P1 Self-hosting](02-reference-machine.md#p1--two-workloads-to-demonstrate)

You save `COPY.C`, start a build with the optional restricted profile and keep editing. The linker finds a call back into `COPY.OBJ` through a member of `IO.LIB`. If that call closes a cycle in this build, the tools must show the path and leave the last working `COPY.EXE` intact. The editor still holds your unsaved changes.

**Must** identifies a requirement. **Proposed** identifies a design to test. Tool roles describe work that has to happen. The number of commands, their names and their process boundaries remain open.

## One suite, two builds

**Keep the base build permanently useful.** Under [ADR 0012](../adr/0012-progressive-extension.md), the base build is an independently compilable subset of the full suite. Keep that compilation path available in a full installation. A developer should be able to build the same C23 project with modest workspace or with more expensive optimization, using the same sources, headers and [target ABI](04-execution-abi.md#comparing-x86-64-calling-conventions).

Build the [native C23 compiler](#n4--the-native-c23-compiler) so the base system can rebuild it without a host compiler or an extended tool suite. Share the driver, front ends, target descriptions, diagnostics, runtime interfaces, checks and tests across the suite wherever practical. For example, a larger optimizer can add passes after the same initial analysis. Keep the small assembly path usable on its own. Allow a different algorithm where sharing would cost too much. Keep the typed representation of each function independent of the target instruction set.

**Base independence.** From [Stage 0 replacement](#stage-0--replacing-the-tools) through the first workstation boot and both [N5 generations](#n5--proving-independence), require no C++ compiler or runtime, LLVM tools or libraries, or POSIX compatibility environment. This includes one-use generators. Check the origin of headers, tables, selected archive members and scripts. Trace every executable and service used. Implement the needed C library facilities on native interfaces. A C entry point to an LLVM library would still depend on its implementation.

Host development, the cross-built starting image and the initial seed tools remain available as [ADR 0008](../adr/0008-bootstrap-handoff.md) permits. The seed tools must run on the target without those optional facilities. Withhold the seeds for the clean repeat. Reused source is eligible if the base tools can rebuild it and it meets the output’s checks. Do not import generated intermediates to bypass a missing tool.

**Extended build, after Stage 1.** Maintain a downstream Clang/LLVM fork for production optimization, C++ and [source ports](../future-goals.md#porting-software). Keep our compiler, assembler and linker interoperable with Clang and LLD over the agreed object subset. A richer tool can support more features. Any tool producing a restricted build must preserve the [N3 evidence](#n3--what-must-pass-before-publication) and enforce the same checks. Treat LLVM IR as an internal choice. Preserve proof records across [LLVM metadata changes](https://llvm.org/docs/DeveloperPolicy.html#ir-backwards-compatibility).

Distinguish four results. Record the inputs, host, target and memory budget for each. Only the base build carries the mandatory 128 MiB workstation measurement.

1. Cross-compile a port elsewhere and run it on Mega-DOS.
2. Run the extended tools on Mega-DOS and build the port locally.
3. Use a separately supplied C++ seed and its prerequisites to build the full suite on Mega-DOS. Withhold the seed, its libraries and stale generated inputs. Have the replacements reproduce the suite from source. Track any [temporary POSIX dependencies](../future-goals.md#posix-compatibility) until the entire build runs natively.
4. Eventually try reaching that same result from just the base tools and original sources. This needs a way to translate the first C++ inputs. [LLVM's staged builds](https://llvm.org/docs/AdvancedBuilds.html) already assume a [host C++ toolchain](https://llvm.org/docs/GettingStarted.html#host-c-toolchain-both-compiler-and-standard-library). The route from C23 alone is an open research question.

## Stage 0 · Replacing the tools

Develop the C compiler, assembler and linker one component at a time. For an early test the compiler can emit assembly directly to a bounded memory buffer. A serial monitor can export the exact bytes for inspection before a filesystem is available. Feed the same bytes to the assembler on the target when it is ready. Test object and executable output the same way. Buffering changes where the bytes go. The assembly and object formats in N2 still apply.

**Tool handoff.** Use [independent completion results](12-streams-and-pipes.md#independent-results). Request raw transfers for binary objects. Run tools sequentially with named intermediates until [live pipes](12-streams-and-pipes.md#live-pipes) are available. With either method, collect every required result before replacing the working program.

**First compilation.** At the monitor, use [`run CC SOURCE ASSEMBLY DIAGNOSTICS`](https://github.com/Mega-DOS/Core/issues/65). Run one ordinary process with one thread. Keep timer preemption and BREAK available. Give it one self-contained C translation unit, an empty assembly destination and a distinct log. Pass zero arguments and use the [existing counted transfers](https://github.com/Mega-DOS/Core/blob/1bdb9b295da1f723f4d9d3c737582304a9e7a7de/monitor/docs/program.md#counted-raw-transfers). Measure transfer costs before extending that interface.

Reserve the resident image and [guarded stack](04-execution-abi.md#stack-allocation-and-guard-pages) before entry. The compiler manages a fixed arena in its own zero-filled writable storage. This first run needs no allocation trap, file service or concurrent launch. Keep the [monitor buffers](07-microkernel-and-hal.md#running-tools-from-memory) charged separately. When the compiler needs to look up an include by name, provide the [RAM workspace](11-datasets.md#the-first-ram-workspace) with an explicit directory grant.

**Check the handoff.** After tool exit, inspect the [exported bytes](07-microkernel-and-hal.md#commands-and-serial-transfer). When the assembler is available, compare them with its input. Try an empty artifact, an exact fit, one byte too little and interrupted extraction. A partial result must never be mistaken for a usable next input.

**When names first matter.** Exercise [the RAM workspace](11-datasets.md#the-first-ram-workspace) with a client that discovers `#include "sys/types.h"` while reading `src/main.c`. Open the header [relative to the granted include directory](10-executive-and-dos.md#opening-a-relative-name), read it and resume the source at the next byte. This tests the file interface independently of the self-contained [replacement inputs](#local-replacement-inventory).

Have the [workspace client](07-microkernel-and-hal.md#the-workspace-client) retain the transaction for `build/copy.obj`. Give the assembler only the output stream for that draft. After exit, end writer access, settle pending writes and check the full exit status, artifact and any required log. On success the authorized client explicitly publishes the object in RAM. Start the linker later with lookup and read access. Require it to open the intended published object and revision and read the exact bytes. Use the same publication rule for `build/copy.exe`. Stop on failure, substitution or uncertainty. A volatile success suffices for the next tool in this run. The clean repeat across reset still needs [durable inputs](#selecting-a-working-toolset).

**Stage 0 exit.** From local sources use the running tools to compile, assemble and link replacements for all three tools and any indispensable support. Repeat the build in a clean workspace with only the replacement tools and the original sources and build instructions. Withhold seed binaries, previous intermediate files and prebuilt libraries from the build. Track what actually ran and which inputs it consumed. Reopening saved artifacts must work across reset. Extracting results for comparison is useful. Sending them to a host to finish the build fails this test.

**Who drives the build?** The operator can follow local instructions and launch each tool in sequence through the machine monitor. A shell, script interpreter and build driver can wait. Link individual objects directly when possible. If the build depends on a driver, librarian, generator or separate checker, include it in the native replacement and the clean repeat.

**Where the platform ends.** The [Stage 0 platform](02-reference-machine.md#stage-0--self-hosting-tools) may remain cross-built for generic boot, launch, storage and I/O. Record the running components and preserve their required checks. Apply the [#20](https://github.com/Mega-DOS/Design/issues/20) boundary by function. A service may store the compiler's assembly bytes. If it generates those bytes, the build depends on a compiler in that service. Reproduce that transformation locally and withhold the original implementation for the repeat.

Count all support linked into a tool, including entry and exit stubs, stream clients, native C facilities and compiler-generated calls to runtime helpers. Rebuild these from source even when the platform contains a separate copy. Keep original headers among the inputs. Regenerate required derived headers and tables with the replacement tools.

### Local replacement inventory

For [Core #113](https://github.com/Mega-DOS/Core/issues/113) use the three reviewed, self-contained `bootstrap.c` files below. Preserve the original bytes including line endings. Keep the [sizes and SHA-256 results](https://github.com/Mega-DOS/Core/blob/f9755de09f18655290646b8d1c50afc760c83ead/test/toolchain.json), complete recipe, test sources and independent expectations locally. Record the actual seed builds and running images. The [host-transfer experiment](https://github.com/Mega-DOS/Core/blob/f9755de09f18655290646b8d1c50afc760c83ead/docs/test/toolchain.md#follow-the-generations) supplies a comparison. The production C23 compiler has its own [N4](#n4--the-native-c23-compiler) self-build.

Use the [reviewed seed profile](../../research/stage0-qualification.md) with Core writer `ac82d547e7a8ab3bd1ab0c38ef29e6761cb0c3ab`. Separate the seed sources, writer and harness from the running Core and the three replacement inputs. Preserve the tested seeds for recovery. The repeat must work with the seeds and their support unavailable.

Call the tested seed trio S, the first replacements A and the clean repeat B. Each row reads the indicated source and passes the complete assembly, then one AMD64 COFF object, then a PE32+ program through separate checked outputs. Sizes are bytes.

| Target and source | Tools for A in invocation order | Source | Assembly | Object | Program |
| --- | --- | ---: | ---: | ---: | ---: |
| [CC](https://github.com/Mega-DOS/Buildchain/blob/9ab82c03c4db6270562156b416c1a30329f31939/experiments/ccstream/bootstrap.c) | S.CC, S.AS, S.LD | 64,925 | 407,357 | 95,359 | 76,800 |
| [AS](https://github.com/Mega-DOS/Buildchain/blob/9ab82c03c4db6270562156b416c1a30329f31939/experiments/as/bootstrap.c) | A.CC, S.AS, S.LD | 28,204 | 171,335 | 40,803 | 36,352 |
| [LD](https://github.com/Mega-DOS/Buildchain/blob/9ab82c03c4db6270562156b416c1a30329f31939/experiments/ld/bootstrap.c) | A.CC, A.AS, S.LD | 15,674 | 85,609 | 19,515 | 18,432 |

Check each replacement before first use. After the [reset and verification](#selecting-a-working-toolset), use A.CC, A.AS and A.LD unchanged for **all three** B rows. Record the actual tool revision, input, result, length and digest at each step. Compare all nine complete outputs byte for byte between builds and check the pinned lengths and digests. Retain comparison evidence outside the clean build’s reach and charge its storage. A match cannot replace confirmation, provenance or execution evidence.

| Native support for these inputs | First loss on removal |
| --- | --- |
| CC’s C subset, source checks, arena, symbol and type handling, expression and control-flow translation and symbolic AMD64 emitter | Cannot translate the original sources or reject an unsupported construct |
| CC’s emitted `program_main` for `stream_main` tools, launch-record and role checks, handle accessors, counted byte input, output and diagnostic assembly (`int $129`) | No usable launch binding, input, output or error report in a replacement |
| AS’s instruction and operand checks, labels, `.globl`, `.text`, `.rdata`, `.data`, `.bss`, `.byte` and `.zero`, symbol and relocation tables and `.mdabi` | Cannot encode the actual streams or identify their calling convention |
| LD’s bounds, symbol, entry and ABI checks, relocation and section layout, DOS stub, native identity, PE32+ writer and 12-byte entry prefix | No checked runnable image. The prefix calls `program_main`, returns the full result through `int $128` and traps an unexpected return. |

The inputs exercise integer conversions and arithmetic, pointers, arrays, strings, structures and initializers, declarations, branches, loops and calls. Keep each tool’s private storage, bounds checks and text diagnostics in its own source. CC uses no `.data` directive for its own translation. AS and LD need it. The three objects use 1,098, 316 and 142 `REL32` relocations respectively. Check `MD0-SYSV-LP64-NR` in the final `.mdabi` section. LD also contains those bytes as ordinary data. Corrupt the marker alone and require rejection.

These ordinary programs need neither a preprocessing step nor an external runtime, archive, installer, service generator or separate checker. Generic copying, comparison and hashing may stay in the platform. A required tool-specific verdict or transformation must be reproducible by the native set even when hidden behind such an interface. Retain the [critical platform proofs](06-base-languages.md#removing-a-component) separately. These three inputs cannot qualify a restricted image or the full language.

**Exercise both trios independently.** Keep the exact [Core probe inputs](https://github.com/Mega-DOS/Core/blob/f9755de09f18655290646b8d1c50afc760c83ead/test/guest/probes/toolchain.py) as local source files, including the complete `program_main` wrappers and newlines. No Python is needed on the target. After reset exercise A alone, then build B with A and exercise B alone. Deny each test access to every other trio. The owner retains the pins on A outside B’s reach. Start each probe from source. Require all fourteen results from each trio.

- Compile, assemble, link and run ten C programs. Compare the full LP64 exit bits. Expect `remainder` all ones, `variable` 3, `precedence` 7, `conditional` 4294967295, `compare` 1, `widen` 4294967295, `control` 3, `nested` 3, `arguments` 240 and `promotions` 29.
- Assemble and inspect only. Expect `sete %al` followed by `retq` to give `0f 94 c0 c3` and `movzbq (%rbx), %rax` followed by `retq` to give `48 0f b6 03 c3`. Reject `sete %cl` and `sete %sil` with diagnostics and no usable object. Never execute these operand tests.

### Selecting a working toolset

Use the [first writable workspace](08-disk-and-recovery.md#d15--first-writable-workspace) for [Core #113](https://github.com/Mega-DOS/Core/issues/113). Keep the earlier host-transfer run as a separate control. Start with an identified, tested seed selection and its matching originals for deliberate recovery. Record its provenance. It cannot qualify as a self-built selection.

1. Build CC, AS, LD and every indispensable helper locally. For example, publish the assembler’s object to bounded scratch. Give the linker a pinned input and a private output stream. Transfer binary files in raw mode. Collect each [tool result](10-executive-and-dos.md#launching-a-tool), including the full exit or fault and [independent transfer outcomes](12-streams-and-pipes.md#independent-results). Require success from all stages, the output and any mandatory log. The monitor can still launch one tool directly. Only the owner can save the checked draft. An unfinished or unconfirmed product cannot feed a later stage.
2. Have the authorized build record each confirmation as it arrives. Save a protected [candidate list](../../GLOSSARY.md#objects-and-types) covering the exact tool, original source, header and instruction revisions and their roles, lengths and digests. Bind each product to its actual build, inputs and confirmed save. A captured confirmation survives expiry of that receipt for the trial. It cannot answer a later filesystem query. Listing creates no hold. Limit changes to the list and its evidence to the authorized build. Ordinary tools cannot supply confirmations or replace it. Track the list’s own save across reset and establish its publication before use. Missing proof stops the trial.
3. Reset. With fresh authority reopen the exact list and every member, verify contents and pin them through use and the selection decision. Stop on a different revision even if its bytes match. Stop if any member is unavailable. Use a fresh build directory. Exclude the seed binaries, old intermediates, generated products and prebuilt support from every trial binding, including recovery and helper paths. Start only from the checked images. Regenerate derived inputs, repeat the entire build and run an independent program with a known result. Trace what actually ran and compare both identities and behavior. Any fallback fails the trial.
4. Only after both independent tests and the complete comparison may the owner [select the tested revisions](08-disk-and-recovery.md#retaining-a-working-set) of A by a separately authorized save. B has its own identities. Never substitute them for the tested inputs. Failure or interruption before selection leaves the previous working set available. Report uncertain saves separately and recover deliberately.

**Moving forward.** Copy authorized sources, instructions and required products into the [developer system](https://github.com/Mega-DOS/Design/issues/12) through checked reads and fresh destination saves. Reopen and compare complete bytes, record new identities and verify the required inventory before releasing the source. Leave grants, receipt history, selection authority and scratch behind. Use [the same native checkpoint layout](08-disk-and-recovery.md#d16--native-developer-disk) in both stages. The loader never needs to mount the workspace. Keep retired tools inaccessible during P1.

## Building the first workstation

**[Prove the connection once](https://github.com/Mega-DOS/Design/issues/41).** Start with the successful Stage 0 replacements, the running bootstrap system, local sources and build instructions. From here through the first working Stage 1 boot, every required transformation must run on Mega-DOS. Day-to-day development can continue on the host for as long as that is more productive.

1. Inventory the inputs and actual programs used at every step. Build any necessary intermediate tools, runtime support, libraries, generators and checkers before relying on them. Add language support before compiling sources that require it. Avoid a circular dependency on a tool available only in the finished workstation.
2. Provide a small line editor in the spirit of EDLIN. The operator must be able to list, change and save source lines locally. The first toolchain self-build can precede the editor. The full-screen editor belongs to Stage 1.
3. Build the loader, HAL, microkernel, startup modules and remaining workstation inventory from source. Include the required stack checks and every step that constructs, places, verifies and selects the bootable image on the guest disk. Account for peak live RAM at each step. A host packaging script, prebuilt missing helper or hand-edited disk breaks the demonstration.
4. Exercise a deliberately bad boot under [the development policy](02-reference-machine.md#when-the-test-kernel-fails). Recover the working system after reset, use the last available diagnostic or known failing change, correct one source line, rebuild and boot the corrected candidate. Record the selected option, actual image identities and independent read. A successful `go` is useful while debugging.
5. Start the first developer DOS workstation from disk. Verify it can start the [N5 proof](#n5--proving-independence) with Stage 0 unavailable. That first workstation is the starting system. Both clean Stage 1 rebuilds still lie ahead.

This exercise proves capability. The first usable text editor, the first build of the workstation and the two later generations can be separate milestones.

**Developer disk (Q229–230).** Each immutable developer system snapshot includes the matching system sources and build instructions. Keep them with retained versions. Edit a working copy in a project, independently of system rollback. Supply the complete matching SDK through `DEVELOPER:` by default. A project can select another complete versioned SDK as an ordinary captured namespace binding. Keep tools, headers, generators, libraries and runtime support consistent within that selection. Never fill a missing component implicitly from another SDK. Record the binding for reproduction. Rebinding does not modify an existing job, confer installation rights, change mode or require another partition.

## N1 · A build on the workstation

The [02 reference machine](02-reference-machine.md#m3--physical-accounting) measures the entire workstation at **128 MiB of physical RAM**. Apply M2 separately to any other qualifying size. Run the native tools as user programs. Give the build a job with one [memory guarantee](01-jobs-and-memory.md#j5--admission-and-ordinary-allocation). Keep the editor outside that job. Follow [P1](02-reference-machine.md#p1--two-workloads-to-demonstrate) for the swap-free interactive build and the bounded offline rebuilds. Both workloads must finish when every increase and optional allocation is denied.

**Proposed first build.** Run one translation at a time. Give each process explicit grants for its inputs, outputs, diagnostics and any scratch space it needs. Grant launch and delegation separately under [04 A5](04-execution-abi.md#a5--program-launch). An input name in a build instruction confers no authority to open it. Explicit intermediate files on disk are permitted. Count their I/O buffers in RAM and report their disk space separately.

| Role | Work in the example |
| --- | --- |
| Build driver | Read plain-text build instructions, arrange grants and run the requested steps. Stop on failure. |
| C compiler | Translate the saved revision of `COPY.C` with the target headers. Emit `COPY.ASM` with the call information required by N3. |
| x86-64 assembler | Assemble the generated `COPY.ASM` and hand-written `READ.ASM` into `COPY.OBJ` and `READ.OBJ`, preserving each routine’s call information. |
| Librarian | Put `READ.OBJ` and other I/O routines into an indexed static `IO.LIB`. |
| Linker and native checks | Resolve `COPY.OBJ` against the selected members of `IO.LIB`. Check the linked program unit before publishing `COPY.EXE`. |
| Image tools | For a system build, prepare the disk loader and a bootable set of units on the developer installation. A command build needs no authority to alter boot state. |

## N2 · From source to a program unit

Follow [04 A1–A2](04-execution-abi.md#a1--calls-between-c-and-assembly). The single-target bootstrap uses little-endian x86-64, System V AMD64 calls, LP64, no red zone, relocatable COFF `.OBJ` files, indexed static `.LIB` archives and statically linked PE32+ `.EXE` units. Reject incompatible ABIs even when the machine tags match. Check the disk loader's firmware adapter and its native kernel transfer separately.

**Scope of the examples.** The [first tools](#local-replacement-inventory) may use direct objects containing code. Add archive selection and standalone data objects as the build needs them. Test each capability before claiming it. The layout, name and record limits below keep experimental ABI 0 small enough for sequential checks. They apply to this bootstrap exchange. The [long-term goal](04-execution-abi.md#a2--object-files-static-libraries-and-program-units) is full COFF and PE32+ compatibility.

**Assembly first.** Both the Stage 0 compiler and the [native C23 compiler](#n4--the-native-c23-compiler) must emit symbolic x86-64 assembly. The same assembler handles compiler output and hand-written sources. It owns instruction encoding, relocations and COFF emission.

```text
COPY.C    → compiler → COPY.ASM → assembler → COPY.OBJ ─┐
                                                        ├→ linker and checks → COPY.EXE
READ.ASM → assembler → READ.OBJ → librarian → IO.LIB ───┘
```

The compiler can exit after saving `COPY.ASM`. The assembler can then reuse the released memory within the same job. Give it the exact saved revision. Measure the peak memory at the handoff and the cost of writing, reading and parsing the text. Direct COFF output can be evaluated later against this baseline.

A build must work with [plain streams](08-disk-and-recovery.md#d2--what-the-bootstrap-must-understand), without a type registry, named streams or package services.

### Keeping link inputs stable

Give the linker one stable, exact-length, rereadable byte source per object and library. Use the same bytes and offsets in memory and files. Hold each input through validation, selection, layout and emission. Keep a memory buffer immutable or hold the [exact authorized file revision](../adr/0013-coherent-representations.md#what-an-edit-means). A pathname can change between passes. Stop on a short transfer, substitution, loss of the required revision or uncertainty about completion.

For a one-way source, obtain explicit authority and capacity for a complete intermediate copy before relying on rereads. Confirm its completion and identity. Charge its storage separately from the [archive workspace](#archive-workspace). A [live pipe](12-streams-and-pipes.md#live-pipes) supplies no hidden copy or replay.

**Test.** In the [676-byte library](#writing-and-checking-a-library) below, replace `READ.OBJ` with a version returning 43 instead of 42. Only archive byte 371 changes. Replace the file at its name after reading both indexes. Finish the link from the held revision and compare the executable with the one built from the original memory buffer. A new build explicitly selecting the replacement must see 43. Both indexes, all member names and the total length agree across the two revisions.

### Object contents

In the wider native profile, a direct object or archive member needs at least one nonempty payload section among `.text`, `.rdata`, `.data` and `.bss`. A lookup table can stand alone. Apply the same [ABI and role checks](04-execution-abi.md#identifying-a-native-binary) to data-only objects. Metadata alone cannot supply a payload. The final [program unit](04-execution-abi.md#loading-a-fixed-image) still requires initialized executable code and a valid entry point.

**Bootstrap implementation gap.** At Buildchain revision `ba4a1fb`, the ordinary [assembler](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/experiments/as/as.c) and [linker](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/experiments/ld/ld.c) require nonempty `.text` in every program object. The first tools may keep this narrower subset until their build needs data-only objects. Report that limit explicitly. Adding a dummy instruction cannot demonstrate support for a standalone table.

The same linker's `MDL0` stream frames two to four direct objects. Each needs the full 32-byte program record. Its legacy 16-byte marker works only for the raw single-object seed path. Keep this transport framing out of `.OBJ` and `.LIB` files.

**Stage 0 object layout.** Walk each object from its first byte, even inside a library. Require contiguous spans in the following order. Check each count and span against the remaining bytes before advancing. Reject overlaps, gaps and trailers. Leave other valid COFF layouts to the [future compatibility work](#reproducible-output).

1. Start with a 20-byte AMD64 COFF header. Set the timestamp, optional header size and characteristics to zero. Follow it with one 40-byte header per section.
2. List nonempty payload sections once each in `.text`, `.rdata`, `.data`, `.bss` order, then the applicable link-only sections, ending with one [`.mdabi`](04-execution-abi.md#identifying-a-native-binary). Write all section contents in that order. For `.bss` put the extent in the size field, set its file offset to zero and write no contents.
3. Write the [relocation tables](#amd64-link-time-relocations) in section order, ten bytes per record. Omit empty tables and set their offsets to zero. Use the section header to identify the section even when the first contribution is data.
4. Write the [symbol records and string table](#stage-0-coff-symbols) through the exact end of the object.

Use little-endian fields and zero unused fields. Use COFF section characteristics `0x60300020` for `.text`, `0x40400040` for `.rdata`, `0xC0400040` for `.data` and `0xC0400080` for `.bss`. These encode the contribution alignments used for [placement](#reproducible-output). Omit the object alignment bits in PE section headers. Give `.mdabi` characteristics `0x00100800`, no symbols defined in it and no relocations. Use section-relative offsets for sites and object-relative file offsets for tables and contents.

For the 275-byte `COPY.OBJ`, three section headers end at byte offset 140. Put 11 code bytes at 140, eight read-only bytes at 151 and the 32-byte ABI declaration at 159. The two relocation records start at 191 and 201, the two symbols at 211 and the string table at 247. Moving the first relocation directly after the code and updating all offsets lets LLVM 23.1.8 report the same symbols and fields. A Stage 0 link must diagnose that unsupported layout.

### Ordinary program stack requests

In the Stage 0 ordinary program profile, allow one optional `.mdstack` immediately before `.mdabi` in each object. Use characteristics `0x00100800`, no symbols or relocations in the section and one little-endian unsigned 64-bit count of usable bytes. Accept whole 4 KiB pages from 4 KiB through 256 KiB. An explicit zero is invalid. Consume the section at link time.

After selection, require every explicit request from direct objects and selected members to agree. Record the contributors and amounts in the link map. If all omit the request, use 16 KiB. Write the result to both [initial stack fields](04-execution-abi.md#initial-stack-size). A [restricted build](#explicit-stack-budgets) still needs its own explicit budgets and proofs. The ordinary default cannot satisfy them.

For example, if `COPY.OBJ` omits its request and `IO.LIB(READ.OBJ)` asks for 256 KiB, emit 262,144 in both fields. Ignore a different request in an unselected member. If the caller explicitly asks for 16 KiB, report both conflicting inputs and sizes and preserve the previous executable. Reversing the arguments cannot change the decision.

### Stage 0 COFF symbols

Use 18-byte symbol records. The first eight bytes hold the name or its reference. At offsets 8, 12 and 14 put the 32-bit value, 16-bit section number and 16-bit type. Bytes 16 and 17 give the storage class and auxiliary record count. Require type and auxiliary count zero. Diagnose unsupported forms before interpreting their extra rows as symbols.

| Symbol | Storage class | Section and value |
| --- | --- | --- |
| External definition | 2 | One-based payload section number and byte offset strictly within its extent |
| Static definition | 3 | Same bounds, visible only inside this object |
| Undefined external | 2 | Section zero and value zero |

Use distinct, case-sensitive ASCII symbol names matching `[A-Za-z_.][A-Za-z_.0-9]*`, 1–127 bytes each. Never truncate. This limit applies to bootstrap COFF symbols. Archive member names have their own encoding. Broader symbol support belongs to the [future Buildchain work](#reproducible-output).

Store names of up to eight bytes inline, filling unused bytes with zeros. For longer names write four zero bytes and a little-endian 32-bit byte offset into this object's string table. The table immediately follows the symbol records. Its first four bytes hold its total length including that field, even when the length is just four. Pack the longer names in symbol order, each followed by one NUL. Check each offset against the next unused position and require the last byte of the table to end the object. Reject gaps, aliases, missing terminators, trailing strings and duplicate names within an object.

Resolve each relocation's zero-based symbol index in the object that owns it. In the two-symbol `COPY.OBJ` example, row 0 defines `program_main` and row 1 names the undefined `read_block`. Both the call and the stored pointer refer to row 1. In `IO.LIB(READ.OBJ)`, row 0 defines `read_block`. Bind the external by name. Archiving the member preserves its own numbering.

The caller's 28-byte string table starts with `1C 00 00 00`. The two names begin at offsets 4 and 17. The provider's 15-byte table starts with `0F 00 00 00` and places `read_block` at offset 4. Change the caller's second offset to 18 to exercise a refusal even though a reader can still find a NUL.

### AMD64 link-time relocations

Support two [AMD64 COFF relocation types](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#x64-processors) initially. Each record gives a 32-bit offset in the section, a 32-bit symbol index and a 16-bit type. `S` is the resolved symbol’s virtual address, `P` is the virtual address of the field to patch and `A` is the signed little-endian addend already in that field. Use mathematical integers for the calculation, implemented with enough precision or equivalent checked operations.

| Type | Site and calculation | Accepted result |
| --- | --- | --- |
| `REL32` (`0x0004`) | Four-byte displacement in `.text` for a relative call, jump or reference. Write `S + A − (P + 4)`. | −2³¹ through 2³¹ − 1 |
| `ADDR64` (`0x0001`) | Eight-byte pointer in initialized `.data` or `.rdata`. Write `S + A`. | 0 through 2⁶⁴ − 1 |

In each input section, require relocation records in ascending order of site. Each field must fit entirely in initialized bytes and start at or beyond the end of the previous field. This lets a reader check the sites in one pass. Adjacent fields are valid. A field can be unaligned where the relocation permits it. Reject a reversed pair even when the fields are disjoint. For example, two `ADDR64` fields in 16 bytes fit at offsets 0 and 8. At 0 and 4 the first patch could overwrite half the second addend.

Check the section, entire patch range, symbol index and definition before use. Reject unsupported fix-ups, overflow and truncation before publication. Report the symbol, object, archive member if applicable, section and site, required range and offending value when known. These are link-time checks. The [fixed native images](04-execution-abi.md#loading-a-fixed-image) need no load-time rebasing. Check [EFI base relocations](04-execution-abi.md#efi-base-relocations) separately.

For example, with `P = 0x1001` and `S = 0x1100` a zero-addend `REL32` writes `fb 00 00 00`. The reference is measured from `0x1005`. A one-byte immediate after the displacement can use `A = −1`. An `ADDR64` referring to `0x40002000` with addend 8 writes `08 20 00 40 00 00 00 00`. Test both endpoints and one beyond each for both types.

### Writing and checking a library

Use less than 4 GiB and at most 65,535 object members per ordinary `.LIB`. Diagnose either limit and suggest splitting the library. Give each object a unique, case-sensitive member name. Permit explicit renaming on insertion and exclude incidental host paths. Preserve the object bytes, including the ABI and any restricted-build evidence. A member name identifies the object even when several members define the same symbol.

Emit **both** standard COFF archive indexes. Both have the name `/`. Derive both from the complete list of external definitions. Retain every candidate, including equal names in different members.

| Index | Serialized payload in order |
| --- | --- |
| [First linker member](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#first-linker-member) | Big-endian `u32` symbol count, one big-endian `u32` member-header offset per symbol in ascending offset order, then the corresponding NUL-terminated names. |
| [Second linker member](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#second-linker-member) | Little-endian `u32` member count, ascending `u32` member-header offsets, `u32` symbol count, one 1-based `u16` member index per symbol, then the NUL-terminated names in lexical order. All integers here are little-endian. |

**Canonical writer.** Start with `21 3C 61 72 63 68 3E 0A`, then the two indexes, the long-name table if needed and the objects. Sort objects by complete member name, comparing unsigned bytes with a shorter prefix first. Break ties within an offset in the first index by symbol name and within a symbol name in the second by member ordinal. Readers must also accept other valid object orders and other orders among equal keys in the indexes.

Use 60-byte headers. In the examples the name, date, owner, group, mode and decimal payload length occupy 16, 12, 6, 6, 8 and 10 ASCII bytes, left justified with space fill. End with `60 0A`. Use zero date, owner and group, mode `644` for objects and `0` for indexes. Leave those four metadata fields blank for the long-name table. Never copy host metadata.

For names of up to 15 bytes append `/` in the name field. Store longer names in member order as complete NUL-terminated strings in one `//` member. Put `/` and the decimal byte offset from its payload start in the object's name field. For example, `IO_BACKEND_FAST_READ.OBJ` and `IO_BACKEND_FAST_WRITE.OBJ` use `/0` and `/25`. Never truncate. Check the full resolved names for duplicates. Reject missing terminators and offsets outside the table, inside a string or into padding.

Declare the exact payload size. Follow each odd payload with one LF byte outside that size. Readers also accept the LLVM 23.1.8 form for an odd logical payload in a special member. It counts one final NUL in either index or one final LF in `//` as part of the declared size. First account for the complete names and their terminators. Accept no wrong or extra padding.

**Byte example.** Index `read_block` in the 173-byte `READ.OBJ` and `write_block` in the 174-byte `WRITE.OBJ`. The indexes at 8 and 104 contain 35 and 43 bytes respectively. The second uses ordinals 1 and 2. At offset 208 write the first object header, at 268 its payload, at 441 the LF and at 442 the second object header. Its payload ends at EOF, offset 676. Using the two long names above adds 112 bytes including a 51-byte table and its padding. The objects' headers then start at 320 and 554.

Check every count, offset, member boundary, name, terminator and index before use. Compare the full sets of (symbol, defining member) pairs, including multiplicity, against **each other and the actual member definitions**. Reject concealed, invented or misdirected definitions even if the indexes agree. Use the second index for normal lookup. The [two-provider experiment](../../research/abi-probes.md#two-indexes-and-one-ambiguous-symbol) shows why choosing the first match is unsafe for this contract.

### Archive workspace

Use one 24 KiB reference workspace for archive validation and selection across the entire link. Allow two 4 KiB input windows, 8 KiB for selected-member bits, a 4 KiB scratch I/O window and 4 KiB for cursors and control state. Count one bit per object member across all libraries. The first 65,536 bits fit in RAM. Reserve separately charged scratch for the remaining bits, rounding up to bytes with checked arithmetic. For example, one library of 65,535 objects and one of two need one extra byte. Account for actual backing and allocation rounding. Charge ordinary linker storage, stack, inputs, intermediate copies and output separately.

Allow bounded repeated scans and charged scratch storage. For example, walk the member headers, inspect one object’s symbols at a time and compare the counts of each pair in the other representations in both directions. An optional validated index cache must refer to the exact archive revision. If stale, revalidate. Running out of workspace fails the link before publication. Scanning the directory does not select any member.

### Selecting objects and library members

1. Choose the output machine, ABI, role and permitted features before resolving symbols. A cross-build uses the requested target even when the tools run on another CPU. Check every direct object against [04 A2](04-execution-abi.md#identifying-a-native-binary).
2. Include the explicitly supplied objects. Start demands with the entry point, explicitly required symbols and external references from actual code or data relocations in included objects. An unused declaration or a diagnostic record alone never extracts a member. Reject competing strong definitions among included inputs.
3. A unique direct definition satisfies a demand first. For every other demanded name examine **all** eligible definitions across all supplied libraries, even if an earlier extraction happened to supply it. Filter by target before choosing. Reject no match or competing equally eligible strong definitions. Never break ties by traversal order.
4. Recheck the selected member against the index and admit the **whole object** once. Add its relocation demands to the work still to do. Repeat across all libraries until no new demand or member remains. A dependency can return to a library already searched. This procedure terminates because each member can enter only once and each has finite references.
5. Check all included definitions for collisions, including incidental ones. Only selected members contribute code, relocations, feature requirements and call evidence. Report the target, symbol and contributing objects or members in the link map. Apply N3 before publication. A missing proof target can still fail a restricted link without selecting more code. Keep the last working output on failure.

**What to validate.** Check the archive structure, symbol information and both indexes for every member. For every candidate for an outstanding demand, establish its machine, ABI, role and feature eligibility. A malformed candidate declaration blocks resolution even when another provider looks usable. Exclude a demonstrably ineligible candidate. Validate the complete contents, relocation sites and applicable assurance evidence of each selected member.

For example, let `READ.OBJ` and `OTHER.OBJ` both define `read_block`. A truncated ABI declaration in `OTHER.OBJ` prevents choosing `READ.OBJ`. A valid driver-only declaration excludes `OTHER.OBJ` from the ordinary program link. An unsupported relocation in unrelated `WRITE.OBJ` matters only if that member enters the link.

**Why test equal names?** With both eligible, put `OTHER.OBJ` returning 43 first and `READ.OBJ` returning 42 second. In a host comparison with LLD 23.1.8, reversing just the two equal-name ordinals in the second index changed the linked routine from 43 to 42. The native link must diagnose ambiguity in both orders. This difference concerns provider selection. Both orders are readable COFF.

**Incidental definition.** `COPY.OBJ` needs both `read_block` and `checksum`. `IO.LIB(BLOCK.OBJ)` provides both. `FAST.LIB(SUM.OBJ)` also provides `checksum`. Selecting `BLOCK.OBJ` first cannot hide the ambiguity. Fail with both providers in every ordering. If the only demand is `read_block` and nothing else needs `checksum`, `SUM.OBJ` stays unselected. If a direct object defines `checksum` and `BLOCK.OBJ` must still be included, their two strong definitions collide.

**Test.** Give `IO.LIB` two definitions of `read_block`, one for each CPU. Reverse member order and repeat each target link. Either the reader reports its unsupported archive format or both orders select the same correct member. Add a second equally eligible strong definition for one target. Only that target’s link must fail in a reader supporting mixed archives. The [host trial](../../research/abi-probes.md#two-definitions-in-one-archive) illustrates why an ordinary symbol index alone is insufficient. A later [universal library](../future-goals.md#universal-binaries) chooses a whole single-target archive first.

### Reproducible output

Require byte-identical output for the same inputs, toolchain and configuration, including builds on another host or date. Permuting direct objects or libraries must leave the executable identical. Use canonical placement, stable ordering and zero timestamps by default. Keep host paths and incidental machine identity out of the result. Store provenance separately. Require explicit placement instructions for a layout constraint. Do not use command-line order as a layout instruction.

**Default placement.** After resolution, order direct objects and selected archive members together by ascending object length. Break ties by comparing the complete object bytes as unsigned octets in file order. Identical objects are interchangeable for placement. Exclude archive headers, member names, paths and extraction order from the comparison. Within each output section place the contributions in this order, aligning code to four bytes and other payloads to eight. Fill alignment gaps with zero bytes.

In the [Wayfinder #23](https://github.com/Mega-DOS/Design/issues/23) example the 173-byte provider precedes the 275-byte caller. After the 12-byte program entry prefix, `read_block` starts at `0x4000100C` and `program_main` at `0x40001014`. The call field at `0x40001019` takes −17 (`EF FF FF FF`). The pointer at `0x40002000` takes `0C 10 00 40 00 00 00 00`. Supplying the same provider directly must reproduce the executable.

Keep weak definitions, COMDAT, import libraries and finer-grained dead-code removal outside the first subset.

**Beyond the bootstrap.** Keep deterministic writers while widening readers to handle other valid layouts, symbol types and names, auxiliary records and disjoint relocations in arbitrary order. Test exchange in both directions with independent tools. Preserve the [native ABI checks](04-execution-abi.md#identifying-a-native-binary) and [restricted build evidence](#n3--what-must-pass-before-publication).

### Link diagnostics

Compare the failure category and the facts a tool can establish. Human-readable wording may vary. Identify the input and, where applicable, the archive member. Give a record offset or input position when a name cannot be read safely. Distinguish malformed input from a well-formed feature outside the supported profile.

| Failure | Facts to report when known |
| --- | --- |
| Malformed record or unsupported feature | Record or site, field and offending value or extent |
| Incompatible target | Expected machine, ABI, role or features and the declaration that disagrees |
| Unresolved symbol | Target, symbol and demanding input, including the reference site if present |
| Ambiguous or duplicate definition | Target, symbol and competing providers |
| Conflicting stack requests | Both contributors and their requested byte counts |
| Relocation overflow | Object, section, site, symbol, required range and calculated value |
| Insufficient workspace | Operation, amount needed and amount available |

For example, an ambiguous definition of `read_block` for an AMD64 ABI 0 program names both `IO.LIB(READ.OBJ)` and `IO.LIB(OTHER.OBJ)`. A stack conflict between `COPY.OBJ` requesting 16,384 bytes and `IO.LIB(READ.OBJ)` requesting 262,144 bytes gives both sizes even if the inputs change places. The bootstrap direct linker currently reports only one input position for this conflict.

**Prerequisites first.** Report the first failure that blocks a required check. Validate each included object's structure, target declaration and relocation records before resolving its references. Do the same when admitting a [selected member](#selecting-objects-and-library-members). A tool may give further diagnostics supported by validated facts. It need not collect every error or impose a global order on unrelated failures.

**Test.** In the 275-byte `COPY.OBJ`, change byte 209 from `01` to `02` and withhold the provider of `read_block`. Diagnose the unsupported `ADDR32` at `.rdata+0` first. Restoring the provider alone leaves that failure. Restoring only the relocation exposes the unresolved reference at `.text+5`. Restoring both must reproduce the original executable. Repeat in both input orders.

Keep [diagnostic loss observable separately](12-streams-and-pipes.md#independent-results). A short log cannot turn a failed link into a usable artifact.

### Independent binary exchange

For profile conformance, repeat the exchange with exact-length memory buffers and with saved, reopened files. Use the [same input revisions](#keeping-link-inputs-stable) and compare the resulting bytes. Test direct objects for the bootstrap tools. For the archive profile, give the linker `COPY.OBJ` and `IO.LIB` themselves. Supplying an extracted `READ.OBJ` proves only the direct link.

1. **Inspect the link independently.** Starting with the target and original inputs, establish the expected providers, included members, placement, ABI, stack fields and relocated values. Compare them with the link map and actual image bytes. A check that trusts the linker's own selection or address calculations can repeat its mistakes.
2. **Validate the standalone program unit.** Withhold all objects, libraries and the link map. Give the [loader](04-execution-abi.md#loading-a-fixed-image) only the complete executable and its normal launch context. Check the entry, section bounds and permissions, identity and stack under both forms of exchange. The runtime loader need not reconstruct the link.

**Test.** In the [placement example](#reproducible-output), both the call and the pointer must reach `read_block` at `0x4000100C`. Change the pointer's low byte at file offset 1,536 from `0C` to `14`. The call still reaches `read_block` but the pointer now names `program_main`. The independent inspection must fail even if the loader accepts the image. A host reader test alone cannot establish guest execution.

**Host fixture.** From Design run [`python3 -B scripts/probe-binary-profile.py`](../../scripts/probe-binary-profile.py) with `llvm-ar` and `llvm-readobj` available. Pass a new directory name to keep the bytes. The probe checks the example indexes, member extraction, relocation names and final targets. It creates inputs for testing each tool separately. It never runs the executable.

| Substitute | Expected observation |
| --- | --- |
| `REVERSE.LIB` for `IO.LIB` | Same provider, call, pointer and executable bytes |
| `ABI.OBJ` or `KIND.OBJ` for `COPY.OBJ` | Reject the different ABI generation or unsupported relocation respectively |
| `RANGE.OBJ` or `UNDER.OBJ` | Reject `REL32` result −2,147,483,665 or `ADDR64` result −1 before narrowing |
| `PAD.LIB` or `INDEX.LIB` | Reject the bad pad byte or the second index directing `read_block` to `WRITE.OBJ` |
| `STACK.EXE` or `WRONG.EXE` | Loader rejects unequal stack fields in the first. Link inspection detects the wrong pointer in the second. |

### Adding a language feature

**[Wayfinder #35](https://github.com/Mega-DOS/Design/issues/35).** Install support before depending on it. Keep the last working tools and the sources they can translate together until the replacements pass. Record which compiler, headers, helpers and generated files each step actually used.

| Step | Example with a fixed underlying enum type |
| --- | --- |
| Establish the gap | The installed compiler cannot parse `enum opcode : uint8_t`. Save the failing probe separately. Its own parser still builds. |
| Build support | Write the parser, type checks and emitter changes in the C subset already accepted. Build a candidate with the installed tools. Keep new syntax out of shared headers used in that build. |
| Test the candidate | Compile and run a program that stores and reads the value 255. Require a diagnostic for an enumerator of 256. Exercise the [other target checks](06-base-languages.md#c7--enforcement-and-compiler-selection) again. |
| Adopt the feature | Only now use the new declaration in the parser. Build that version with the candidate, then have the replacement rebuild it in a clean work area and repeat the probes. |
| Recover | In a separate run fail the diagnostic test or interrupt replacement. Use the retained tools and matching sources to correct the change locally. Do not require the old compiler to parse the new declaration. |

**Example transition to an Objective-C service.** Start with a C client and [generated C bindings](#generating-service-interfaces).

1. Build the interface compiler, translator or integrated front end, runtime and ARC support from sources the working tools can handle. Apply the same upgrade rule to prerequisites of the runtime itself.
2. Generate the protocol and proxy from IDL. Translate the original service and link all required support. Regenerate final bindings with each generation’s own tools.
3. Run the C client against the service. Fail construction after one strong reference is acquired. Verify cleanup releases it exactly once without publishing a draft. For a critical service withhold an implicit release target and require the link to fail.

### Generating service interfaces

Use an interface compiler to translate the [interface definition language (IDL)](10-executive-and-dos.md#interface-definition-language) into ordinary source. A C-only build can generate just the C headers, client routines and service dispatch it needs. Generate Objective-C protocols and proxy methods for clients that use them. Apply the target’s usual checks to every generated call under N3. The proposed tool can run as a separate step before compilation, releasing its memory before the language compiler starts.

Generate shared read-only descriptors and a dispatcher accepting only documented IDL operations. Assign each interface version and optional bit a stable meaning under its [descriptor](10-executive-and-dos.md#local-interface-discovery) across independent builds. Require an unambiguous mapping from each wire operation to its declaring interface version. Reject conflicting assignments or a view that cannot fit the selected ABI. Private implementation methods have no wire entry.

When a required component uses generated bindings, both offline generations must regenerate them from the IDL and rebuild the interface compiler locally. An installed interface compiler may create temporary bindings from the original IDL to build its successor. Use the successor to regenerate the final bindings. Include the generator, its inputs and any helper libraries in N5. A C client must be able to build without compiling a proxy or linking an Objective-C runtime.

### When a service needs Objective-C23

**Stage 1 language test.** Both offline generations must reproduce [Objective-C23](06-base-languages.md#objective-c23-in-the-executive) translation, ARC support and the runtime, even on an all-C Executive. With each generation's own tools, translate an original Objective-C23 program locally, link it and run it on the rebuilt system (09-P). Translate every required service from its original source as well. Supplying pretranslated C from a host fails the independence test.

Use an integrated front end or a native Objective-C23-to-C23 translator before the C compiler. Both paths must implement ARC ownership conventions, including cleanup on error, and emit x86-64 assembly. Count translation, intermediate files, runtime libraries and metadata generation. The [paired ZIP implementations](10-executive-and-dos.md#a-read-only-zip-directory) measure the cost of choosing Objective-C23 for a service. Keep that optional provider out of the base build's dependencies.

**Dispatch experiment without ARC.** Compile [a local Readable protocol call](../../scripts/probe-readable.m) with no framework headers.

```sh
clang --target=aarch64-none-elf -mcpu=cortex-a53 -ffreestanding -Oz -x objective-c -std=c23 -fobjc-runtime=gcc -S scripts/probe-readable.m -o -
```

Apple Clang 21.0.0 emitted a call to `objc_msg_lookup`, an indirect tail branch to the implementation and a registration routine referencing `__objc_exec_class`. This legacy GNU mode cannot compile ARC. The [ownership experiments](../../research/objc-runtime.md#what-arc-adds) use an ARC-capable ABI. The probe stops at assembly. It does not link a runtime, select the Mega-DOS ABI or establish the total memory cost.

## N3 · What must pass before publication

Check the [requested roles and assurance requirements](06-base-languages.md#checking-an-objects-roles) independently. Apply [14 Architecture and effects](14-architecture-and-effects.md) to the selected components. Keep the checks and their explanations available to both toolchain builds.

**Restricted input provenance (Q158–Q159).** Trust the identified compiler or translator for source facts that can disappear. Two bodies ending in the same `ret` can have different recursion obligations. Independently check machine facts against instructions and final placement. A role bit, a label claiming a bound or a digest supplied by the same unchecked object cannot prove those facts.

For bootstrap development, retain a separate trusted local build record linking the original sources and included files, configuration, roles, ABI, tool identities and options, generated assembly, verified declarations, locations and transformations to the complete object bytes, including [call records](#bootstrap-call-records). Cover handwritten assembly and selected archive members. Permit reuse across builds and resets only after verifying the whole association against the exact inputs. Rebuild from trusted sources if it breaks, or refuse. Always verify the new link. Keep clean reproduction tests independent of earlier records and intermediates.

This assumes a trusted local build environment. The records support development and continuous integration. They neither authenticate running code nor require signing, a runtime verifier or permanent record storage in future systems.

Select the checks by the target’s role under [06 C1](06-base-languages.md#c1--what-the-bootstrap-must-build). Every build checks the target ABI, input formats and symbol resolution. A failed build before publication preserves the last working output. A lost publication reply leaves the outcome uncertain. The remaining call-graph and stack-proof requirements in N3 apply to **restricted builds**.

For a restricted target, include imported code, runtime helpers and selected library members. An ordinary object lacking the required evidence cannot satisfy a restricted link. Rebuild it under the correct profile or fail. Record possible source calls before optimization can erase them. Include generated calls, every possible indirect target and assembly transfers back into C.

**Language-independent checking (Q161).** Use a common representation for all restricted inputs. The language tools describe source calls and implicit operations, the assembler checks transfers and frames and the verifier checks the whole selection. Keep language semantics with the producer. A translation to C must retain the original sites and possible targets.

For a selected critical Objective-C service, preserve the possible destinations of each send through translation, along with the source location. For the probe above, accounting for the lookup routine alone misses the actual method. Include registration, lookup, target implementations, runtime helpers and cleanup. Trace each generated release through possible last-reference paths, including destruction of strong fields. A loop that calls a helper which re-enters the same destruction routine still fails C6. Reject missing evidence or any runtime change that invalidates the proof. Unselected services still need valid ABI, memory and grant checks.

### Which calls survive selection

**Use two passes (Q150–Q152, Q163).** Freeze the [N2 selection](#selecting-objects-and-library-members), including actual code and data relocations. A bare declaration contributes no call. A diagnostic edge never extracts a member. Then inspect all routines of the selected objects, including local definitions with no surviving code. Resolve each reference within its originating object before joining external names. Keep the original caller, call site and possible targets through inlining and other transformations.

| What remains of a source call | Recursion check | Stack calculation |
| --- | --- | --- |
| Call removed, target still selected | Keep the edge | Charge only surviving operations |
| Inlined implementation | Keep the dependency, including calls inside it | Include its actual costs in the caller |
| Call removed, target proved outside the selected program | Record why it was excluded | No charge |
| Missing required target or incomplete evidence | Refuse | No usable result |

To exclude a call, identify its source, prove its elimination and bind the target to a definition outside the selection. Check that the program neither selects the definition nor incorporates its body. If this cannot be established, diagnose the missing evidence. Never infer erasure from the absence of a relocation. Check all generated and surviving targets independently, including indirect tables, code supplied by libraries and helpers with no source call.

**Example.** In a restricted variant of `COPY.OBJ`, erase the call from `program_main` to `read_block`. If the stored pointer is also eliminated and no other demand selects `IO.LIB(READ.OBJ)`, a proved exclusion leaves the member out. Keep the `ADDR64` pointer alone and the member is selected. Now a reverse call from `read_block` to `program_main` fails C6, even if introduced only by the compiler. Removing the reverse call from the emitted code cannot cure a reverse source edge.

### Proposed assembler directives and COFF records

The compiler records calls before optimization and writes them as assembler directives alongside the generated code. Here the directive describes a possible source call. In this earlier AArch64 example only `bl` emits a branch. Repeat the check for x86-64 `call` instructions and tail jumps. The directive still matters if the optimizer inlines the call.

```asm
        .md.calls copy, read_block
copy:
        stp x29, x30, [sp, #-16]!
        mov x29, sp
        bl  read_block
        ldp x29, x30, [sp], #16
        ret
```

1. **Compiler.** Describe each routine, including leaves with no outgoing calls. Record each direct source call and all allowed targets of each indirect call site. Keep source locations for diagnostics. Account separately for calls introduced during code generation.
2. **Assembler.** Check actual direct calls and tail transfers against declared targets. Require an explicit target set for every indirect call site. Distinguish local branches and ordinary returns from calls. Hand-written routines supply the declarations, stack costs and interface information required by [06 C6](06-base-languages.md#c6--recursion-and-assembly). The assembler can check visible transfers but cannot reconstruct source calls erased by optimization.
3. **Object and archive.** Encode the declarations as versioned data in a dedicated `.mdcall` section of each restricted `.OBJ`. Use object-local COFF symbol indexes for emitted symbols and local identifiers for functions optimized away. Mark the section `IMAGE_SCN_LNK_INFO` and `IMAGE_SCN_LNK_REMOVE`. Keep it separate from [COFF `.drectve` linker options](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#the-drectve-section-object-only). The librarian preserves each object’s records and symbol numbering together.
4. **Linker.** Select archive members by the program’s link requirements. Resolve each index in its own object before joining calls across definitions. A diagnostic record alone must never pull another member into the program. Reject missing, malformed or unsupported records, unresolved required targets and cycles before publication. Omit `.mdcall` from the executable.

### Bootstrap call records

**Native tools (Q157).** For a restricted build use one discardable `.mdcall` section per object, including a header for a data-only contribution. This is a bootstrap tool format. No change to ABI 0, ordinary objects, PE fields or loader behavior follows. Follow [N2](#object-contents) and put `.mdcall` after payloads, immediately before `.mdabi`. Use [explicit budgets](#explicit-stack-budgets) for restricted builds. Reserve `.mdstack` for ordinary objects. Set characteristics `0x00100A00` (byte alignment, link information and removal), with no definitions in this section and no relocations of its own.

For the first exchange use little-endian integers. A 16-byte header contains magic `4D 44 43 00`, version 1 and row size 32 (two u16s), then row count and total bytes including the header (two u32s). Require exactly `16 + 32 × count` bytes. Each row contains six u32s in order, `kind, owner, site, target, detail, origin`, then one u64 byte count. Zero all unused fields.

- A routine reference in `owner` or `target` is the object’s zero-based COFF symbol index plus one. Reserve zero for absence. Encode only symbol indexes whose increment fits 31 bits. With bit 31 set, the low 31 bits instead identify a nonzero object-local routine ID from the checked translation, including a definition optimized away or a reference with no surviving symbol. Preserve the mapping to original identities and any external binding. Never equate local numbers from different objects.
- `origin` is a nonzero reference into the retained build record for the object. Resolve it to the source location or generating operation, including the original site behind a generated call. Site numbers for logical calls are nonzero and local to the owner. Machine offsets are zero-based bytes in the object’s `.text`. Record one target per alternative at a site. Require consistent descriptions and a verified complete set.
- Independently match the definitions, sites and contracts to the translation, selected symbols and actual instructions. Reject duplicate or contradictory facts, overlapping bodies, unclassified executable bytes, broken references, unknown kinds or versions, missing sections and size errors before use. Verify padding separately and exclude every transfer into it. A leaf has a definition with no outgoing calls. Missing evidence never declares a leaf.

| Kind | Owner and site | Target and detail | Bytes |
| --- | --- | --- | ---: |
| 1 · Definition | Routine and start offset | Zero and emitted length. For a source-only routine use its local ID and zero offset and length | Own peak, zero for source only |
| 2 · Source, 3 · erased source, 4 · generated | Caller and logical site | Callee and target-set ID, zero ID for direct. Kind 3 needs an elimination witness and still follows [selection](#which-calls-survive-selection) | 0 |
| 5 · Machine call, 6 · tail transfer | Caller and instruction offset | Callee and target-set ID as above | Upper bound held on this stack at transfer |
| 7 · Special transfer | Routine and instruction offset | Local target reference if applicable, otherwise zero. Nonzero contract ID for entry, return, platform call, switch or terminal exit | Upper bound held on the outgoing stack |

Resolve target-set and contract IDs in the same checked build record. Match logical sites to their emitted sites or transformations through the recorded origins. Ordinary returns and local branches are verified from code. They need no call row. Record a special return under kind 7 when its entry contract changes the ordinary rules. Keep the selection, entry inventory, platform conditions, relocation evidence and final verification report alongside the build. The exact assembler directive spelling remains local to the tools.

**Byte example.** Extend the ordinary N2 example with restricted evidence. Within each object let origin 1 denote its definition. In the caller let origin 2 denote logical call 1 and its emitted instruction.

The caller adds three rows (definition, source, machine call) and a header, 112 bytes. Its section header adds 40 more, taking the object from 275 to 427 bytes. With a saved frame pointer and the pushed return address, the call row is `5, 1, 4, 2, 0, 2, 16`. The leaf adds 48 bytes plus 40, taking `READ.OBJ` from 173 to 261 bytes. With only that member and both indexes, the library occupies 496 bytes. The two objects together cost 240 extra bytes, including both section headers.

The generated entry stub separately pushes eight bytes, giving a 24-byte synchronous peak through the leaf. This illustrates the call chain alone. A complete build still needs the other entry, exit and interruption checks.

**Host experiment.** Apple Clang 21.0.0 assembled two ARM64 COFF objects with `.section .mdcall,"in"` and two [LLVM `.symidx` directives](https://github.com/llvm/llvm-project/blob/main/llvm/lib/MC/MCParser/COFFAsmParser.cpp). The same index pair, 8 and 9, meant `copy → read_block` in one object and `read_block → copy` in the other. A test archive preserved the second object byte for byte. Its synthetic reverse edge survived even though the routine contained only `ret` and no code relocation. This tests the COFF container. The Mega-DOS directives and linker checks remain to be implemented.

### Source checks and publication

**Why final instructions alone are insufficient.** This ordinary C23 function deliberately violates [06 C6](06-base-languages.md#c6--recursion-and-assembly).

```c
unsigned sum_bytes(const unsigned char *p, unsigned n, unsigned total)
{
    if (n == 0)
        return total;
    return sum_bytes(p + 1, n - 1, total + *p);
}
```

Apple Clang 21.0.0 targeting `aarch64-none-elf` with `-mcpu=cortex-a53 -ffreestanding -std=c23 -S` emitted `bl sum_bytes` at `-O0`. At `-Oz` it emitted a loop with no call. A restricted build must diagnose `sum_bytes → sum_bytes` in either case. A compiler can reject this local cycle immediately. Calls across objects need information that survives until the linker selects the definitions.

**Publication gate (Q160, Q166).** The linker can check directly or leave a private draft for a separate mandatory verifier. Pin the exact candidate, selection, link map, evidence, budgets and platform contracts for that attempt. Tie the successful verdict to all of them. Require that result before making a restricted output usable, including through a monitor buffer. A stale verdict, changed input, unavailable checker, cancellation or incomplete result prevents publication. Preserve the last working output and its matching evidence.

Reuse verified machine facts only across checked transformations. Independently match each selected byte range to its final location and permissions. Check unchanged bytes, relocation sites, addends, target identities, ranges and computed values. For example, decode the final `REL32` from the next instruction and require the verified `read_block` entry. Reaching a cheaper but different callee is still wrong. Recheck rewritten instructions, new helpers, stubs and veneers as fresh code. For code generated at link time supply the same facts in the link record, including its origin, targets and frame. Repeat the complete cycle, entry and bound checks on the resulting program.

**Publication rule.** Write the candidate into a private draft under [08 D12](08-disk-and-recovery.md#d12--atomic-saves-by-default). Check the same inputs used to produce it. Request publication only after all required steps succeed. On a build error, exhaustion or cancellation before publication, abort the draft. Explicit close requests a save, so an error path must never close an unfinished draft as if it succeeded. If cancellation races a commit, reconcile the outcome under D12. A single atomic file save cannot publish a whole bootable system.

**Volatile output.** A complete monitor buffer or [published RAM revision](11-datasets.md#publication-and-service-restart) may feed the next in-memory step. Report that it is volatile. Withhold success for any step that requires survival across reset until its storage contract is met.

**Prove preservation.** Start with a working `COPY.EXE` returning 42. Build the [replacement returning 43](#keeping-link-inputs-stable) into a separate empty monitor buffer or private file draft. After every pre-publication failure, check that the previous selection still identifies the same buffer reservation or file revision, has the same length and bytes, and remains usable. Keep incomplete monitor output available only for diagnosis. Abort a failed file draft. Require a fresh successful attempt before replacement.

Exercise refusal before output, exhaustion after 2,047 of 2,048 bytes, cancellation and nonzero exit after all 2,048 bytes. In this example only byte 1,039 changes. Even a short overwrite would leave bytes matching the replacement because the old final zero happens to fit. Check [process and transfer results](12-streams-and-pipes.md#independent-results) separately. An orderly exit zero with a complete artifact and only optional diagnostic loss still succeeds with that loss reported.

**When a native disk publication reply is lost**, the publication owner may automatically query the [save receipt](08-disk-and-recovery.md#save-receipts) for that attempt. Withhold build success until durable publication of the checked candidate is established. Report an unresolved result as unconfirmed. Never close again, restore the previous output or publish another candidate automatically. A new publication requires an explicit build decision and fresh checks.

A receipt for `COPY.EXE` at X/8 proves that this build published X/8. Before running it or using it in another stage, obtain the authorized, pinned revision or verify the exact filesystem, history, object and revision while opening it under [08 D13](08-disk-and-recovery.md#d13--access-sharing-and-visibility). Stop the dependent step if that output is unavailable. A replacement at the same path cannot stand in for it.

### Required stack bounds

Under [06 C6](06-base-languages.md#static-stack-bounds), the build must statically prove a finite upper bound in bytes for every execution stack of each restricted image. **An unknown bound fails that link.** Enforce this in both offline generations. The linker and checker run as ordinary user programs. They can process recursive code and use recursion themselves.

**Entry inventory (Q164).** Declare every permitted start in the target configuration. For each, identify the image and entry, incoming state, possible exits, stack identity, instances, byte budget, guard, backing, lifetime and permitted interruptions. Match the list independently against the final image and all ways to enter it, including startup stubs, vectors, installed handlers, registration code, thread starts and emergency transfers. A timer or fault handler may have no ordinary caller. Reject missing and unexplained entries, including stale addresses or a missing stack assignment. Verify all alternatives of a shared stub. Report the bound and limiting path for each entry.

**Two independent checks.** Reject cycles in the combined source and generated graph for whole selected objects. A finite stack bound never authorizes recursion. This applies to the microkernel without exception and to Executive services selected for the current proof. For stack sizing, follow the final code reachable from verified entries, including compiler helpers, assembly, indirect calls and linker-generated routines. An inlined function’s storage is already part of its caller’s frame. A blocked client retains its stack during IPC. The service runs on a different stack. Its own designation determines whether it needs a proof.

**Synchronous calls (Q153).** Give each routine a verified upper bound on the stack it uses during one activation, excluding callees. Include saved registers, spills, locals, alignment, outgoing arguments and temporary adjustments. Charge a pushed return address to the caller, exactly once. A tail jump adds no new return slot. Retain all charges that survive the jump. Check balance under [C6](06-base-languages.md#static-stack-bounds). Check hand-written assembly against its declared bound. Process the acyclic graph iteratively from leaves to entries, using checked arithmetic.

```text
bound(f) = own_peak(f) + max(bound(g) for each same-stack callee g)
```

Use zero for the maximum over an empty set. Sequential calls reuse space. Alternatively take the maximum of the routine’s own peak and each verified site’s held bytes plus that callee’s bound. Include the return slot in the held bytes where applicable. A routine peaks at 1,024, then retains 96 through a call needing 640 more. The first calculation gives 1,664, the second `max(1,024, 96 + 640) = 1,024`. Both are conservative. Allow the smaller result only with evidence for the actual lifetimes. Add asynchronous costs separately.

**Cortex-A53 example.** Apple Clang 21.0.0 compiled the [stack fixture](../../scripts/measure-stack.c) with `--target=aarch64-none-elf -mcpu=cortex-a53 -ffreestanding -std=c23 -Oz -fstack-usage -S`. The table combines the reported frames with calls observed in the assembly. These synthetic routines omit startup and interrupt handling.

| Entry | Own bytes | Callees in order | Synchronous bound |
| --- | --- | --- | --- |
| `copy_entry` | 32 | `read_block` uses 3,088 bytes, then `write_block` uses 2,064 | 32 + max(3,088, 2,064) = 3,120 bytes |
| `flush_entry` | 16 | `write_block` uses 2,064 bytes | 16 + 2,064 = 2,080 bytes |
| `variable_entry` | 16 fixed plus an input-sized array | None | The frame report alone gives no upper bound. Linking with only this evidence fails. |

### Interrupts and stack switches

**Nesting (Q154–Q155).** Enumerate permitted interruption points and chains, including transitions and failure paths. Count context saves, hardware frames, alignment, registers and handler work on the stack where each occurs. Prove reentrant use of shared helpers. Include applicable platform costs. The [C6 firmware boundary](06-base-languages.md#assembly-contracts) covers only conforming service internals. An unknown required cost or nesting limit fails the build.

A port can supply a finite bound with evidence of priority, masking and entry behavior. Check each stack under [07 K3](07-microkernel-and-hal.md#k3--memory-and-authority). Verify setup before enabling delivery and preservation across later changes. Two levels with only strictly higher priority able to interrupt give at most two such entries. Check exceptions, non-maskable events and faults during entry separately. With a 3,120-byte peak and two 256-byte interruptions including saves, budget at least 3,632 on one stack. If delivery switches before any save, the separate bounds are 3,120 and 512. Any save before the switch still counts on the old stack.

**Live backing (Q165).** Check the last instruction on the old stack and the first on the new one, including the state between changing the pointer and completing the transfer. Preserve any parked frames and prove restoration for a resumable path. Two handlers needing 1,024 and 1,536 bytes can share 1,536 if mutually exclusive. Nesting can require 2,560 with disjoint live frames. Resetting the pointer to the same top on nested entry overwrites the outer handler even with 2,560 bytes available. Refuse. Retain dedicated bootstrap and independent emergency protection and separate backing for live threads. Charge all simultaneous stacks, including suspended callers.

**Terminal exits (Q156).** At the declared site match the actual instructions, authority, destination class, incoming stack and register state, any change of mappings and absence of a continuation. Verify every branch, including failures before transfer. A tail call still has a target. An ordinary return from a supposed terminal handler defeats the contract. Prove an in-system destination separately and retain any overlapping charges. Only the authorized raw-address monitor transfer leaves the destination to the operator.

**Check each firmware edge.** Match the precise call site, permitted operation and platform conditions. Bound the entire Mega-DOS path on the firmware stack and verify absence of callbacks. Include the failure and retry paths. Prove the outgoing and incoming sides of the terminal switch separately. For example, the [combined control](https://github.com/Mega-DOS/Core/blob/24ec61fa46941c7dbd547f635877763c8ce6daed/docs/tools/build.md#where-the-firmware-proof-stops) reports 376 local bytes through `GetMemoryMap` and `ExitBootServices` and 1,912 through `Blt`. Each includes its bridge. Recompute for the actual build. These numbers establish neither the independent loader’s peak nor the platform contract.

**Developer builds.** Include the monitor’s normal and panic entries and all work through the [explicit handoff](06-base-languages.md#c6--recursion-and-assembly). Consumer builds contain neither the transfer nor the monitor.

**Failure.** Fail the link on incomplete entry coverage, an unresolved transfer, an unverified frame or nesting limit, arithmetic overflow or checker exhaustion. Report the first unproved step and affected entries where known. Give the build and input identities, including archive member, routine, source or instruction site, call or nesting path and missing fact or required versus available bytes. Distinguish a demonstrated violation, missing proof and verifier exhaustion. Diagnose failed prerequisites before dependent calculations. Preserve the failed evidence separately. Never substitute a default stack size, a partial frame report or observed usage for missing evidence.

[Arm’s linker](https://support.arm.com/documentation/dui0803/l/armlink-Command-line-Options/--callgraph----no-callgraph?lang=en) reports call-chain stack use and gaps. [GCC’s stack usage reports](https://gcc.gnu.org/onlinedocs/gcc-14.1.0/gnat_ugn/Static-Stack-Usage-Analysis.html) distinguish fixed frames, bounded dynamic frames and dynamic frames with only a partial size.

### Explicit stack budgets

Every stack in a restricted build must have an explicit, positive budget in bytes supplied as a build input. Cover privileged startup, bootstrap, kernel and separate handler stacks, threads of selected critical Executive services and any other explicitly selected critical programs. A shared entry stub must cover the most demanding permitted target. Give every concurrent thread its own allocation. Prove compatible handler sharing under the [live backing rule](#interrupts-and-stack-switches).

**At link time.** Compare the complete proven bound to the declared budget **before page rounding**. An exact fit passes. A missing, zero or unrepresentable budget, an unknown bound or a bound above budget must fail the link and preserve the previous output. Never enlarge the budget automatically. Report the entry, limiting path, required bytes and declared budget. When a larger allocation would be needed, show the extra pages per instance.

**At image creation.** Round the approved budget up to whole target pages with checked arithmetic. Reject overflow. For the initial user thread, write the size to both [04 A2 stack fields](04-execution-abi.md#initial-stack-size). For additional threads in restricted builds, generate a size constant bound to each worker entry and check that its creation site uses the matching value. Supply boot and kernel stack sizes to the code that reserves them. For the already supplied UEFI stack check the caller budget against the platform provision and retain the actual backing through the switch. The [04 A5 guard page](04-execution-abi.md#stack-allocation-and-guard-pages) is outside every usable allocation.

**At launch.** The Executive validates the allocation request and charges the stack. It needs neither the build records nor a runtime check on each call. A caller-supplied size conveys no authority to exceed a job’s guarantee. Programs outside the proof requirement, including unselected Executive services, choose a size without a proof. The same allocation limits, guard pages and fault handling apply to them.

For example, a worker has a 4,096-byte budget on a machine with 4 KiB pages. A change raises its proven requirement from 3,840 to 4,144 bytes. The link fails by 48 bytes. Raising the budget to 4,144 would charge one more page per worker. Four such workers would need another 16 KiB of committed capacity, all resident if those stacks must stay in RAM.

### Qualifying the checker

**Cross-build (Q149).** For [Core #54](https://github.com/Mega-DOS/Core/issues/54) and [#56](https://github.com/Mega-DOS/Core/issues/56), apply [C1](06-base-languages.md#first-independent-kernel-build) to the actual loader, resident kernel with HAL and monitor, and separately linked driver. Host tools can supply equivalent evidence in their own formats. Require the same coverage, byte checks, refusal behavior and proof of every local cost. Keep platform assumptions explicit and reject bootstrap firmware callbacks. Neither a boot nor a measured peak qualifies the build.

For example, the [combined control](https://github.com/Mega-DOS/Core/blob/24ec61fa46941c7dbd547f635877763c8ce6daed/docs/tools/build.md#why-the-critical-build-refuses-output) charges 328 bytes on the outgoing stack through `enter`. The A3 jump delivers an aligned empty stack. The first kernel call adds eight bytes there. Recompute both sides for the independent image, including exceptions, takeover and relocation. Check each process stub and first call separately, including the driver’s. Match the [Core #52](https://github.com/Mega-DOS/Core/issues/52) instruction checks to the respective conventions. Never add a synthetic 40-byte EFI charge to the driver’s entry. Preserve the current critical refusal and both firmware controls until the reviewed boundary and actual proofs pass.

The [same control](https://github.com/Mega-DOS/Core/blob/24ec61fa46941c7dbd547f635877763c8ce6daed/docs/tools/build.md#stage-0-critical-programs) reports 2,087 bytes through the monitor’s program loader, including one 263-byte interrupt allowance. Its separate driver path takes 264 bytes including the first call. A ring transition parks 48 bytes on the caller’s stack while using up to 176 on the entry stack. Show both charges and preserve the parked frame. These figures belong to that build alone.

**Native builds (Q162, Q168).** Ordinary tool replacement under [Stage 0](#local-replacement-inventory) needs no restricted checker unless a required build operation depends on it. Before trusting a native restricted verdict on the [first workstation path](#building-the-first-workstation), run the independently specified cases below on Mega-DOS. Include the tools, inputs and runtime support actually needed in [#39](https://github.com/Mega-DOS/Design/issues/39). Repeat with each [#26](https://github.com/Mega-DOS/Design/issues/26) offline generation using its own tools, records and final code, without host support, LLVM or previous proof results. Preserve source locations and generated operations through native Objective-C23 translation.

Use fixed inputs with independently derived answers. Exercise the common checker with object records even for generated calls from a language still to come. Before relying on each producer, also test from its original source or assembly through the final image. Include the applicable [acceptance cases](#acceptance-cases), with 09-AB for the optimizing path. Withhold restricted outputs if a required case fails or cannot run.

Compare the entry inventory, graph, declared calculation, limiting paths, bounds and first failed obligation. Both generations must enforce equivalent guarantees and reproduce the specified verdicts. A different supported calculation must match its own expected bound. Real code and costs may differ. With a 1,024-byte budget, proven peaks of 896 and 960 both pass. A generation needing 1,032 fails by eight. A success in another generation cannot repair it.

| Conformance input | Required observation |
| --- | --- |
| A 4,088-byte callee under one eight-byte native call with no other charges | 4,096 passes exactly. A 4,095-byte budget fails before rounding. |
| Erased call with and without the stored pointer, reverse source or generated edge, unused local recursion | Only the proved outside target drops out. Show each selected cycle. |
| A bare declaration with no relocation, then an indirect call missing an alternative | Select no member for the declaration. Reject the incomplete call. Include the most expensive target on the corrected path. |
| Omitted ARC release, destruction target or generated transfer | Refuse at the site. Include cleanup on error and possible re-entry on the last release. |
| Inline adjustment with no symbol, then an omitted interrupt save | Account for the adjustment and restoration. Refuse the missing save even when the allocation is large enough. |
| Balanced loop, unchecked growth, wrong return, handler resetting onto suspended frames, valid fresh stack switch | Pass the balanced loop and fresh switch. Identify each unsafe path. |
| Missing platform condition, unknown local cost, unbounded nesting, returning terminal handler or checker exhaustion | Refuse with the first gap and preserve the previous usable output. |
| Mutated record, stale verdict or changed final target in the byte example | Refuse each substitution. The unchanged instructions and verified records give 24 bytes through the leaf. |

Run [the graph and stack model](../../scripts/model-stack-proof.py) and [the COFF probe](../../scripts/probe-mdcall.py) from the repository root with Python 3 for host examples. The probe also uses LLVM for independent inspection on the host. Keep the native cases independent of both scripts.

**Costs.** Record selected input and evidence bytes, routines, sites, target alternatives, worst live checker storage, its own stack, retained records, scratch I/O and time. Charge all simultaneous work under [M3](02-reference-machine.md#m3--physical-accounting). For example, 24 KiB of archive workspace and 16 KiB of verification storage need 40 KiB when simultaneous. They can share 24 KiB only with proven disjoint lifetimes. Add resident code, stacks, retained drafts and records separately. Diagnose exhausted capacity.

For the [Core #112](https://github.com/Mega-DOS/Core/issues/112) preview report the paths actually exercised, stack bounds and observed peaks, outstanding samples and measured frame, device and buffer costs through failure and cancellation. Preserve the swap-free 128 MiB reference and pressure results separately. Carry those observations into [#21](https://github.com/Mega-DOS/Design/issues/21) with the full link and proof costs still to measure. Neither preview measurements nor a host fixture qualify the native checker.

<a name="n4--choosing-the-bootstrap-compiler"></a>

## N4 · The native C23 compiler

[Design #25](https://github.com/Mega-DOS/Design/issues/25#issuecomment-8203223815) selected a new native C23 compiler. Maintain the bounded Stage 0 compiler and its correctness tests. Add language support to the [native C23 compiler](https://github.com/Mega-DOS/Buildchain/issues/20). Apply [06 C7](06-base-languages.md#c7--enforcement-and-compiler-selection) and [ADR 0002](../adr/0002-restricted-c.md) to each target.

**Which compiler must rebuild itself?** [Stage 0](#stage-0--replacing-the-tools) must reproduce its own tools. Use its compiler to build the first native C23 compiler. Have the new compiler rebuild itself, then repeat with the Stage 0 compiler and earlier intermediates unavailable. Under [ADR 0008](../adr/0008-bootstrap-handoff.md#what-counts-as-a-boot), both [Stage 1 generations](#n5--proving-independence) must reproduce the native C23 compiler and all required support. Keep the retired Stage 0 compiler out of both builds. Stage 1 has no obligation to reproduce it.

Separate preprocessing, declarations and type checking from instruction selection. Lower each function through a typed intermediate representation. Reclaim its working storage after emission and retain the declarations needed by later functions. Record possible source calls before optimization, then account separately for generated helpers, stack frames and target roles.

The [TinyCC study](../../research/native-compiler.md) and [compiler comparison](../../research/compiler-comparison.md) describe the alternatives. Use Clang and TinyCC as independent references on matching inputs. Compare results with independently derived expectations. Keep the same target, sources, required diagnostics and available memory when comparing implementations. Record where a reference cannot run a case. A native rebuild must work without either reference. A compiler may use recursive descent, callbacks and a heap.

Measure the compiler before the DOS shell exists. Repeat the checks with an example command and an Executive service as those components become available. Record the changes required to meet P1 and the measurements that justified them.

| Evidence | What to record for the native build |
| --- | --- |
| Language | C23 facilities implemented, support for any required Objective-C inputs, gaps, target choices, implementation limits and required inputs blocked by each gap. Apply [ADR 0002](../adr/0002-restricted-c.md) before proposing any new source restriction. |
| Tools and outputs | Compiler and checker sizes, emitted code and data, linked runtime helpers, intermediate bytes written and read, and peak scratch space. |
| Workstation | Peak RAM use, outstanding commitments, reserved swap, peak swap use and paging traffic at each stage, including any overlap between processes. Record elapsed time, editor response and cancellation under load. |
| Independence | Which tools, libraries, generated inputs and checks each generation rebuilt locally. Record any changes needed to compile the tools’ own sources. Identify every remaining dependency on an earlier generation or another machine. |

## N5 · Proving independence

Run both [02 P1 workloads](02-reference-machine.md#p1--two-workloads-to-demonstrate) on the Stage 1 system. Report the [128 MiB measurement and functional result](02-reference-machine.md#m2--x86-64-reference-configuration) separately. Keep one declared RAM size across the entire qualifying sequence. The [later assembly of the desktop](../future-goals.md) is a separate demonstration. Keep the editor and DOS prompt responsive during an ordinary build. The full system rebuild may close other programs to recover their workspace.

1. Use a developer installation with the network device absent. Keep the retired Stage 0 platform unavailable throughout P1. From the DOS prompt, use the installed Stage 1 native tools and local sources to rebuild the disk loader, boot I/O and libraries, HAL, kernel, required drivers and services, DOS environment and every tool needed to repeat the build. Include the full-screen editor, C23 and Objective-C23 language tools, generators, pager, any swap setup tools used by the run, headers, runtime support, checkers and image tooling.
2. Boot the rebuilt disk through its named EFI option without host intervention. Verify the running loader, kernel, storage driver and any active pager identities. Make the original tools, runtime archives and previous intermediate outputs unavailable to the next build.
3. Use the replacement tools to perform a clean second rebuild and boot its result. Exercise the required diagnostics in both generations, including rejection of invalid core inputs and successful translation of recursive userland code. Run the rebuilt editor. Report C23 and Objective-C23 coverage separately from success on these inputs. Verify that the next development build needs nothing from the retired Stage 0 environment.

**One-shot loader test.** During each developer rebuild, use the authorized FAT32 service to write an inactive loader in a separate vendor subdirectory. Flush, reopen and compare its complete bytes before scheduling it. Keep the working option and files intact on interruption. Bind an explicit ESP test entry to the exact loader, installed snapshot and private configuration branch. Resolve the selected components through the installation table. Do not follow a movable latest-build name. Register a distinct active `Boot####` option outside `BootOrder`, then set [`BootNext`](https://uefi.org/specs/UEFI/2.11/03_Boot_Manager.html#boot-manager-programming) to that number. Preserve the complete working boot set, its ordinary option and the default-file fallback. A successful one-shot test still needs an explicit decision to become the new default. The candidate must run from the guest disk. Check the actual loader identity and path even if the machine reaches a working prompt.

Firmware consumes `BootNext` before transferring control. [The Q35 experiment](../../research/small-uefi.md#trying-a-replacement-once) covers both a missing file and an interrupted replacement. Following a crash the machine may need a reset. A return to the ordinary loader is a successful recovery and a failed candidate test.

**Installed trials.** Run the one-shot test separately from any pending installed trial. It leaves the accepted boot pair unchanged and grants no right to confirm or accept an update. Check the pair and attempt record before and after the test, including after a reset. Use [05 B2–B4](05-boot-policy.md#b2--stage-and-arm-one-trial) for an installed update even on a workstation without login. No ordinary distribution update needs to replace the loader, edit the ESP or set `BootNext`. Never use the single-use trial variable for a developer experiment.

**Bootstrap verification data.** Compare against an independent expectation. One proposed fixture embeds the generation and expected digest in the corresponding test build, separate from the test extent. Record the namespace, block address, length, fresh buffer, actual NVMe command and completion, and comparison result under the running driver’s build identity. Fail on stale bytes, a missing request or a result supplied by the loader or cache. This test adds no distribution build or release boot requirement.

**Retain evidence for all three boots.** For the starting system and each newly booted generation, retain the selected firmware option, resolved image path, loader, kernel and driver build identities, controller, namespace, disk, installation and requester identities, firmware retirement evidence, fresh queue ownership, active DMA restrictions and the first known-block comparison. Match every result to the boot that produced it. Demonstrate permitted and forbidden DMA with disposable test buffers and record the fault and unchanged destination on denial. Record continuous protection through the rebuilds. A timeout or discovery of an IOMMU alone proves nothing. Apply [P1](02-reference-machine.md#p1--two-workloads-to-demonstrate) even if the starting release has an exception available.

Keep the [P1 offline comparison](02-reference-machine.md#p1--two-workloads-to-demonstrate) separate from the interactive pass. If the rebuild runs out of memory with swap disabled, identify the first affected tool and operation. Verify that the last working outputs survived and retain the successful run’s results separately.

Building a local image grants no distribution authority and cannot convert an installation to developer status under [03 T2](03-installation-trust.md#t2--release-and-developer-status).

## Acceptance cases

Apply the restricted profile to the call-graph and stack-proof fixtures unless a case explicitly requests ordinary C.

| Case | Exercise | Required observation |
| --- | --- | --- |
| 09-A · N1–N2 | Build the saved command with all optional memory denied. Continue typing, inspect the job at the prompt and run the result. | The command uses the saved input. The editor retains unsaved text. Report peak RAM, scratch space and input response. |
| 09-B · N1, N3 | Cancel the build before publication, then repeat with the checker out of workspace. | The previous executable still runs. No draft becomes visible. Derived grants expire when the job ends. |
| 09-C · N2–N3 | Link the example with an incompatible ABI, a missing assembly target description and a cycle in separate runs. Then leave the cyclic member unselected and supply a valid definition. | Identify each failure before publication, including the path for the cycle. The valid selection links and runs without the archive present. |
| 09-D · N3–N4 | Compile `sum_bytes` as ordinary C and in a restricted build with the native C23 compiler. Repeat at every supported optimization level and with any extended compiler used for restricted builds. | The ordinary build accepts the source. The restricted build diagnoses the self-call even if optimization would remove it. Record any unsupported case as an implementation gap. Both cases must pass. |
| 09-E · N4–N5 | Run both offline builds from clean work areas. Repeat mandatory negative cases in each generation. | Both generations build and boot within the limit. The second uses only replacement tools. Report any missing language features and actual dependencies. |
| 09-F · N1–N3 | Exit the compiler after saving assembly. Assemble that revision, archive a callee and link with the compiler absent. Inspect the object, archive member and executable. | The assembler needs no compiler memory. Call records survive archiving and reach the checker. The executable contains no `.mdcall` section. |
| 09-G · N2–N3 | Use the same symbol indexes in two objects with opposite call directions. Remove the reverse branch but keep its source declaration. Then try a declared leaf, a missing record and an undeclared call in separate runs. | Report the cycle through the selected member even without the reverse instruction. Accept a genuine leaf. Reject incomplete descriptions and undeclared transfers. |
| 09-H · N3 | Feed the example frame sizes and calls to the checker. Then replace the two calls in `copy_entry` with one dispatch site allowing either target, keeping the frame sizes fixed. | Report 3,120 bytes via `read_block` for `copy_entry` and 2,080 via `write_block` for `flush_entry` in both runs. |
| 09-I · N3 | Try the dynamic leaf first without a provable ceiling, then with a verified 512-byte total frame limit. Separately overflow a path sum. | The first and third links fail before publication. Identify the offending path. Report 512 bytes for the bounded leaf. |
| 09-J · N3 | Allow two nested interrupts at the 3,120-byte peak. Each adds 256 bytes including saved state. Repeat with a separate interrupt stack, switching before saving state. Then remove the nesting limit. | The shared bound is 3,632 bytes. Separate bounds are 3,120 and 512 bytes. Unknown nesting fails the link. |
| 09-K · N3, N5 | Understate a hand-written routine’s frame, omit a startup target and remove a selected critical Executive worker’s frame record in separate restricted builds. Repeat in both generations. | Each build fails with a diagnostic. No incomplete result replaces the working image. |
| 09-L · N3 | Link with a 3,840-byte budget and bounds of 3,840 and 3,856 bytes. Repeat with an absent budget, zero and a value that overflows page rounding. | Only the exact fit passes. The 16-byte overrun fails even though both sizes round to 4 KiB. Failed links preserve the previous executable. |
| 09-M · N2–N3 | Raise the example worker’s requirement to 4,144 bytes. After the failed link, explicitly raise its budget to 4,144. Leave the initial thread’s budget at 4,096. Then substitute the initial thread’s size at the worker creation site. | Report the path, 48-byte overrun and one extra page per worker. The approved rebuild emits 4,096 in both PE fields and 8,192 for the worker. The mismatched creation site fails the restricted build. |
| 09-N · N1, N3–N5 | Build a recursive parser as a user tool, an ordinary Executive service and a service selected for the current proof. Repeat with the replacement compiler. | Only the selected service fails the cycle check. Both generations enforce the selection. Record peak whole-machine usage in P1. |
| 09-O · N2–N3 | Reuse an ordinary library object with no call records in a restricted link. Then rebuild the library with the required checks. | The first link fails before publication. The second can succeed only with complete evidence for every selected member. |
| 09-P · N2–N3, N5 | At Stage 1 remove generated C, binaries and metadata before each clean rebuild. Rebuild the translator or front end and runtime. Compile an Objective-C23 program from original source with each generation’s tools. | Both boots run the program. The second rebuild requires no original translator, host-generated C or old runtime library. |
| 09-Q · N2–N3 | In a selected service, account for a message lookup and omit its indirect target. Restore both implementations, then exceed the budget in one. | The incomplete link fails. With complete records, the bound includes the more expensive destination even if a test calls only the cheaper one. The overrun blocks publication. |
| 09-R · N1, N4–N5 | Run the interactive build without swap. Run both offline generations under the [P1 ceiling](02-reference-machine.md#p1--two-workloads-to-demonstrate) and compare with swap disabled. | Interactive work must pass without swap. Both offline generations must pass with the same declared capacity. Record any memory shortfall in the offline comparison. Verify each generation rebuilt its own paging dependencies. |
| 09-S · N2–N3, N5 | When a required component uses IDL, remove generated bindings before each offline build. Regenerate a C inspection client and any required Objective-C proxy. Inspect their call graphs for a selected critical target. | The second generation uses the rebuilt interface compiler. The C client links alone without an Objective-C dependency. Each proof includes the generated calls. |
| 09-T · N2 | Generate the same interface from reordered declarations in two builds. Add a private method in one implementation. Try conflicting version bits and an overflowing descriptor. | Both builds agree on descriptors and operation numbers. Neither dispatches the private method. Both invalid descriptors fail generation. |
| 09-U · N3 | Lose the linker’s close reply. Have another build replace the output before lookup. Repeat with a retained receipt, an expired receipt and a different writer’s matching bytes. | Only this link’s receipt confirms its publication. Without proof, withhold success. Never launch the replacement, roll it back or publish a second time to resolve the first attempt. |
| 09-V · Stage 0 | Compile to memory. Extract the assembly over COM1 with an exact fit, then retry one byte short and interrupt a transfer. | The successful export preserves the exact bytes. Diagnostics are separate. Neither incomplete result can pass as a complete input. |
| 09-W · Stage 0 | Rebuild the three tools, withhold all seed tools and old intermediate files, and run the replacements on their own sources. Separately omit the replacement assembler. | The complete set repeats the build on target under [02’s memory rules](02-reference-machine.md#when-the-tools-exceed-ram). The incomplete set reports a missing tool without falling back to the seed or relying on host processing. |
| 09-X · Stage 1 | Use the installed interface compiler to generate temporary inputs for its successor. Build the successor, then withhold the temporary files and original compiler before final generation. | Rebuild final bindings from the IDL using the replacement. A stale binding or dependence on the retired Stage 0 environment fails the test. |
| 09-Y · Stage 0 to 1 | Start with the replacement tools. Withhold one image helper, then build it locally. Boot a faulty kernel once, reset and fix it with the line editor. | Missing support stops the build. The working system boots again without host repair. The corrected developer workstation boots from the guest disk before either P1 rebuild. |
| 09-Z · N2, N5 | Follow the [feature transition](#adding-a-language-feature). Introduce the declaration in a shared header one build early. Then follow the correct order and interrupt one upgrade. | Premature use fails with the installed tools. The retained set can rebuild its own sources. Successful replacements compile the new parser, run the valid case and diagnose the invalid one. |
| 09-AA · Stage 0 through N5 | Withhold the extended suite and POSIX environment throughout. In separate faulty builds require a C++ table generator only for the first disk image and a POSIX helper only for the second rebuild. | The base path completes independently. Each faulty build identifies the exact missing prerequisite. Neither a cached table nor a host step can pass. |
| 09-AB · Extended suite | With the extension installed, build the same ordinary C project by both paths. Repeat a restricted build with an optimized-away cycle. Remove the extension and repeat the base build. | Ordinary results and ABI agree. Both restricted paths reject the cycle. The base path keeps working alone. Record peak memory and elapsed time separately. |
| 09-AC · N2 | Reverse direct object and library arguments, reorder archive members, and rebuild on another host with the same inputs and tools. Repeat with the incidental `checksum` collision. | Successful executable bytes agree. Every ambiguous build identifies both providers and retains the old executable. |
| 09-AD · N2 | Omit a duplicate definition in one index, then in both. Change the archive revision under a cached index. Try a duplicate member name and an overflowing offset. | Check against the actual members, discard stale evidence and reject each invalid library. Unselected bodies do not enter the proof. |
| 09-AE · N2 | Patch both relocation types at the exact limits and one beyond each. Try two `ADDR64` fields in 16 bytes at offsets (0, 8), (8, 0), (0, 0), (0, 4) and (0, 9). | In-range results match independent encodings. Only (0, 8) passes the site test. Report the object and symbol on refusal, preserve the previous executable and reproduce it on a valid retry. |
| 09-AF · N3 | Request program and kernel roles together. Add a recursive call, disguise a privileged instruction as bytes and substitute a relabeled ordinary object in separate runs. | No silent narrowing. The compiler, assembler and restricted link respectively refuse the invalid inputs. A verified unchanged shared helper can be reused. |
| 09-AG · Stage 0 | Run the replacement tools in sequence under the monitor with the cross-built platform available. Remove the seed tools, their support archives and generated inputs. In a second run leave a required table generator available only through a cross-built service. | The first build regenerates its derived inputs from source and reopens complete outputs after reset. The second fails the self-hosting test even if its output bytes match. |
| 09-AH · Stage 0 | Run the cross-built compiler twice on one source, using BREAK and `cont` on the second run. Change the computation and check the new assembly. Separately exhaust the arena and abort a busy compile, then retry. | Resumption preserves the result. The changed input produces code for the new computation. Both failures return control with the source intact and no usable partial assembly. Frame and stream charges balance before the successful retry. |
| 09-AI · Stage 0 | Repeat 09-W and 09-AG across reset on the same disk per Q35 engine, one CPU and 128 MiB without networking, shared folders or host assistance. Repeat the whole demonstration at any other size claimed under M2. Start with zero swap and apply 02-AG. Change one listed revision. Separately expire a receipt before and after recording confirmation. | Only a complete, confirmed set passes. Check invocation evidence, known result, independent recovery, peak frames, stacks and scratch. Preserve the previous selection through refusal. |
| 09-AJ · Stage 0 to 1 | Copy forward, interrupt the last save and substitute a same-named destination. Repeat with a fresh verified copy. | Retain source through complete readback. Verify the destination inventory and new identities. No old grant or receipt crosses volumes. |
| 09-AK · Stage 0 | Follow the [local inventory](#local-replacement-inventory). Drop each linked or emitted helper, provide a required check only in the platform, then substitute B.CC while building B.AS. | Identify the first lost operation or wrong producer even when bytes match. The unchanged A trio reproduces all nine outputs in clean scratch. |
| 09-AL · Stage 0 | Withhold each other trio in turn. Change the high exit bits, accept a forbidden operand or omit one result in B. Try to select B after a successful run. | Require 14 independent results per trio. Refuse every faulty run and the wrong selection. Only the authorized owner can select A after full success. |
| 09-AM · Stage 0 | Discover the header mid-source. Publish the assembler’s binary object after exit and reopen it by name from the linker. Repeat with an incomplete transfer, exit 2⁴⁰, a changed revision and a lost save reply. | The source cursor survives lookup. Only confirmed, complete output at the expected identity reaches the linker automatically. Preserve the previous executable and require an operator decision on uncertainty. |
| 09-AN · N2, wider profile | Replace the stored pointer in `COPY.OBJ` with one to `io_table`. Supply `TABLE.OBJ` directly and then through `IO.LIB`. Give it only eight bytes encoding 42 in `.rdata` and its ABI declaration. Then remove the payload or try to enter through the table. | Both valid links place the same read-only data and resolve the pointer without adding code from the table. Reject both invalid cases and preserve the previous executable. |
