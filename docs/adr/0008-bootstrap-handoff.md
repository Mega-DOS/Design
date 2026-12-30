# Build the first DOS workstation on Mega-DOS

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** The [Stage 0 toolchain](../specs/09-native-tools.md#stage-0--replacing-the-tools) must be able to build its way to the first Stage 1 workstation. Otherwise a host could supply the first DOS image between two successful self-hosting tests and conceal a missing native capability. Keep host development convenient. Demonstrate [one uninterrupted native path](../specs/09-native-tools.md#building-the-first-workstation) through that gap.

## What is temporary?

Evolve the microkernel, HAL, drivers and service interfaces in place. Keep the developer monitor under [ADR 0007](0007-hardware-enforced-grants.md). Replace the disposable disk, boot component selection and packaging as the system grows. One EFI file may carry separately linked modules throughout Stage 0. The cost of changing one driver can be repacking the whole file. Each module still has its own identity, placement, grants and privilege boundary.

The private `QMD0` record belongs to the single linked experiment. Retire it at the **earlier** of loading the first startup process or testing an independently built replacement kernel. The disk loader and monitor then share image preparation and the [same kernel entry and handoff](../specs/04-execution-abi.md#bootstrap-handoff). A kernel-only bootstrap has to identify itself explicitly. A missing module must never turn a broken installed boot into an armed monitor.

## What belongs to the first independent kernel?

For [Design #49](https://github.com/Mega-DOS/Design/issues/49), make the [path 5 kernel](../specs/04-execution-abi.md#first-independent-kernel) self-contained through its next image `go`. The loader prepares the in-memory image and jumps directly to the kernel’s entry stub. The kernel can then retire the loader. Link each side with the checks it needs. Keep firmware entry and calls in the adapter.

Carry the separately checked polling NVMe driver as read-only, non-executable kernel data for now. Fetching it from the disk it must first enable would create a circular dependency. Linking its calls into the kernel would put ordinary device operations in ring 0. Pay for the stored bytes and a fresh, isolated user copy when needed. Changing the embedded build changes the kernel file and its identity. A later loader can prepare the selected components in memory and hand control straight to the kernel without preserving this packaging.

Use one fixed entry layout on the two Q35 configurations. Moving the whole mapped image to fresh physical backing before the prompt costs a second set of frames briefly. It keeps linked addresses stable, needs no live fixups and makes room for the next incoming kernel. [A2](../specs/04-execution-abi.md#fixed-placement-on-q35) limits the experiment and requires a new occupancy check on each transfer.

## Who can start the first services?

For [Design #13](https://github.com/Mega-DOS/Design/issues/13), select [path 6](../specs/04-execution-abi.md#path-6-startup-recipes) explicitly. The checked kernel build pins the five user images and their permitted relationships. A user image and an accompanying recipe could otherwise be substituted together. This makes a change to the selection a new kernel build for this experiment. The path 5 polling probe remains a separate control.

Let the kernel install the selected grants directly in the recipient. A single-use launch handle avoids giving the supervisor the driver’s hardware rights. A connection grant lets a client start before its provider without trusting a global name or silently reconnecting an old handle. A lost launch result can be resolved from bounded supervisor status.

Keep clean templates resident. The extra RAM lets the supervisor request one separately authorized storage replacement while the disk is unavailable. [K2](../specs/07-microkernel-and-hal.md#redeeming-a-startup-recipe) requires fencing before reuse or exposure of results. A reset or successful restart alone cannot establish what happened to earlier I/O. General application launch and output publication remain with [#15](https://github.com/Mega-DOS/Design/issues/15).

## What counts as a boot?

[go](../specs/07-microkernel-and-hal.md#placing-and-starting-a-replacement) lets the developer surrender the machine for a quick test. A firmware boot of the same kernel exercises discovery and takeover that an already running monitor cannot reproduce. Keep the [real disk boots](../specs/09-native-tools.md#n5--proving-independence) in both workstation generations. Retire Stage 0 as a build dependency when Stage 1 takes over.

## What survives a kernel replacement?

Keep the [platform description](../specs/04-execution-abi.md#platform-records) extensible. A single Q35 structure would save a few record headers but would couple every port to the PC's firmware and devices. Give each record its own version. A reader can skip optional information without relaxing any requirement of the selected machine and path.

Keep the original boot source and compact firmware ranges as evidence. Rebuild ownership for every transfer. A page once available to firmware can now hold the monitor's active stack. Replaying the original map could free it under the outgoing kernel. Charge temporary workspace as one group until the last CPU and device references end. This can cost extra frames during takeover and avoids encoding an execution schedule in the handoff.

On Q35 a warm transfer leaves the old empty VT-d root active until the incoming HAL verifies and replaces it. Turning translation off to imitate a disk entry would interrupt confinement. The monitor requires COM1. The HAL and microkernel must remain usable without either a serial console or a display.
