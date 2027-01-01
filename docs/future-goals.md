# Future goals · From the command line to a desktop

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Stages 2–5 are provisional.** The [current map](https://github.com/Mega-DOS/Design/issues/1) ends when [Stage 1](specs/02-reference-machine.md#from-the-bootstrap-system-to-stage-1) takes over development. Users may stay at a working text system. Measure each addition separately and preserve the protected prompt.

## The fog

[Progressive extension](adr/0012-progressive-extension.md) gives us a way to test later additions. Remove each one and repeat the work that should still be possible. The directions below leave implementation and delivery dates open.

Keep the [first RAM workspace](specs/11-datasets.md#the-first-ram-workspace) and persistent tool builds on the Stage 0 path. Keep the minimum developer disk and installed recovery guarantees where the workstation needs them.

[Dataset administration and transfer](specs/11-datasets.md#the-fog) can evolve independently. Defer snapshot exchange between RAM and disk, conflict handling, retention tuning, specialized image write policies, clone management and any forensic recovery utility. No release number is assigned to them. The [permanent RAM service](specs/11-datasets.md#the-permanent-ram-volume) can gain restart support after the first multi-file builds work.

**Executive startup and devices.** Compare the [two-stage startup](specs/10-executive-and-dos.md#two-stages-of-startup) with a QNX-inspired loader that assembles the complete Executive image at boot. Measure loading, verification, memory peaks, driver selection and recovery. Preserve process isolation. Explore a separate Plug-and-Play service for enumeration, USB changes, matching and reconfiguration. Safe withdrawal of existing device access already belongs to the base system.

**Beyond simple disks.** Investigate logical volumes spanning disks, mirroring and RAID-like erasure coding. Define membership, failure, durability, degraded reads, rebuilds and the loader and recovery requirements before using such a volume for boot. The [initial storage boundary](specs/08-disk-and-recovery.md#authorizing-disk-extents) assumes simple partitions.

### Universal binaries

Keep one complete, independently usable file per target. A **universal binary** adds an outer directory of those slices. Keep the usual extension and distinguish the forms by their contents. A single-target producer or recovery tool can continue to work with just the ordinary file. This is an optional extension to [04 A2](specs/04-execution-abi.md#a2--object-files-static-libraries-and-program-units).

| File | Contents of each slice | Who chooses |
| --- | --- | --- |
| `.LIB` | An ordinary indexed static archive with its own symbol table | The linker uses the build target, then resolves symbols within that archive. |
| `.EXE` | A complete PE32+ program unit, including its resources and native identity | The launcher uses the active machine and supported ABI. |
| `.DLL` | A complete PE32+ shared library once that format exists | The loader must match the calling process. |
| `.OBJ`, if useful later | One ordinary COFF object | The build tools use the same target as for a library. |

Use a distinct outer format identifier. Keep a working outer DOS stub on a universal executable. The native launcher recognizes the directory before interpreting an inner PE header. Extracting a slice must recover the original standalone bytes, with its own headers and stub. Keep offsets within a slice relative to its own start. Avoid nested universal files, compressed slices, shared payloads and cross-slice references. The exact directory encoding remains open.

**Validate before choosing.** Check version, count, role, offsets, lengths, alignment and disjoint ranges against the complete file. Apply the [integrity policy](#package-trust) to the entire revision, including unfamiliar slices. Match recognized inner headers to their declarations. An intact unknown target is ineligible. Damage anywhere rejects the revision, including damage to a slice this machine would never run.

**Select predictably.** Require the right role, machine, ABI and available facilities. Later CPU variants can declare extra instructions and an explicit publisher preference among compatible alternatives. A baseline implementation can run when an optional instruction set is absent. Reject ambiguous ties and report when no target qualifies. Never try another slice to conceal a failed check.

**Tools and views.** List, verify, combine, extract, replace and remove slices without executing them. A filesystem [access method](adr/0013-coherent-representations.md) can expose the directory and bounded slice streams over the packed bytes. A plain byte copy includes every slice. Test an ARM64 cross-link on x86-64, an unknown intact slice, damage to that same slice, overlapping ranges and reversed directory order. Keep universal support out of the boot and self-hosting requirements.

### Executables and installers

These are directions for later distribution formats. The bootstrap still needs only [standalone commands and plain streams](specs/04-execution-abi.md#a2--object-files-static-libraries-and-program-units).

- **`.EXE` runs directly.** Carry every application resource needed for standalone use inside the PE32+ image. In a universal executable each target's image must work on its own. A program may also offer to install itself. Leave open whether a trailing ZIP could supply extra assets solely for building out the installed application folder. A standalone launch must work without that archive.
- **`.MDI` installs an application.** A Mega-DOS Installer is a ZIP package. It can contain several executables, libraries, translations, external GUI assets and other application resources. The [Installer Service](https://github.com/Mega-DOS/Design/issues/30) handles it. Browsing the archive grants no permission to install or run its contents.

Carry the portable designation in the serialized artifact so a byte copy across filesystems preserves it. A native property can expose that designation. Leave the exact encoding open.

### Local installation and optimization

**Keep the source.** A [portable artifact](adr/0013-coherent-representations.md#a-portable-file-keeps-its-bytes) stays packed and complete, even on a local disk. A portable `.EXE` can also be an installer. Installation never consumes the `.EXE` or Mega-DOS Installer (`.MDI`) file. Running an installer from a USB drive may create a separate optimized application on a local disk.

**Choose the local contents once.** Follow the manifest’s dependencies. Omit only components declared independently removable, such as other host implementations, unused translations or a GUI on a text system. An x86-64 development installation can omit the ARM64 host compiler while retaining the ARM64 code generator, headers and libraries required to build for that target.

**Allow a one-way installation.** A 4 GiB installer might produce a 200 MiB native application. The installation need only retain the selected components and the evidence required for their use. The owner controls how long to keep the separate installer. Copying the installed application carries its current contents and offers no reconstruction of missing variants. The [Installer Service review](https://github.com/Mega-DOS/Design/issues/30) covers lifecycle and removal.

Apply the following rules in order. The destination determines where installation can optimize. The source remains intact throughout.

| Condition | Action |
| --- | --- |
| The destination is portable or remote storage, or the executable forbids optimization | Skip optimization. |
| An `.EXE` or `.MDI` performs a local installation | Optimize the new application automatically. |
| The user drags installable software into a local App folder | Install and optimize a separate application automatically. |
| The user places a portable-only program in an App folder | Keep the complete file directly runnable. |
| Any other eligible local launch | Prompt on first successful launch before optimizing. A portable file always keeps all its bytes. |

The prompt offers a separate local installation and explains what will be omitted and where the result can run. Declining leaves the program runnable. A portable designation always protects the source, even after consent. An installed object describes the actual components retained and must satisfy local launch policy in its own right.

Other access methods can offer local optimizations as well. Account for their work and storage, respect grants and keep the original representation available when the optimization only adds an index or a cache.

### Package trust

An unfamiliar architecture can be skipped during selection. Verification of a received executable covers the entire transfer, including unfamiliar slices. Reject a mismatch before extracting or optimizing anything for use. Known damage blocks launch of the affected revision until the expected contents are restored, even when another slice would run. An independently verified older revision the owner has retained remains usable under [ADR 0005](adr/0005-owner-control-of-installed-software.md).

Distinguish a local build without publisher credentials from a failed verification. Explore Fedora’s approach to package distribution and repository trust, with the aim of avoiding a mandatory central developer account. How to establish the expected contents and who can authorize new application software remain open. Keep this review separate from the [system and recovery rules](specs/03-installation-trust.md#t3--publisher-authority-and-verified-rotation).

## Stage 2 · Complete text system

Improve the CLI and utilities. Add a system installer, object browsers and a reusable text user interface library. Explore SSH and Internet access. The full-screen editor needed for Stage 1 can precede a general library. Networking remains optional here and absent from the offline build test.

## Stage 3 · First windows

Prove a basic GUI library and minimal window manager by opening multiple command prompts. Type in one, start a job in another and switch focus without losing either session. Keep a way back to the protected text environment.

## Stage 4 · Full window system

Complete GUI and window management. Test input, window lifetime, redraw and recovery across independent applications. Plan which desktop services to layer on top. The window system must run on its own, including with the [web framework](#web-content-and-the-browser) absent.

## Stage 5 · Basic desktop

Bring the first desktop services together into a usable environment. The examples below explore how that environment could work. They do not fix a release inventory.

## Reviews to resume after Stage 1

These questions retain their original cases for a future design effort. None is a condition for bootstrapping.

- [Large-volume allocation](https://github.com/Mega-DOS/Design/issues/27) covers compact ownership and fragmentation at scale. Keep the working disk bounded and recoverable in the meantime.
- [Personal session replacement](https://github.com/Mega-DOS/Design/issues/28) covers logoff, cleanup and changing users. Stage 1 defines the authority boundaries.
- [Startup history and restoration](https://github.com/Mega-DOS/Design/issues/29) covers retention and coordinated recovery across histories.
- [Installer Service and application lifecycle](https://github.com/Mega-DOS/Design/issues/30) covers shared components and complete removal. Stage 1 needs only its own image-building tools.

## From the text workstation to the desktop

- **Assemble the system.** Use the [Installer Service](https://github.com/Mega-DOS/Design/issues/30) to add the graphical environment and its dependencies. Keep personal software, machine installations and distribution servicing under their own authority. Measure the extra memory, storage and startup cost over the working text system. The desktop budget remains open.
- **Make it useful.** Open a document, edit and save it, switch between the editor and a running build and inspect that job from a graphical tool. Use the same grants, inspection results and durable saves as DOS. A file browser can later use [projected properties and virtual streams](specs/08-disk-and-recovery.md#d4--projecting-properties-from-typed-streams) for previews and archive browsing.
- **Protect the way back.** Stop the desktop during a build. Verify that the protected interpreter remains reachable and can inspect or cancel the job with the appropriate grant. A desktop failure alone cannot invalidate an otherwise working installation.
- **Keep personal choices portable.** Explore desktop preferences, application registrations and document handlers alongside [personal sessions](https://github.com/Mega-DOS/Design/issues/28) and [history and restore](https://github.com/Mega-DOS/Design/issues/29). Preserve machine authority when `USER:` moves.

Consumer release qualification is separate. A text-only release still needs the [update and recovery guarantees](specs/05-boot-policy.md) and [owner control](adr/0005-owner-control-of-installed-software.md).

## Graphics and audio

**Proposed experiment.** Try a native port of Doom as an ordinary application. Start it from the prompt on a machine with graphics and audio, with no desktop running. Give it access to its data, saved games, input, a clock, a display surface and audio output. Keep device registers with their drivers. Stop the launching shell and check that play continues. Exit the program and regain the prompt.

Later, try the same executable in a window. Which services have to change when the application moves from a full screen to a window? Measure the memory and latency added by each path.

Keep [interactive preference and deadline work](specs/07-microkernel-and-hal.md#two-reasons-to-run-promptly) distinct. Dragging a window involves both kinds of work. Dispatch the pointer movement promptly. The compositor can then use the latest position for the next frame. It need not draw every intermediate position. The rest of the application's work retains its usual priority.

## Porting software

**Aim for source compatibility.** Build upstream sources for the Mega-DOS ABI with a platform configuration and local adaptations. A shared file format confers no promise to run Windows or Unix binaries. Keep language objects, exceptions and allocation ownership inside the [runtime boundary](specs/04-execution-abi.md#a1--calls-between-c-and-assembly). A native client can use C entry points and the same Executive interfaces as DOS.

Develop the [extended compiler suite](specs/09-native-tools.md#one-suite-two-builds) in a maintained Clang/LLVM fork. Prefer a Mega-DOS target and driver with existing CPU backends. Reuse LLD and investigate [libc++, libc++abi, libunwind and compiler-rt](https://clang.llvm.org/docs/Toolchain.html#runtime-libraries) against the selected ABI. Keep a native Objective-C runtime with explicit Clang interoperability tests. The [COFF probe](../research/clang-coff.md) shows why compiler output alone cannot establish runtime compatibility.

**Maintain the ports.** Track upstream releases, isolate local changes, test updates and offer generally useful fixes upstream where practical. Retain original credits and license notices. Record each component, exact upstream revision, local modifications and applicable licenses in the software bill of materials (SBOM). Track the libraries and helpers actually shipped with each build.

Try a useful command before attempting a browser. For example, port the [7-Zip console](https://github.com/ip7z/7zip/blob/main/CPP/7zip/UI/Console/Main.cpp). List, test and extract a small local archive. Deny the destination grant, then try a damaged archive. Verify the command reports the failure and preserves any previous output it promised to replace atomically. This is a candidate exercise.

### POSIX compatibility

Consider an optional POSIX environment from Stage 2 onward. Keep local conventions such as descriptor numbers and path translation in a library. `POSIX.dll` is a working name. Shared state such as process groups may justify services in a separate POSIX job. Choose the split as real ports demand it. Avoid a service round trip for a [local stream alias](specs/12-streams-and-pipes.md#standard-roles).

Document supported semantics and identify gaps explicitly. A library cannot manufacture a child's grants or publish a borrowed draft on exit. A port that needs immediately visible writes must choose an appropriate [live write mode](specs/08-disk-and-recovery.md#d12--atomic-saves-by-default) or adapt the operation. Keep these choices out of native DOS defaults.

**Try three clients.** Run a ported browser, a ported shell and a native editor in separate jobs. Exhaust the browser's guarantee during a shared request. Check [sponsorship](specs/01-jobs-and-memory.md#sponsoring-executive-work) and keep the shell and editor responsive. Stop the POSIX job. Calls to its lost endpoints must fail. Independent grants and client jobs survive. Retry a descriptor-only command without starting any POSIX service.

A first port of the extended toolchain may rely on POSIX. Aim to rebuild it and its helpers without that environment. Move strategically important facilities onto native interfaces. For example, implement launch and wait through the [LLVM Support Library](https://llvm.org/docs/SupportLibrary.html) using an Executive launch and completion result. The base build must already work with POSIX entirely absent.

### Web content and the browser

Pursue a reusable WebKit framework with native interfaces, including Objective-C. Make a native browser its first major client. Maintain a Mega-DOS port in a downstream fork. [WebKit ports](https://docs.webkit.org/Ports/Introduction.html) carry their own release and security advisory responsibilities. Track fixes closely and preserve [owner control](adr/0005-owner-control-of-installed-software.md) over installed versions.

**Possible first tests.** Cross-build [JavaScriptCore alone](https://github.com/WebKit/WebKit/blob/main/Source/cmake/OptionsJSCOnly.cmake) with the JIT disabled. Investigate how the collector can [inspect other threads](https://github.com/WebKit/WebKit/blob/main/Source/JavaScriptCore/heap/MachineStackMarker.cpp) under our [cooperative signal rules](specs/13-kernel-and-ports.md#notifications-and-signals). Then render a bundled help page offline. Map [WebKit's separate content, UI and network processes](https://docs.webkit.org/Deep%20Dive/Architecture/WebKit2.html) to explicit grants. Measure memory and latency for each step before setting a browser budget.

Remove the framework and work offline. Open two native windows, edit and save a document, read essential help and return to the prompt. Richer help, embedded views, web applications and deeper GUI integration remain in the fog. Leave the preferred way to develop high-level applications open.

### Developer tools and other environments

Build richer development tools on the [shared architecture and effect analysis](specs/14-architecture-and-effects.md#explaining-a-build). Explore continuous editor feedback, dependency diagrams, historical comparisons and browsing reports through filesystem views. A developer could ask what breaks if a component disappears or a different CPU is selected, with no change to the published build. Keep essential checks and text explanations available without these optional tools.

Explore symbolic debugging, profiling and system tracing in the optional [Monitor job](specs/07-microkernel-and-hal.md#the-monitor-job). A future virtual machine or container manager could also use ordinary job facilities. Decide authority and any privileged mechanisms separately under the [kernel admission test](specs/13-kernel-and-ports.md#where-behavior-belongs).

## Applications and language support

Try an Objective-C application and a Swift application separately under the 128 MiB reference limit, including their runtimes. These experiments may use cross-compilation. The [Stage 1 language tools](specs/06-base-languages.md#c1--what-the-bootstrap-must-build) already provide native Objective-C23 and its required runtime. The later application experiment can explore additional libraries.

The [program unit and application formats](adr/0001-program-units-and-applications.md) remain agreed. Later work includes suite libraries, association changes, shared resources and complete removal. The [plain-file bootstrap](specs/08-disk-and-recovery.md#bootstrap-files) stays independent of packaging, registration and indexing.

### Swift clients

**Proposed mapping for full userland.** Define the meaning of each operation once. Use a C call over handles and bounded records, an Objective-C protocol on a local receiver and a Swift protocol with native result and error types. A Swift client can wrap a local Objective-C proxy where the port supports it or call the same C interface directly. Preserve the distinction between transport failure and service refusal. Exchange only the versioned records and grants across processes. Keep language-specific dispatch and ownership local.

For example, `inspect_page` can fill a caller’s bounded buffer. A local Objective-C proxy can implement `Inspectable` by making that call. A Swift wrapper can check the result and return a `ReportPage` value. Sharing the operation lets a C shell, a Swift inspector and a graphical properties panel display the same fields without parsing one another’s text.

| Executive operation | Proposed Swift surface | Guarantee to preserve |
| --- | --- | --- |
| Inspect an object | `try object.inspect(page: …)` | Each fetch checks the grant. A delivered page of copied fields can be read repeatedly. |
| Begin enumeration | `try directory.entries()` | Each successful call creates an independent cursor. Copies of a reference to one cursor share it. |
| Advance an enumerator | `try cursor.next()` | Reserve `nil` for a clean end. Report a stale view, revocation or I/O failure as an error. |
| Read a stable local page | `Collection` over entries | A saved index revisits the same element in that unchanged page without a service call. Use `RandomAccessCollection` only for constant-time index movement and distance. |
| Read from an open | `try source.read(into: …)` | Consume the actual byte count from the shared position. A second wrapper cannot manufacture an independent open. |

Swift’s [Sequence](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/Sequence.swift) allows single-pass traversal. Its ordinary iterator cannot throw. Keep the throwing cursor separate from `IteratorProtocol` so a failed fetch cannot silently shorten a listing. A [Collection](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/Collection.swift) adds finite, repeatable indexed access. A pinned revision stabilizes content but a later fetch can still fail. Keep paging explicit so that iterating a directory never requires copying the whole listing into RAM.

The [host experiment](../scripts/probe-inspection/README.md) exercises both Swift bindings. The Swift application target remains separate from the [128 MiB offline rebuild](specs/02-reference-machine.md#p1--two-workloads-to-demonstrate). The base system must supply `INFO` without requiring Swift.

**Swift values.** Wrap the descriptor in a private owner. Assignment can share the owner. Before mutating, branch the descriptor if the wrapper cannot establish exclusive ownership. Even a unique owner can refer to shared blocks, so leave payload copying to the Objective-C implementation. Never expose a mutable alias to a value’s private storage. When wrapping an externally mutable collection, take an independent branch first.

## Experiments to resume

These identifiers preserve the earlier references in the drafts and research notes. The Objective-C part of 10-X remains in [10 E1](specs/10-executive-and-dos.md#copy-on-write-collections).

| Case | Exercise | Required observation |
| --- | --- | --- |
| 07-S · K4–K6 | Replay periodic buffer and frame work over a build, first without input and then during typing and dragging. Vary the time of each wakeup and introduce an overrun. | Measure missed buffers and frames, worst lateness, input delay and build stalls. Identify where the work waited. |
| 10-T · E1, E5 | For later Swift userland, try the same inspection contract through C and any supported Objective-C proxy. Revisit a delivered page. Interleave two enumerators, then revoke one before its next fetch. | Bindings agree on fields and failures. The copied page remains readable. An interrupted cursor reports an error distinct from end. The independent cursor with its own grant continues. |
| 10-X · E1 | Assign an Objective-C reference, branch its collection and edit each in turn. In Swift, assign a collection value and edit two separate shared blocks through the copy. | Reference aliases observe each other’s changes. The branch and Swift copy each isolate their edits. The store protects shared blocks even when the Swift owner is unique. Same-position edits preserve valid indices. |
