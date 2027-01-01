# 06 · Base languages

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Draft for review** · Requires [04 Execution ABI](04-execution-abi.md) · Informs [09 Native tools](09-native-tools.md)

Mega-DOS targets C23 and admits Objective-C23 in the Executive. A compiler may translate its own recursive parser and reject that same routine when building the microkernel.

**Must** identifies a requirement. **Proposed** identifies a mechanism to test. [ADR 0002](../adr/0002-restricted-c.md) explains when a risk or resource cost justifies a restriction. See the [glossary](../../GLOSSARY.md) and [coding guide research](../../research/restricted-c-guides.md). The [C23 compiler checks](../../research/restricted-c-guides.md#how-mature-is-c23) give examples of features tested on AArch64.

## C1 · What the bootstrap must build

**Language availability.** In Stage 0 implement the C23 features needed to write the HAL, microkernel and native tools well. Add features as real sources require them. Bootstrap each addition with sources the installed tools can already translate. An unimplemented feature is a development gap under [ADR 0002](../adr/0002-restricted-c.md). Record it separately from deliberate restrictions.

Stage 1 requires native C23 and Objective-C23 development even if every required service uses C23. [Both generations](09-native-tools.md#when-a-service-needs-objective-c23) must rebuild the language tools, ARC support and runtime. Test full language coverage separately from the ability to compile the current sources. The extent of the hosted libraries and frameworks is a separate decision. [ADR 0004](../adr/0004-executive-languages.md) permits the Executive to use either language.

Use restricted C23 for the HAL and microkernel, with x86-64 assembly where needed. Keep privileged preprocessing simple. Prefer typed constants and functions over macros that hide control flow or evaluate arguments repeatedly. Full C23 preprocessing is available. Direct and indirect recursion are forbidden in privileged code, even if a depth limit appears obvious.

The bootstrap core starts the first isolated services and stays resident as the microkernel. Keep only the mechanisms that require independence from user processes under [07 K1](07-microkernel-and-hal.md#k1--what-stays-in-the-kernel). The bootstrap system’s editors and build tools run as ordinary programs. The kernel can reclaim retired loader storage under A3.

[ADR 0003](../adr/0003-core-and-userland.md) separates the rebuild inventory from assurance. [ADR 0004](../adr/0004-executive-languages.md) sets the language boundary. Select checks by the role of each output.

| Target | Languages and checks |
| --- | --- |
| Privileged code | Restricted C23 and assembly. Always require the C6 stack proof and explicit budgets. Include privileged startup, the HAL, the microkernel and any future nanokernel or hypervisor. |
| Executive services | Full C23 and Objective-C23 with ARC. Require the C6 proof and budgets only for services explicitly selected as critical. Service isolation, input checks and memory accounting apply to every service. |
| Peripheral drivers | C23 or Objective-C23 with ARC in a separate user process. Prefer C23 for the first console and storage drivers. Apply C6 and explicit budgets to each driver selected as critical. |
| Selected critical user programs | The build may require the same proof and budgets for a specific program. |
| Ordinary user programs | The compiler, translator, assembler, librarian, linker, checkers, build driver and image tools run here by default. Recursion, callbacks and heap allocation are available. No static proof is required. |

A **restricted build** in 04, 06 and 09 is an output requiring a C6 proof. An Executive service can be a restricted build in either language. Apply its checks to all linked code, including imported libraries, runtime helpers and selected archive members. Declare critical targets in the build inputs. Failure to prove a bound must never silently change that designation. Designate a user-space component critical when its failure could compromise isolation, corrupt persistent data or prevent safe containment or recovery from another failure. Apply this test to each component, including drivers. Record the roster and its entry points for each stage.

At Stage 1 the native tools must rebuild the entire base system. Both native and richer production tools must enforce the required checks for each target. For ordinary userland, impose a coding restriction for memory use only after a reproducible failure of the [02 P1 workloads](02-reference-machine.md#p1--two-workloads-to-demonstrate) identifies the cause. Prefer a local fix. The [declared physical budget and mandatory 128 MiB measurement](02-reference-machine.md#m2--x86-64-reference-configuration), job accounting, protection and safe failure requirements still apply.

### Stage 0 critical components

Use C23 and necessary assembly for the initial platform and toolchain under [#20](https://github.com/Mega-DOS/Design/issues/20). This keeps the first self-build independent of an Objective-C translator and runtime. Stage 1 retains its language targets.

| Output | C6 stack proof | Reason |
| --- | --- | --- |
| Boot program, HAL, microkernel and machine monitor | Required | Privileged execution, including the firmware adapter, native entry, traps, interrupts and emergency paths |
| Executive supervisor | Required | Startup, verification, containment and recovery when another service fails |
| NVMe driver | Required from the first read | The controller can alter persistent storage even when a client requested only a read |
| File service | Required from the first independent disk read | Verifies the disk report before exposing bytes. Later enforces file rights and save outcomes. |
| Volume service | Required from first writable storage | Authorizes extents and protects the allocation history and published roots |
| Workspace client with save authority | Required | Can replace persistent files on the operator’s behalf |
| Pager when enabled | Required | A stale or lost page can corrupt live work or defeat containment |
| Serial driver and console service | Exempt while the HAL retains independent emergency console access | The armed monitor must still handle failure with both processes stopped |
| Compiler, assembler and linker | Ordinary programs | Their failure can discard a build attempt while preserving the last working output |

Cross-building a critical output leaves its proof obligations intact. Cover every entry and all linked support, including shared helpers, under [C6](#static-stack-bounds). A separate RAM-only file service can remain ordinary while it has no persistent or recovery duties. Check a combined RAM and disk service as a whole. Likewise check the entire shared client build that can hold save authority even when using it with RAM alone.

For the [Stage 1 startup](10-executive-and-dos.md#two-stages-of-startup) cover both supervisor entries. Include discovery in the proof for the volume service that starts read-only and later authorizes writes. Apply the workspace client's save rule to its file-command successor. Retaining an opaque object adds no service-specific decoder to the supervisor. This leaves the temporary six-module experiment below unchanged.

### First independent kernel build

For [Design #49](https://github.com/Mega-DOS/Design/issues/49) and [Core #54](https://github.com/Mega-DOS/Core/issues/54), require separate entry evidence for three restricted outputs. The two kernel rows below describe a single link. The [path 5 kernel](04-execution-abi.md#first-independent-kernel) is the sole startup module. Link the support each output requires into that output. The monitor must still work after the loader’s last page is gone.

| Output | Critical entries and linked support | Residency |
| --- | --- | --- |
| EFI application | Firmware entry, named EFIAPI bridges without callbacks, boot file I/O, device path and map capture, kernel selection and validation, placement, exit retries, final stack switch and jump, refusal and stop | Retain the adapter and transfer state through their [last use](04-execution-abi.md#firmware-ranges-and-current-ownership). No firmware dependencies in the kernel. |
| Native kernel, entry and HAL | A3 stub and first C call, handoff validation, discovery, memory and permission checks, protected mappings, early claims, frame inventory and image move, table and stack changes, fault, interrupt, timer and trap entries, user transitions, DMA isolation, revocation, device stop and reset | Keep all paths resident. Include switch code and both sets of live state across a transition. |
| Same kernel, microkernel and monitor | Frame, process, grant and stream operations, normal and emergency monitor entries, BREAK, fault recovery, buffers, transfer and formatting, console input and optional display, program checks, `run`, driver launch and cleanup, GPT and known-block checks, image placement, `go` through the jump and safe stop | Keep code and data resident through replacement. Include independent emergency storage. COM1 belongs to this monitor’s requirements. Neither core protection nor safe stop requires a console. |
| Polling NVMe driver | Own ring 3 stub, protocol, queue, completion and failure paths, user CPU support, barriers and exit. Check driver role `0x04` and all its helpers before embedding. | Store the checked bytes read-only and non-executable in `.rdata`. Verify the embedded span against the driver build before launch. Launch on demand with fresh private code and data backing, stack, queues and grants. Keep these resident through use and safe retirement. Never link driver instructions as kernel code. |

Include the bounded image reader, identity checks, placement, handoff construction and transfer machinery on **both** producer paths. Account for their separate copies. Trace selected memory, arithmetic, checksum, hashing, parsing, rendering and compiler helpers, constants, generated tables, veneers and assembly to their actual owners. Include any startup and cleanup they imply. Provide a link map of the exact selected inputs, role checks, dependencies, section rights, sizes and identities. Reject an unexplained dependency, a call into retired code, or an external load required to reach the first read or replacement. Keep application tools, Executive services and the wider [#20 roster](https://github.com/Mega-DOS/Design/issues/20) outside this kernel.

**Evidence required on the first build.** Apply [C6](#c6--recursion-and-assembly) and [N3](09-native-tools.md#required-stack-bounds) to the actual cross-build. Report the following for each output alongside its identity.

1. List actual entry symbols, permitted exits and possible synchronous calls, including callbacks and indirect targets. Show the pre-optimization cycle check and reconcile final emitted instructions, helper edges, assembly and stack changes with the selected inputs. Identify the checker, tool versions and assumptions. A verified [terminal transfer](14-architecture-and-effects.md#where-an-obligation-ends) ends the outgoing path only after the jump.
2. Give each stack’s byte budget, proven peak, limiting path, page-rounded allocation, guard, instance count and lifetime. Include the A3 call’s eight-byte return slot, alignment, spills, parked caller frames, hardware saves, permitted interrupt and fault nesting, and the monitor’s panic entry. Bound each side of a stack switch and charge all stacks live together. A non-nesting claim needs evidence. For each firmware operation prove the [adapter boundary](#assembly-contracts) and show the retained stack backing.
3. Compare the bound with the explicit budget **before** rounding. Report the first unproved step and every affected entry. Reject missing or over-budget paths, including a missing platform contract or an unknown adapter cost. Preserve the working artifacts and matching evidence. [Core’s earlier checks](https://github.com/Mega-DOS/Core/blob/542a3c1dd741ebc2d05e34d4844b1a269c149271/docs/tools/build.md#stage-0-critical-programs) used 4 KiB on the adapter side, 16 KiB per kernel stack and 4 KiB for the driver. These are comparison points only. Neither a sampled peak nor a successful load proves a bound.

Keep the general source-selection and stack proof rules in [#24](https://github.com/Mega-DOS/Design/issues/24). The [A2 fixture](04-execution-abi.md#kernel-byte-example) tests file handling only.

Record the last verified entry and the first missing bound. For example, the [combined Core control](https://github.com/Mega-DOS/Core/blob/f9755de09f18655290646b8d1c50afc760c83ead/docs/tools/build.md#why-the-critical-build-refuses-output) stops at firmware stack cost and possible re-entry. Its local frame sizes and successful launches cannot discharge the independent builds’ obligations.

Keep [Core #54](https://github.com/Mega-DOS/Core/issues/54) at [the current critical refusal](https://github.com/Mega-DOS/Core/blob/24ec61fa46941c7dbd547f635877763c8ce6daed/docs/tools/build.md#why-the-critical-build-refuses-output) until the reviewed boundary, takeover checks and independent output proofs pass. Preserve both firmware controls. No firmware rebuild is required.

### Removing a component

For [#20](https://github.com/Mega-DOS/Design/issues/20), remove each item in turn, including any substitute hidden in a seed, service, generated table or linked library. Record the first operation lost. An unsafe operation must refuse before exposure. Check the remaining independent operations as well. Use the [first build evidence](#first-independent-kernel-build) above for **every** restricted output below. A row describes a required function. It need not create another binary.

**Boot and monitor.** Without the Microsoft x64 adapter there is no firmware entry or call. Without the native loader’s C23 readers, placement or transfer checks there is no safe kernel jump. Keep assembly for the ABI bridges, stack switch, privileged CPU operations, trap entries and returns where C cannot express them. Without the stub there is no first native call. Without the HAL there is no protected takeover. Without the microkernel there is no isolated launch. Without the armed monitor there is no early diagnosis. Remove its buffers or counted stream handling and `run` fails. Remove its image checks and `go` fails. Remove the polling resource and lose the path 5 block probe. Removing the optional Monitor job must leave BREAK and failed-launch diagnosis intact.

**First service read.** Keep the [path 6](07-microkernel-and-hal.md#redeeming-a-startup-recipe) six-module plan separate from path 5. Retain the kernel with the monitor, clean templates and each live private instance. Charge stacks, queues, control records, mappings and pinned pages through safe release. No embedded polling fallback, pager, volume service or workspace client participates in this read.

| Protected process | C23 entries and linked support to exercise | First loss |
| --- | --- | --- |
| 2 · Supervisor | Initial client entry, recipe redemption, status after interruption, connection, sector request and comparison, fault handling, stop and separately authorized replacement | No checked startup of 3–6 or independent client |
| 3 · Serial driver | Startup, HAL byte interface, service loop and shutdown | No isolated serial transport |
| 4 · Console service | Startup, connections, formatting, byte calls and error reply | No service console or contained failure report there |
| 5 · Interrupt NVMe driver | Binding, identify, queues, submission, interrupt drain and acknowledgement, report construction, seal, rebind and fault cleanup | No fresh interrupt-backed read |
| 6 · File service | Client and worker entries, nested call, report mapping, disk, CRC and GPT checks, sector copy, grant reply and unwind | No verified LBA 2048 result |

**RAM workspace.** Before depending on disk writes, exercise the [separate RAM file service](11-datasets.md#the-first-ram-workspace) and workspace client. Exercise directory lookup, open, bounded stream I/O, replacement and cleanup. Remove the service and lose named exchange between tools. Flat monitor buffers still work. A reset loses RAM files.

**Writable workspace.** Use the [independent startup material](02-reference-machine.md#authorizing-the-first-write) for this extension. The kernel starts the checked supervisor. That supervisor verifies each subsequent system service and replacement against the selected release, including role, revision, dependencies, length and digest. Protect the verified bytes through use. The kernel checks and enforces the exact executable mappings and grants. Reopening a name or accepting another signed build fails the check. Keep clean restart material independent of the storage services. Account for verification, failed launch and recovery on the existing supervisor’s stacks.

| Additional or extended path | C23 entries and linked support to exercise | First loss |
| --- | --- | --- |
| Separate volume service | Mount, metadata and replica checks, allocation, extent issue and withdrawal, validation of sealed references, ordering, root and receipt publication, recovery | No authority for private writes or durable switch |
| Storage driver | [Block grant](07-microkernel-and-hal.md#enforcing-block-grants) collection, range and direction checks, copying, completion, revocation and fence coordination | No enforceable physical write boundary even with DMA protection |
| File service | Bounded lookup, open and sharing, streams, revision checks, scratch, save and abort, receipt query and reconciliation | No authorized file save or reopen after reset |
| [Workspace client](07-microkernel-and-hal.md#the-workspace-client) | Operator request, grant checks, counted copies, result checks, explicit save, interrupted reply and cleanup | No operator file transfer. RAM and disk share this path. Direct buffer tests remain available. |
| Optional [pager](07-microkernel-and-hal.md#k3--memory-and-authority) | Fault service, eviction, slot and integrity checks, storage calls, return, cancellation and restart validation | No extra backing in the authorized offline retry. Removing it must still permit the RAM-only attempt. |

Keep the platform on these paths resident. Include emergency and supervisor capacity, storage and DMA teardown, and the complete pager path when enabled. For each service inventory its user entry, worker, notification, reply, failure and exit paths. Include the actual assembly for entry, system calls and device barriers, and all linked C helpers for grant decoding, copying, arithmetic, checking and diagnostics. Trace the kernel side of each crossing separately. Count parked frames and simultaneous stacks on both sides, including the blocked supervisor and nested file request. Prove each restricted stack from its own entries. A blocked call cannot supply the worker or memory needed to unwind it.

**Replacement and beyond.** Everything above may remain cross-built for the [local replacement](09-native-tools.md#local-replacement-inventory). Keep the operator’s local recipe, the three tools, their original inputs and all required build operations available without any editor, debugger, trace service or graphical report. Give ordinary programs measured guarded stacks and account for their arenas and the live copies of input and output. Keep generic launch, storage and byte operations separate from build decisions. The [first workstation](09-native-tools.md#building-the-first-workstation) adds its own interfaces, languages, drivers, tools and services. Revisit every critical designation there. [#39](https://github.com/Mega-DOS/Design/issues/39) owns that full inventory.

### Checking an object’s roles

**Q84, Q87–Q88.** Select the intended [binary roles](04-execution-abi.md#identifying-a-native-binary) before compiling or assembling. Default to an ordinary program. Request additional roles explicitly. Require every applicable rule for every requested role. Fail the request if any role fails. Never silently discard a role. Keep the assurance requirements in the build description alongside the roles.

For example, request a program and microkernel build of one arithmetic helper. The compiler must apply the privileged language restrictions and preserve the source call evidence. The assembler checks the resulting instructions. If successful, the object can carry mask `0x09`. Both images can reuse the same checked bytes. Each restricted link must still prove its own complete call graph and budgets. A driver and a critical driver share a role bit but can have different proof requirements. Editing a bit cannot supply missing evidence.

The public role alone cannot distinguish the common microkernel from the machine-dependent HAL or the Monitor. Use the [project’s component declarations](14-architecture-and-effects.md#describing-a-project) to enforce those boundaries inside an image.

Apply the same role checks to [data-only objects](09-native-tools.md#object-contents) and to objects from another toolchain. For example, a table of function pointers in an archive member introduces link demands only when that member is selected. A well-formed COFF table alone cannot establish that an indirect call has a complete set of targets.

### Drivers on the boot path

The HAL must be able to [stop an essential device](../adr/0007-hardware-enforced-grants.md#who-stops-the-controller) after its driver fails. That HAL path stays in restricted C23 and necessary assembly. The ring 3 driver that submits ordinary requests can use either base language. Apply the criticality test to the operations it controls. For example, a driver that can overwrite unrelated persistent blocks needs a proof even though it runs in user space.

Before the [independent read](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read), include all required runtime code, metadata, initialization and cleanup in the resident inventory. No step can require a filesystem load, name lookup, demand paging or swap. An Objective-C23 driver selected for C6 must account for dispatch, implicit releases and destruction on every path. Keep the early paths in C23 while these costs or bounds remain unknown.

## C2 · C23 by default

Implement [C23 (ISO/IEC 9899:2024)](https://www.iso.org/standard/82075.html). Standard constructs retain their standard meaning. Any C23 facility is available to a target unless a rule in this specification restricts its use. An ordinary C23 compiler for the target ABI must be able to translate the C sources with the project headers. Require no Mega-DOS syntax or annotations.

| Question | Governing rule |
| --- | --- |
| What does the compiler implement? | Target full C23. Track missing features, target choices and implementation limits explicitly in 09 Native tools. |
| Which checks apply? | C3 applies to every program. Use the techniques in C4 and C5 where useful. C1 identifies outputs that must pass C6. |
| What can run at a particular stage? | Use the [freestanding and hosted environment rules](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3096.pdf#page=27). Early boot can depend only on services and runtime support available at that point. |
| What crosses a public boundary? | Follow [04 A1](04-execution-abi.md#a1--calls-between-c-and-assembly). Passing a structure by value between C functions does not change the public C and assembly interface. |

### Clang source compatibility

**Initial design goal.** Keep Mega-DOS C and Objective-C sources usable unchanged with Clang and the appropriate Mega-DOS headers. Use [Clang’s language modes](https://clang.llvm.org/docs/UsersManual.html) with `-std=c23`, selecting C for `.c` and Objective-C with ARC for `.m`. Require no Mega-DOS language extensions. ISO C23 governs C. Record gaps in [Clang’s C23 implementation](https://clang.llvm.org/c_status.html) separately from limitations of the native tools.

Follow [Objective-C’s design as a superset of C](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/ProgrammingWithObjectiveC/Introduction/Introduction.html). Build on the full C23 language and add classes, protocols, messages and ownership semantics. Objective-C has [no formal written standard](https://gcc.gnu.org/onlinedocs/gcc/Standards.html). Use Clang’s documented Objective-C behavior, including its [ARC specification](https://clang.llvm.org/docs/AutomaticReferenceCounting.html), as the initial reference for these additions. Check shared declarations in both modes. Keep Objective-C declarations behind `__OBJC__` or in separate headers.

Use Clang as a development cross-check. Record the compiler version, target, headers, language flags and Objective-C runtime mode. Compare diagnostics and observable results for equivalent inputs. Source compatibility leaves the Mega-DOS ABI, runtime and library design independent. Both [offline rebuilds](09-native-tools.md#n5--proving-independence) must remain independent of a host compiler.

### Objective-C23 in the Executive

**Objective-C23** is the project’s name for Objective-C over C23. Keep ordinary C23 translation units usable alongside Objective-C services. Follow the [Executive base library boundary](10-executive-and-dos.md#objective-c-base-library) when choosing shared interfaces.

A service can use an [Objective-C protocol](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/ProgrammingWithObjectiveC/WorkingwithProtocols/WorkingwithProtocols.html) to express a local interface. Keep the client contract independent of the service language under [10 E1](10-executive-and-dos.md#interface-definition-language). Privileged code uses restricted C23 and assembly. Executive services and ordinary user programs in the bootstrap may use Objective-C23. A C client needs no Objective-C runtime.

**Naming preference.** Prefer descriptive names such as `FileOpen`, `StreamSlice` and `Readable` without a mandatory two-letter prefix. Resolve conflicting definitions within the same service at build time. Independent processes may reuse names.

**Automatic reference counting (ARC).** Executive Objective-C23 code must use ARC for local instance ownership. Define ownership at calls and returns. Preserve the new value before releasing the old one on strong replacement, including self-assignment. Clean up on failure as well as success. Avoid or explicitly break strong cycles. No tracing collector is required. Local cleanup may drop a handle. Only an explicit, authorized operation may publish edits under [08 D12](08-disk-and-recovery.md#d12--atomic-saves-by-default).

The [read-only ZIP service trial](10-executive-and-dos.md#a-read-only-zip-directory) tests this boundary. Two enumerators can retain the same archive view. Releasing one must leave the other usable under its own grant.

### Dynamic dispatch and method replacement

**Keep late binding.** An ordinary message must select the implementation for the receiver’s class at run time. Preserve subclass overrides, dispatch through a protocol, selector identity and the original receiver on a `super` send. For example, the same `[source position]` can return 5 for a `FileOpen` and 35 for a `StreamSlice` that adds 30 to `[super position]`. The compiler may inline or call directly only when it can prove the same observable behavior. See the [dispatch experiment](../../research/objc-runtime.md#what-the-linker-can-settle).

**Every Executive service must have fixed method bindings.** Resolve the permitted classes, methods and implementations at link time. Protect dispatch tables read-only after relocation, before service code runs. Prohibit adding, replacing or exchanging implementations (swizzling), including through linked libraries or initialization hooks. Omit mutation entry points from the Executive runtime and reject builds that require them. A lookup cache must give the same answers as the fixed tables. This rule applies even to services outside the C6 proof requirement.

**User development.** Reserve support for process-local method replacement and exchange in the full userland runtime. The bootstrap need not implement it. After an exchange, subsequent sends must observe the new binding even after earlier lookups or optimization. A saved implementation pointer still denotes the original function. Replacements must respect the calling convention and [ARC ownership of arguments and results](https://clang.llvm.org/docs/AutomaticReferenceCounting.html). Any selected critical build still has to prove all possible targets under C5–C6.

### Executive runtime and cleanup

**Proposed first runtime.** Statically link each service with the classes, protocols and library functions it uses. Start with typed sends and [local metadata queries](10-executive-and-dos.md#objective-c-base-library). A generated proxy implements each declared method directly. It works even if the bootstrap runtime omits a general fallback for unrecognized messages. Ordinary delegation to another receiver remains available.

Keep allocator, weak reference, autorelease and error-handling choices open. Measure startup, dispatch, metadata, caches, allocation and cleanup. Check the system library for implicit allocation, callbacks and re-entry into services before using it in a critical path. No framework or runtime ABI has been chosen.

**Proposed approach to destruction.** Prefer shallow ownership. A collection can own its storage directly even when it represents a deep tree. For a private chain, detach each successor before dropping its predecessor. A shared tail must remain intact for its other owners. The [Objective-C study](../../research/objc-runtime.md#how-deep-can-destruction-go) tests synchronous approaches. Measure time spent in cleanup as well as stack and storage use.

**For a selected critical service**, include all possible method implementations and runtime paths in the C6 proof. Include implicit releases, finalizers and field cleanup. Acyclic data alone cannot rule out recursive calls. A protocol describes a signature. It cannot certify that the set of receivers is complete. Reject an incomplete proof. For a service outside that set, test the same interfaces under load and exhaustion with normal stack charging and guards.

### Checks on restricted builds

C4 and C5 show ways to keep storage and control flow easy to analyze. They impose no general C syntax bans. The build must account for every possible call, reject prohibited cycles and prove every stack fits its budget. Check expanded macros and calls across translation units. Rewriting a call as a macro cannot evade a diagnostic.

### Usage guidance and examples

The examples below illustrate useful C23 behavior and tests for 09. They impose no additional language exclusions. In particular, the first headers we implement, the size of a structure used in a test and the features exercised by the first rebuild do not limit the language.

#### Integer types

Follow [A1](04-execution-abi.md#a1--calls-between-c-and-assembly). A byte is 8 bits, `int` is 32 bits, and `long`, pointers and `size_t` are 64 bits in the native x86-64 ABI. Keep the standard signed and unsigned integer types available.

| Role | Type | Example |
| --- | --- | --- |
| Stored or exchanged integer field | Exact-width type from `<stdint.h>` matching the format | A launch record carries a `uint32_t` handle even on a 64-bit machine. |
| Object size, byte count or array index | `size_t` from `<stddef.h>` | The number of bytes available in an arena. |
| Local arithmetic or status | An ordinary integer type with adequate range | A reader returns an `int` status. |

Check the range before narrowing a value. Converting a byte count to a 32-bit field must reject a value above `UINT32_MAX` before the cast. Decode fields at checked offsets. C structure padding never defines a disk format.

For example, a record writer can accept a native byte count and prepare a field for encoding. The caller provides a valid output slot. Failure preserves its previous value.

```c
#include <stddef.h>
#include <stdint.h>

static_assert(sizeof(uint32_t) == 4);

bool encode_count(size_t count, uint32_t *field)
{
    if (count > UINT32_MAX) {
        return false;
    }
    *field = (uint32_t)count;
    return true;
}
```

#### Constants and enumerations

Use typed constants for values such as `constexpr size_t max_records = 64;`. The same constant can supply an array bound and a check such as `static_assert(max_records <= UINT8_MAX);`. Includes, guards and simple build switches suffice for many base headers. Full C23 preprocessing remains in scope. A compiler targeting a small workspace can process one expansion at a time and diagnose exhausted resources.

An ordinary enum works for a parser’s internal state. A [fixed underlying type](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3096.pdf#page=126) makes the representation explicit in `enum opcode : uint8_t { op_read = 1, op_write = 2 };`. A value of 256 cannot be an enumerator in that declaration. The reader must still check each decoded byte. A value of 3 fits the type and names no operation.

#### Pointers, unions and structures

C23 supports [`nullptr`](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3096.pdf#page=69) alongside ordinary null pointer constants, including `0` and `(void *)0`. The example in C5 needs a valid callable target in every slot it uses.

A compiler token can use a general C23 union. In a layout test, a token held a one-byte kind and either a 64-bit integer or a text span made of two 32-bit fields. Apple Clang 21.0.0 targeting `aarch64-none-elf` gave 24 bytes per token with separate fields and 16 bytes with a union after the kind, including padding. At 4,096 tokens the difference is 32 KiB. Repeat this comparison with the actual compiler.

A pointer and a length make a useful example of passing and returning a structure by value. On AArch64 the pair occupies 16 bytes. Test it with enough argument registers and again with just one register remaining under [AAPCS64 sections 6.8–6.9](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst). The pointer still borrows the same storage. Copying the structure confers no additional ownership.

## C3 · Control flow and hostile inputs

Keep ordinary `for`, `while` and `do … while` loops. The bootstrap compiler accepts a service loop that runs for the life of a process. Production analysis examines loop bounds and progress. The native tools need no proof that a loop terminates. For restricted builds, C6 still requires a bound on the stack space held across iterations.

A request handler must still defend itself against hostile input. Check lengths, indices and rights before use. Validate arithmetic before forming a pointer. For a range of `length` bytes at `offset`, first check `offset <= size`, then `length <= size - offset`. When a sender can change shared data, work from a stable copy of the fields checked or hold suitable protection through use. Keep these checks active in release builds.

**Checked arithmetic.** Support [`ckd_add`, `ckd_sub` and `ckd_mul`](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf#page=326) from `<stdckdint.h>` for every eligible combination of two operand types and a destination type. All three may differ in width and signedness. Include signed and unsigned `char`, `short`, `int`, `long` and `long long`. Reject plain `char`, `bool`, enumerated types and bit-precise integers in these roles.

Compute as if the operands retained their mathematical values. Test representability in the destination type. For example, subtracting unsigned 2 from unsigned 1 into an `int` produces −1 with no overflow. The same operation into a `uint32_t` stores `UINT32_MAX` and reports overflow.

The macros return `true` on overflow and still write a wrapped result. Compute into a temporary when failure must leave existing state intact. For example, check `ckd_mul(&bytes, count, width)` before reserving storage. Even a representable result must fit the remaining arena capacity.

For example, a reader following links in a table of `max_records` entries can reject a chain that would visit a 65th record. Check each index before reading. A two-record cycle then fails with a small counter and no visited set. The service can accept its next request.

## C4 · Allocation and failure

Prefer bounded pools and arenas for privileged storage and other predictable workloads. Identify the owner, capacity and lifetime. A pool returns individual slots to use. An arena reclaims its allocations together on reset. No reference may survive release or reset. Callers must handle failure. An allocator promising a bounded pool must never silently fall back to a general heap.

[01 Jobs and memory](01-jobs-and-memory.md) governs the job’s resident minimum and committed maximum. An Executive service’s request arena can fill even when the job has spare pages. An approved increase can fund another arena. Protected temporary space and purgeable caches remain optional. Both reference workloads must work when all extras and increases are denied.

An explicitly fallible operation can reject work before making changes. If an application needs an allocation to continue and cannot obtain it, [terminate that process](01-jobs-and-memory.md#when-an-application-runs-out-of-memory). Keep fault handling independent of heap allocation.

This example reserves a byte range in an existing buffer. The owner supplies a valid arena and a separate output slot. Its policy rejects empty requests. Failure leaves both the cursor and output unchanged.

```c
#include <stddef.h>

struct arena {
    size_t capacity;
    size_t used;
};

int reserve_bytes(struct arena *a, size_t count, size_t *offset)
{
    if (count == 0 || a->used > a->capacity ||
        count > a->capacity - a->used) {
        return -1;
    }
    *offset = a->used;
    a->used += count;
    return 0;
}
```

Account for alignment and metadata before reserving storage for typed objects. For `n` elements of positive size `width`, check `n <= available / width` before multiplication. Keep enough space to report exhaustion and release acquired resources.

## C5 · Typed, immutable dispatch

Prefer typed, immutable dispatch tables with known targets for privileged code. For restricted builds, any indirect call must have a complete, verifiable target set. This applies equally to function pointers, callbacks and Objective-C sends. A callback with known targets can qualify. An unchecked address from a requester cannot. Keep immutable tables read-only after relocation on protected mappings.

**Proposed form.** Use a file-local array of constant pointers and call directly through a checked index. Here the caller supplies a writable destination of the stated length. Each reader borrows it under A1.

```c
#include <stddef.h>
#include <stdint.h>

typedef int reader(uint8_t *dst, size_t length);

extern int read_disk(uint8_t *dst, size_t length);
extern int read_image(uint8_t *dst, size_t length);

static reader *const readers[] = { read_disk, read_image };

int read_from(size_t source, uint8_t *dst, size_t length)
{
    if (source >= sizeof readers / sizeof readers[0]) {
        return -1;
    }
    return readers[source](dst, length);
}
```

Both readers belong to the call graph. Removing `const` makes the slots writable. A restricted build must then account for all assignments that can reach the call. Reject a call whose targets cannot be established.

## C6 · Recursion and assembly

Privileged code must never recurse, directly, indirectly or through a tail call. The current C6 proof also rejects cycles in explicitly selected critical programs. Executive services outside that set may recurse. The native tools must check the complete set of possible calls in each restricted program unit. Separate translation of every file can succeed while the link still fails.

[Design #24](https://github.com/Mega-DOS/Design/issues/24) applies at build time to the [C1 roster](#stage-0-critical-components). Require the checks before publishing each restricted output, whether built interactively or in continuous integration. Ordinary programs, including the checker itself, may use recursion. Keep the proof records out of the loaded image. Launch requires no proof checker.

1. **Check whole selected objects (Q150–Q152, Q163).** Apply [N2 selection](09-native-tools.md#selecting-objects-and-library-members) first. Check every definition in each direct object and selected archive member, including unused and optimized-away routines. Collect source calls before optimization. Preserve inlined dependencies and combine them with generated calls, tail transfers, assembly and synchronous callbacks in one graph.
2. Verify a complete set of possible targets at each site. A conservative superset is acceptable. Check every included alternative, even if that causes refusal. A signature or an unchecked declaration cannot close an indirect call. Exclude an erased edge only with [evidence that its target lies outside the selection](09-native-tools.md#which-calls-survive-selection). Reject missing targets or incompatible evidence.
3. Reject every cycle and identify a path. If `read_image` calls `read_from`, report `read_from → read_image → read_from` even when a test only selects `read_disk`. Two readers calling the same leaf are legal.

If optimization erases `A → B` but B is selected and a generated cleanup calls back from B to A, reject the combined cycle. Each graph alone would miss it. A recursive debugging helper in the same object fails even if unused. Put it in a separate unselected member to exclude it. An unused, nonrecursive helper still needs valid evidence, but adds no stack cost to an entry that cannot reach it.

For example, a restricted parser can push one record per open parenthesis and diagnose the first push beyond capacity. A compiler in ordinary userland may instead use recursive descent. Test its peak memory and handling of excessive nesting on the reference machine.

**Future exception for a selected critical service.** No exception to this proof rule is currently authorized. A proposal for a specific critical Executive routine would need a compelling reason to prefer recursion over iteration, a statically provable maximum depth on every path and a bound on the total stack at that depth. It must explain how the native tools would enforce both limits and test the boundary with hostile inputs. A depth argument alone grants no permission to recurse. The stack requirement below would still apply.

### Static stack bounds

For every restricted program unit, the build must establish a finite, conservative upper bound in bytes for every execution stack before publishing the image. **If the verifier cannot establish a bound, the build fails.** This includes assembly and imported code. At [the bootstrap service boundary](#assembly-contracts) prove all Mega-DOS use of the supplied stack. All threads, including ordinary user threads, still receive the allocation and guard protection described in [04 A5](04-execution-abi.md#stack-allocation-and-guard-pages).

An acyclic call graph bounds call depth. It cannot establish the size of a local array or the stack needed for interrupts. A variable-size local object is permitted when the tools can prove its maximum contribution to the frame on every path. A measured high-water mark or an unchecked size declaration cannot supply that proof. [09 N3](09-native-tools.md#required-stack-bounds) defines the link check.

**Balance (Q167).** Check the stack pointer and live saved state through every path, including joins, loops, inline assembly, failure exits and restoration after a switch. A loop that takes and returns 16 bytes each iteration needs 16 bytes for that operation regardless of iteration count. Retaining 16 bytes per pass needs a verified bound (128 bytes for eight passes) and a matching unwind. Check alignment at each call and entry and the required stack and register state at each return. Reject unbounded growth, corruption of a parked frame or an unproved transition. A proof of termination is unnecessary for a balanced loop.

**Asynchronous entries (Q154–Q155).** Hardware interruption can re-enter a suitable routine without creating a synchronous call cycle. Check that interrupted state survives and the routine permits such use. Bound every allowed overlap using [N3](09-native-tools.md#interrupts-and-stack-switches). A callback made before an operation returns remains a synchronous edge.

### Assembly contracts

**Q89–Q92.** Declare each routine’s execution contract individually. Include a matching C prototype where applicable, permitted entries and exits, possible transfers, register obligations and verified stack costs. Ordinary procedures, interrupt entries, firmware bridges, context switches, process starts and kernel starts have different obligations. A single adapter file can contain transitions in both directions.

Check instruction privilege, required processor features, permitted instruction families and the execution environment. For example, a board or CPU component can have permission to mask interrupts while a ring 3 printer driver cannot. Check direct branches and tail transfers against their declared targets. Require explicit accounting for indirect transfers. A synthetic processor-fault test can deliberately select a separate testing mode. Keep normal hardware enforcement in effect.

In restricted code the tools must understand and check every executable instruction, including inline assembly. Raw byte directives cannot bypass the checks. Data directives remain available in appropriate data regions. Keep ordinary application assembly flexible. See [09 N3](09-native-tools.md#proposed-assembler-directives-and-coff-records) for the evidence accompanying an object.

The [A3 bootstrap adapter](04-execution-abi.md#preparing-to-leave-firmware) exposes each permitted operation through a named assembly entry with a fixed prototype. Check the service source, slot, calling convention, argument conversion, stack alignment and home space, saved registers, return address, status handling and failure transfers. Reject arbitrary targets, undeclared calls, callback registration and operations that can re-enter Mega-DOS, even with a known callback target.

**Firmware stack (Q145).** Rely on conforming firmware to run its own services on the platform stack under the specified entry and call conditions. Identify the provision and assumptions for each supported platform. Keep the stack mapped and charged until switched away. Bound all Mega-DOS use from entry through the call instruction, parked frames, permitted local nesting, return, retries, stop paths and the final switch. Check that the declared budget fits the provision for the caller. Service internals are a platform dependency outside this proof. Do not assign them a zero-byte frame or require a vendor call graph. Apply the full native proof to all linked helpers and to all code after successful exit.

**Terminal transfers (Q156).** Check the normal and panic entries of the [machine monitor](07-microkernel-and-hal.md#machine-monitor), including its emergency stack. Follow a tail jump to its callee. A jump instruction or a declaration such as `_Noreturn` alone cannot end a proof. Require the [verified exit contract](09-native-tools.md#interrupts-and-stack-switches) through the last transfer instruction. On image `go` check the incoming kernel independently. On raw-address `go` the operator owns execution after the transfer. Submission remains destructive in either case. `run` retains its ordinary launch and protection requirements.

## C7 · Enforcement and compiler selection

| Stage | Responsibility |
| --- | --- |
| Native translation | Distinguish language diagnostics, implementation gaps and target-specific violations. Preserve source locations through Objective-C translation and include compiler-generated calls in proof records. |
| Assembly | Validate each routine’s declared entry, instructions, stack and transfers. Report the offending instruction, contract and requested role. |
| Native link | Check ABI compatibility and symbol resolution for all builds. For restricted outputs, also check all possible calls, reject cycles and prove every stack fits its budget, including interrupt nesting. Identify the offending entry, object or path. |
| All running code | Validate inputs, check allocation and operation results, preserve ownership and handle exhaustion. Exercise these paths with malformed data and injected failures. |
| Supplementary production analysis | Cross-check the native stack bounds against observed usage. Examine loop progress, arithmetic, concurrency and references retained after arena reset. Run more expensive tests on larger machines. |

Both offline generations must enforce every check applicable to the output. A userland checker may recurse internally while rejecting recursion in a microkernel input. Missing inputs, skipped checks or exhaustion during checking must fail the build and preserve the last working output. The tools may use bounded memory and temporary disk files. Charge the entire workstation against the [P1 budget for the workload](02-reference-machine.md#p1--two-workloads-to-demonstrate), including the checker.

[09 N4](09-native-tools.md#n4--the-native-c23-compiler) defines the roles of the Stage 0 compiler, the native C23 compiler and the independent references. Use the N4 evidence table for each native generation. An independent reference result cannot substitute for the checks on the actual output.

Report C23 and Objective-C23 coverage separately from the two Stage 1 offline rebuilds. A successful rebuild establishes self-hosting for those inputs. Record any missing standard behavior as implementation work. If a missing facility prevents a required build or check, that build fails. Neither a compiler limitation nor the order of implementation creates a new restriction.

### Stage 1 language evidence

Follow the [upgrade sequence](09-native-tools.md#adding-a-language-feature) for each addition. In both generations compare the expected diagnostic or run result with the observed one. Keep cases for features absent from the current sources. Record target choices, limits and remaining gaps for each language. The cases below sample the coverage required to support a claim about a feature. Passing this sample alone cannot establish full language coverage.

| Report | Evidence |
| --- | --- |
| C23 | Valid and invalid declarations, preprocessing, conversions and checked arithmetic, executable layout and call tests, and ordinary versus restricted builds. Include 06-I–P. |
| Objective-C23 | Repeat shared header and C23 tests in Objective-C mode. Test classes, protocols, late dispatch, ARC ownership on return and replacement, failed construction and destruction. Include 06-T, 06-U, the native half of 06-V and 06-W. Run the 06-V host comparison separately. |
| Libraries and environment | Inventory the headers, runtime helpers, generated bindings and services each case required. Record hosted library and framework coverage separately. None of these tests requires Foundation, C++ or POSIX compatibility. |

**Reproducing the arithmetic test.** For each type combination in 06-L, start with four operand pairs. Use the maximum of each type, the left minimum with the right maximum, one with negative one (positive one for an unsigned right operand), and the left minimum with zero. This gives 12,000 cases. Compute the exact mathematical result independently, test it against the destination range and compare the low destination bits even on overflow.

## Acceptance cases

Use a restricted build for C6 proof tests unless the case specifies another target.

| Case | Exercise | Required observation |
| --- | --- | --- |
| 06-A · C1–C2 | Compile the C examples in freestanding C23 mode and with the native tools for A1. Repeat the ABI checks with a 32-bit `long`. | The same source works on the matching target. The incompatible data model fails before linking. |
| 06-B · C3 | Run a service loop over a valid 64-record chain, a cycle, an invalid index and a new valid request. Try a length that would wrap on addition. | The loop compiles without a bound annotation. Invalid requests fail before unsafe access. The final request succeeds. |
| 06-C · C4 | Start with 4 of 16 bytes used. Independently request 12, 13 and `SIZE_MAX` bytes. Deny all extra memory. | Exact fit returns offset 4. Both failures preserve the original cursor and output. |
| 06-D · C5 | Select each reader, then index 2. Try a callback with two known targets, then a call with an unresolved target. | Both readers work. The bad index calls neither. The proof covers both known destinations and fails on the unresolved one. |
| 06-E · C5–C6 | Try a direct tail call to self, a cycle through a selected archive member, a table cycle and a return path through assembly. Then share a leaf without a cycle. | Each cycle fails with a path. The shared leaf passes. An unselected archive member adds no calls. |
| 06-F · C3–C4, C6 | Use a restricted parser to process valid input at the declared nesting limit, then one level deeper. Retry the first input. | One useful error at the limit violation. No stack overrun, leaked workspace or damage to earlier output. The retry succeeds. |
| 06-G · C6–C7 | Remove one assembly target description, then exhaust the checker workspace in a separate run. | Both builds stop before replacing the working image. The failed check is identified. |
| 06-H · C1, C5, C7 | In both offline generations, use a callback whose destinations the checker cannot establish. Try an ordinary tool, an unselected Executive service and a critical driver selected for a proof. | The first two builds need no proof. The critical build rejects the unresolved edge in both generations. |
| 06-I · C2–C3 | Call `encode_count` with `UINT32_MAX`, then `(size_t)UINT32_MAX + 1`. | The first call stores the maximum. The second returns `false` and leaves that field unchanged. |
| 06-J · C2–C3 | Use `max_records` for a fixed array and an assertion. Compile a local enum and the C2 opcode enum. Try a new enumerator of 256, then decode byte 3 with the original reader. | The array has 64 entries. Both enum forms compile. The compiler rejects 256. The reader rejects 3 before dispatch. |
| 06-K · C3–C4 | Use `size_t` operands to add one to `SIZE_MAX`, subtract one from zero and multiply `SIZE_MAX` by two. Try a representable product one byte larger than the free space. | Each overflow is reported. The last multiplication succeeds and the reservation fails. None of the four requests advances the arena cursor. |
| 06-L · C3, C7 | Exercise all 3,000 combinations of three operations and ten standard types in each of three positions. Include negative operands, limits, narrowing and widening. Stream the cases in batches. | Both the overflow flag and stored value agree with independent mathematical results for each case. No large test table needs to reside in RAM. |
| 06-M · C2, C5 | Compile a union with no tag and the token layout example. Compare an object pointer with `nullptr`, `0` and `(void *)0`. Use each to initialize a nullable pointer. | Both unions compile. All three comparisons agree. All three initializers are valid. Never call through the null value. |
| 06-N · C2–C3, C6 | Include a guarded header twice. Toggle a build switch. Use a function-like macro to call `ckd_add`, then a macro that expands into a recursive call. | The guard and switch work. The first macro passes. The restricted build identifies the cycle in the second case. |
| 06-O · C1–C2, C5–C7 | Compile a recursive function and a writable table with a proven finite set of call targets as ordinary C23, then in a privileged build. Repeat with iteration. | Ordinary C23 accepts both examples. The privileged build rejects the cycle. The iterative replacement passes with all targets accounted for. |
| 06-P · C2 | Pass and return a pointer-length structure between independently compiled C functions on x86-64. Repeat with the last argument registers occupied. | Argument placement, return storage and stack alignment agree with the selected native convention. Both fields survive each call. |
| 06-Q · C1–C3, C6–C7 | Select a critical Executive service for a proof. Link its loop with the temporary frame released on each iteration. Then allow the stack to grow across iterations without a proven limit. Repeat in both offline generations. | The bounded version passes without a termination proof. The second link fails with a path to the growth site and preserves the working image. |
| 06-R · C6–C7 | Build a recursive routine with a proven depth of two in the microkernel and in an Executive service selected for a proof. Replace it with a bounded iteration. | Both recursive builds fail under the current profile even if the frames fit. The iterative replacements pass. |
| 06-S · C1, C4–C7 | Use a recursive parser with callbacks and heap storage in a compiler. Link the same helper into the HAL, then an unselected Executive service. | The HAL rejects recursion even in imported code. The tool and service may use the helper subject to available memory and normal failure checks. |
| 06-T · C1–C2, C5–C7 | Build an Objective-C23 receiver with two permitted implementations in a selected critical service. Omit one runtime edge and then add an unbounded dispatch path in separate attempts. Repeat for an unselected service. | The critical link needs complete target coverage and stack bounds. Neither incomplete attempt can publish. No proof is required for the unselected service. |
| 06-U · C2, C6–C7 | In a selected critical service, let an implicit release call the same destruction path through a strong field. Try again with a loop and a complete acyclic proof. Exercise cleanup after partial construction and with a shared tail. | Reject the cycle even when the test list is short. The proven loop fits its budget, releases each exclusively held instance once and leaves surviving owners’ links intact. |
| 06-V · C2, C7 | In each offline generation build the [C client and Objective-C provider](../../scripts/probe-base/README.md) using the native tools. Exercise their shared header in both modes. As a separate development check, use Clang on the same sources. | Both generations agree on fields, results and failures without host tools. Record any differences in the separate comparison and identify gaps by compiler. |
| 06-W · C2, C5–C6 | Send `position` through one protocol call site to the open and slice with optimizations enabled. Try linking an initializer that exchanges the methods into both a critical and an ordinary Executive service. | The valid builds return 5 and 35. Both reject the exchange. The tables are read-only before the first initializer runs. |
| 06-X · C2 | When userland supports swizzling, warm the lookup cache, save the slice implementation and exchange it with a compatible method returning 99. Repeat the original send in a second process. | The first process sees 99 through a fresh send and 35 through the saved pointer. The second process still sees 35. |
| 06-Y · C1, C6 | Select a critical early driver. Try C23 and Objective-C23 builds with complete evidence, then omit an ARC cleanup target or require a runtime file on the disk the driver serves. | Either language is eligible. The missing edge fails the proof. The unavailable file fails the startup inventory check. Both failures leave a usable build. |
| 06-Z · C1, C7 | In each generation build a feature probe unused by DOS. Inject a missing diagnostic and, separately, a leak on partial construction of the first Objective-C service. | The corresponding language test fails even if DOS boots. Report the responsible tool or runtime and preserve the working set. |
| 06-AA · Stage 0 | Link an unbounded recursive helper first into the ordinary compiler, then into each critical output. Stop the serial driver and console service and request BREAK on an armed machine. | Ordinary compilation permits recursion. Each critical link rejects the unbounded path even in a cross-build. The HAL and machine monitor still accept BREAK and report the failure. |
| 06-AB · C1, C6 | Audit all three path 5 outputs. Omit a bridge cost, assembly target, nested handler, parked frame, emergency path or driver helper in separate builds. Exceed an exact budget by one byte without changing page count. | Identify the affected path and reject each deficient build before publication. A complete exact fit passes. Preserve the last working outputs and evidence. |
| 06-AC · C1 | Retire the loader. Exercise the monitor, a fresh isolated NVMe read, cleanup and image replacement. Substitute a callback into the loader or executable kernel mapping of the embedded driver. | No firmware call or live loader dependency. Charge both driver copies while live. Reject each substitution. Require actual guest evidence separately. |
| 06-AD · Stage 0 | Apply the [removal test](#removing-a-component) one dependency at a time, including generated and linked support. Repeat 07-AR without the Monitor job. Stop scheduling for BREAK. Restore scheduling and repeat the read without any writable extensions. | Identify the first unavailable operation. Independent diagnosis survives the loss of user processes. No service substitute, hidden polling path or implicit write authority. |
| 06-AE · C1, C6 | Omit the file verifier’s failure edge, the shared client’s save path, the volume service’s recovery stack and the optional pager’s blocked I/O support in separate proofs. Test the separate ordinary RAM service. | Refuse each incomplete critical build. Report the affected entry and preserve prior evidence. The ordinary service needs no C6 proof while separate and free of these duties. |
| 06-AF · C4, C6 | Replay the [ordinary compiler and critical boot cases](../../research/memory-targets.md). Try an exact fit, one unit over and a size overflow. Raise the planning estimate and supply only a sampled peak for a missing stack bound. | Refuse invalid sizes before allocation. Keep partial streams private and retry from intact inputs. No estimate enlarges a buffer. Reject the unproved critical link before publication and preserve the working output. |
| 06-AG · C1, C6 | For a named loader service retain the platform contract and all local evidence. Then drop the entry assumption, omit the bridge’s home space, register a known callback or issue another boot service call after success. | Accept the boundary without vendor frames only in the first case. Reject each variant and preserve the previous output. |

**Next evidence.** Build representative loader, parser and service routines. Measure the cost of the largest inputs and identify which missing C23 facilities in the native compiler block each input. Evaluate a new restriction only if a specific risk or cost warrants it under ADR 0002.
