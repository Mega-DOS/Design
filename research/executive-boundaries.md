# Where should the Executive boundaries fall?

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

Research for [MD-Design #38](https://github.com/Mega-DOS/MD-Design/issues/38). The [Executive job](../docs/specs/08-disk-and-recovery.md#d6--services-in-the-executive-job) groups independently protected services. The compiler experiment uses both current CPU targets. The directory layout and performance tests remain proposals.

**Build and test one Executive release. Link each service separately and run it in its own user process.** Put all those processes in one job with a common memory guarantee. Share small libraries when the caller already has all the authority the operation needs. Start with one compatible system snapshot and a matching machine state. Independent service upgrades can wait.

Imagine a JPEG reader failing while the editor saves `SRC:COPY.C`. The reader and the file service may have arrived in yesterday’s update. There is no reason the thumbnail decoder should have access to the file service’s pending saves. In [08 D6 and case 08-J](../docs/specs/08-disk-and-recovery.md#d6--services-in-the-executive-job), the user can lose the thumbnail while ordinary file I/O continues. That is a concrete reason to keep the microkernel.

MD-Core already separates packaging from privilege. The Q35 build [links the NVMe driver separately](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/tools/build.py#L285-L315) and carries its code as bytes inside the EFI image. The [x86-64 port](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/hal/x86_64/execution.c#L95-L102) copies those bytes into a user program page. One download can contain several independently linked programs.

## Which things change together?

| Question | Proposed unit | What enforces it |
| --- | --- | --- |
| What can another program ask for? | A versioned interface, potentially with several providers | [IDL and generated bindings](../docs/specs/10-executive-and-dos.md#interface-definition-language), plus receiver checks on each request |
| What code enters one executable? | A service and its selected library members | [COFF link inputs](../docs/specs/04-execution-abi.md#a2--object-files-static-libraries-and-program-units) and an audit of the symbols they reference |
| What dies when a worker fails? | The process instance, including its other workers | [Kernel teardown](../docs/specs/07-microkernel-and-hal.md#worker-loss-and-service-teardown) and [service recovery](../docs/specs/10-executive-and-dos.md#e5--when-a-service-fails) |
| What shares a budget? | The Executive job | [One guarantee, separate mappings and grants](../docs/specs/08-disk-and-recovery.md#d6--services-in-the-executive-job). Charge work on a client’s behalf to its sponsor where required. |
| What gets accepted or rolled back? | A compatible release and state checkpoint | [Trial boot and confirmation](../docs/specs/05-boot-policy.md#b4--confirm-only-the-running-attempt) and [fallback](../docs/specs/05-boot-policy.md#b5--fallback) |

Restarting the same approved service after a fault, installing a new version at boot and updating a running process in place are three different promises. On restart, close failed endpoints, reconcile external effects, issue fresh grants and reject stale handles. A lost save reply still needs its [save receipt](../docs/specs/08-disk-and-recovery.md#save-receipts). On update, test the whole selection. A [static library fix](../docs/specs/10-executive-and-dos.md#exploring-a-system-view-across-snapshots) reaches existing programs only when their linked copies are replaced.

### A job for the Monitor

Once the system can schedule processes, a Monitor client could have its own job alongside the Executive. Its budget, grants and cancellation lifetime would be independent. Test that ending either job leaves the other’s independent grants intact and revokes access derived from the job that ended under [J2–J4](../docs/specs/01-jobs-and-memory.md#j2--delegation). A job name confers no machine authority.

The [Stage 0 machine monitor](../docs/specs/07-microkernel-and-hal.md#machine-monitor) has to diagnose failure before the first process exists and regain control with ordinary scheduling suspended. Keep that privileged entry and emergency path available independently of any later Monitor job. The split of commands between the two remains a design question.

## How much of a microkernel survives?

**Separate services.** A failed decoder cannot write the file service’s private memory. The kernel can stop and revoke just that process. This still leaves dependencies. A file service that needs a dead storage driver can stall, and a driver with wide disk access can damage persistent data. [K7](../docs/specs/07-microkernel-and-hal.md#k7--recovery-or-system-stop) calls for a stop when integrity cannot be assured. Isolation bounds the damage a component can do with its memory and grants.

**One user-mode Executive.** The kernel still protects its own accounting, grant tables and scheduling, and can stop the whole Executive. This is a meaningful microkernel design. The cost is that a decoder, a file server and a supervisor in the same process share writable state and the process’s authority. Under [K5](../docs/specs/07-microkernel-and-hal.md#worker-loss-and-service-teardown), losing one worker would now end them together. Recovery would require an independent supervisor or bootstrap path outside that process.

**One privileged Executive sharing kernel memory.** Direct calls could remove some message transfers, address-space switches and scheduling work. A bad pointer could also change the very state used to decide whose memory to revoke. Our [Q35 ring experiment](x86-protection.md#what-the-guest-actually-did) already found that a store through the same supervisor mapping changed the queue in rings 0, 1 and 2. The design would retain a useful division of source responsibilities. It would give up independent enforcement against the Executive.

Putting services there would reopen [ADR 0007, Let drivers exercise grants directly in hardware](../docs/adr/0007-hardware-enforced-grants.md), [ADR 0011, Keep waiting in the kernel and machine state in the port](../docs/adr/0011-kernel-boundary.md) and [K1](../docs/specs/07-microkernel-and-hal.md#k1--what-stays-in-the-kernel). There is a language cost too. [ADR 0004](../docs/adr/0004-executive-languages.md) admits full C23 and Objective-C23 with ARC in services. [C1](../docs/specs/06-base-languages.md#c1--what-the-bootstrap-must-build) requires restricted C and a stack proof across privileged code. An ordinary service could need a rewrite before it could be linked there.

## What other systems put together

### One build with separate protection domains

The [seL4 Microkit 2.4.0 manual, Introduction and Overview](https://docs.sel4.systems/projects/microkit/manual/2.4.0/#overview) describes a build that combines individual programs into one bootable image on Arm and RISC-V. On x86-64 the loader takes two ELF images, the kernel and an initialiser. In either layout each [protection domain](https://docs.sel4.systems/projects/microkit/manual/2.4.0/#protection-domains) has a hardware-enforced address space. The system description specifies which memory regions and channels connect the programs.

Microkit also limits entanglement. A synchronous [protected procedure call](https://docs.sel4.systems/projects/microkit/manual/2.4.0/#protected-procedures) can go only to a higher-priority domain. Following those calls can never lead back to the caller. Microkit assigns resources at startup. For a workstation with [on-demand services](../docs/specs/10-executive-and-dos.md#proposed-resident-services), the useful question is whether a service can be waiting for its own activation or reply through a chain of peers.

### One address space and a choice of privilege

The [Windows Executive](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/windows-kernel-mode-executive-support-library) puts object, memory, process, I/O and configuration managers in `Ntoskrnl.exe`. Each exports its own routines. All run in [kernel mode](https://learn.microsoft.com/en-us/windows-hardware/drivers/gettingstarted/user-mode-and-kernel-mode#kernel-mode) in a common virtual address space. A bad store through a pointer can corrupt another manager’s state even if the build checks every intentional call.

[QNX OS 8.0, Process Manager](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/proc.html) pairs the process manager and microkernel in one module, `procnto`, sharing an address space. Threads in that module still cross a privilege boundary through the ordinary kernel interface. Other [resource managers](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/resource_WHATISRESMGR.html) can run as separate processes.

Follow QNX’s [serial port example](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_ClientSide.html). Opening `/dev/ser1` involves both the process manager and the serial resource manager. The resulting descriptor lets each write go straight to the latter. [Mega-DOS E4](../docs/specs/10-executive-and-dos.md#proposed-object-manager) offers the same economy. Once the editor has its open, the object manager can stay out of every read. Merging it with the file service would save no lookup on those reads.

### One user-mode server above a microkernel

In [Härtig and colleagues’ L4Linux, §4.2](https://os.inf.tu-dresden.de/papers_ps/sosp97.pdf#page=4), one user-mode server provided Linux services. L4 retained control of hardware page tables. The server acted as pager for the [Linux applications](https://os.inf.tu-dresden.de/papers_ps/sosp97.pdf#page=5) and could determine their mappings. This distinction matters for Mega-DOS. A microkernel can protect its own enforcement machinery from a combined Executive. Applications still have to trust that Executive with everything its grants let it change.

**What did moving a server actually save?** On a 133 MHz Pentium with 64 MiB of RAM, the authors repeatedly called `getpid` in a tight loop. With Mach, MkLinux took 14,710 cycles per call with its server in user mode and 2,050 with it in the kernel. With L4, the user-mode L4Linux server took 526 cycles via the shared library. Native Linux took 223. Rebuilding the Linux server took 6–7% longer on L4Linux than on native Linux, and L4Linux beat both MkLinux configurations. See [§§5.1–5.3, Table 2 and Figure 7](https://os.inf.tu-dresden.de/papers_ps/sosp97.pdf#page=7).

Only the two MkLinux runs compare placement on the same microkernel. The L4 comparison also changes the kernel, port and Linux revision. These results give no estimate for splitting a Mega-DOS service. They show why a short call and a complete build both belong in the comparison.

### Can the compiler provide isolation?

[Microsoft’s Singularity](https://www.microsoft.com/en-us/research/project/singularity/) ran distinct processes in one privileged address space. Its compiler and runtime enforced memory and type safety, controlled communication and prohibited arbitrary sharing. A list of permitted headers in a C build cannot provide those guarantees.

The authors varied placement for the same client, file system and disk driver. In [WebFiles, §4.2.1 and Figure 5](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/osr2007_rethinkingsoftwarestack.pdf#page=9), relative to a shared kernel domain with paging minimized, isolating the client in user mode cost 33% more elapsed time. Giving all three separate user domains cost 37.7% above that **same** baseline. The last split added about 3.5% over the client-only configuration (1.377 / 1.33). The workload was deliberately heavy on IPC. Quoting 37.7% as the cost of separating a file service from its driver would charge that choice for changes already made.

### Replacing all services together

Giuffrida, Kuijsten and Tanenbaum report replacing every OS process, including the update manager, in one live transaction in PROTEOS, a research system derived from MINIX 3. Their prototype had eight drivers and fourteen servers. They brought each affected process to a safe stopping point in sequence, transferred state in parallel and provided rollback on failure. Changes to persistent formats could still need programmer assistance. See [*Safe and Automatic Live Update for Operating Systems*, §§4.5–4.6, 5 and 6](https://www.minix3.org/docs/conf/asplos-2013.pdf).

For Mega-DOS, selecting a complete Executive at the [next trial boot](../docs/specs/05-boot-policy.md#b2--stage-and-arm-one-trial) avoids transferring live opens and blocked calls between versions. The new system still needs to understand recovery records on disk. After a service failure [E5](../docs/specs/10-executive-and-dos.md#e5--when-a-service-fails) lets clients discard stale handles and check uncertain saves by ID. Transparent live replacement would also have to explain how a call already in progress reaches exactly one outcome across the change.

## Applying this to MD-Core

**Split by authority and failure.** A service earns its own process when it holds distinct grants, parses untrusted material that other services need to survive, or must remain available while a peer restarts. Keep functions together when they maintain one invariant under the same authority. A file service can implement Readable, Seekable and Writable on one open. Splitting each operation into a different process would make several parties coordinate the [same cursor](../docs/specs/10-executive-and-dos.md#opens-and-delegation).

Use a library for work a caller can safely perform with what it already holds. The current [renderer](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/display/text.h) needs a validated pixel surface and a font. Moving it to `executive/lib/display/` gives it no power to map a framebuffer. Any copy linked into the privileged image must pass that image’s checks. A future console service that grants access to a terminal has a different job.

### Public and private includes

Give `hal/`, `microkernel/`, `executive/`, `drivers/` and `monitor/` the same convention. Here is a possible Executive once the first two services exist. Add directories as the code arrives.

```text
executive/
├── docs/
├── include/
│   ├── public/md/executive/     C interfaces for approved clients
│   └── private/                Only for the owning build target
├── idl/                        Versioned service operations
├── lib/
│   └── display/
├── services/
│   ├── file/
│   │   ├── docs/
│   │   ├── include/private/
│   │   └── test/
│   └── console/                Same convention
└── test/                       Tests spanning the Executive
```

Public means an approved caller may compile against the interface. It grants no runtime rights and promises no perpetual ABI. Give each target the public roots it needs and only its own private root. For example, the display library can publish `<md/executive/display.h>` without exposing any file service declarations. Avoid a repository-wide include path or a blanket `executive/include/private/` path for every service. Add `tools/` only for local tools.

For calls to another process, keep one source of truth in [IDL](../docs/specs/10-executive-and-dos.md#interface-definition-language). Generate client declarations, client code and server dispatch into the build tree as [09 requires](../docs/specs/09-native-tools.md#generating-service-interfaces). Link the client with the binding. Only the server links its implementation. Keep process-local pointers, Objective-C classes and dispatch details inside the process. The receiver checks the invoked grant and request even if a client bypasses the binding.

### A compiler and linker experiment

At [MD-Core 4396282](https://github.com/Mega-DOS/MD-Core/tree/439628222cadf7b34fa2d9222be6575455d88123), Clang’s `-MM` output for **9 of the 14** [portable C units](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/tools/guest_sources.py#L9-L24) named a project header outside the unit’s top-level directory on each CPU. This counts direct and transitive includes once per source, including legitimate contracts. Reproduce with each [CPU’s compiler and flags](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/tools/ports.py#L25-L40) plus `-MM <source>`, resolving paths before comparing roots.

For example, [Process](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/microkernel/process.c#L8-L10) includes the monitor’s [whole buffer API](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/monitor/buffers.h). It uses a reservation ID, [append and read](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/microkernel/process.c#L88-L126). Give the Stage 0 adapter just those operations. Keep naming, dropping, exporting and deciding completeness private to the monitor. Exclude the adapter from a consumer kernel under [K1](../docs/specs/07-microkernel-and-hal.md#machine-monitor).

I tested two small C files in a temporary directory with Apple Clang 21.0.0 (clang-2100.5.3.3) and Zig 0.14.1’s [LLD](https://lld.llvm.org/windows_support.html) 19.1.7. The provider defined `int file_private(void)` returning 7 and `int read_public(void)` calling it. The client’s `int entry(void)` called one of them. Only `file/api.h` declared the public call. Only `state.h` declared the other.

For each of `x86_64` and `aarch64`, use `--target=<cpu>-pc-windows-msvc -std=c23 -ffreestanding -Werror -Ifile/include/public -MD -MF <object>.d -c`. Give only the provider `-iquote file/include/private`. Place the client in `other/`. Link with `lld-link /entry:entry /nodefaultlib /subsystem:native`. Check the machine field of each COFF object and linked PE image. The [Clang options](https://clang.llvm.org/docs/ClangCommandLineReference.html) produce the dependency files used below.

| Client experiment | Result on both targets |
| --- | --- |
| Include `<file/api.h>` and call `read_public` | Compiled and linked with the provider. |
| Include `"state.h"` by name | Compilation failed because the header was absent from the search path. |
| Include `"../file/include/private/state.h"` directly | Compiled and linked. The resolved dependency exposed the private header. |
| Include a public header that itself reaches `../../private/state.h` | Compiled and linked. The dependency file exposed this leak too. |
| Handwrite `extern int file_private(void)` and call it | No header dependency. The call linked whenever the external definition was present. |
| Omit the provider or replace it with a version declaring the helper `static` inside the source file | LLD rejected the handwritten call. The public call still linked with the second provider. |

**Use three checks.** Compile each public header alone with just its advertised dependencies. Check resolved dependency paths for every translation unit against the target’s allowed roots, including indirect includes. Finally, check external symbol references against each object’s permitted providers before combining objects, and verify which objects and archive members entered each image. Use `static` for file-local helpers. MD-Core already [inspects COFF relocations](https://github.com/Mega-DOS/MD-Core/blob/439628222cadf7b34fa2d9222be6575455d88123/tools/driver_objects.py#L28-L77) for a narrower driver check.

These were host build experiments. They establish which accidental dependencies the build can detect. The two test objects deliberately shared a link. No Executive ran, and these checks cannot contain a faulty store.

## What to measure before moving a boundary

1. **Trace startup and a real read.** Start with empty namespaces. Have the file service read through an explicitly granted driver before the object manager starts. Resolve `SRC:COPY.C` once. Repeated reads should go to the file service with no return to the object manager. Trace service activations and blocking calls separately from header dependencies. Reject a cycle that needs a service to launch itself. See [E2](../docs/specs/10-executive-and-dos.md#e2--from-the-first-process-to-the-prompt).
2. **Measure the actual crossing.** On the [128 MiB workstation](../docs/specs/02-reference-machine.md#p1--two-workloads-to-demonstrate), compare a direct local call, a call between separate user processes and the same operation in bounded batches over an [explicit shared region](../docs/specs/04-execution-abi.md#calling-a-service). Use identical input bytes and verify output, cursor progress and errors. Use the local call only to estimate what removing the crossing could save. Keep the two real services separate for acceptance.
3. **Count what the user pays.** Report short-call latency, bytes copied, crossings per read, throughput and full rebuild time. Measure input-to-display median, p99 and worst latency under build and storage load. Count private pages, page tables, stacks, reply pages and shared frames once per physical frame, plus unused commitments. Record first prompt, peak optional activation and memory after teardown. Run both Q35 firmware pairs for behavior. Treat emulator timings as results for that configuration only.
4. **Make the cheaper path earn its keep.** Stop the thumbnail reader mid-request. Keep ordinary files usable, deny access to a sibling’s private state and check that a replacement rejects the old handle. Interrupt a save after delivery. Preserve the editor’s draft and reconcile the attempt without replay. Verify that a stalled service cannot prevent the kernel from enforcing cancellation. Use [08-J](../docs/specs/08-disk-and-recovery.md#acceptance-cases), [E5](../docs/specs/10-executive-and-dos.md#e5--when-a-service-fails) and [K7](../docs/specs/07-microkernel-and-hal.md#k7--recovery-or-system-stop) for the outcomes.

**Decision rule.** First remove redundant calls, batch useful work and move pure computation into a library. Reconsider combining two services only if a measured cost still matters and both can safely share authority, writable state and recovery. Moving code into the kernel requires the stronger [privilege test](../docs/specs/13-kernel-and-ports.md#where-behavior-belongs). What must the machine still be able to enforce when every Executive service has stopped?
