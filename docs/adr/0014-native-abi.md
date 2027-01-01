# Use one native calling convention per CPU

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** Use the CPU’s established procedure call standard throughout Mega-DOS. On x86-64 use [System V AMD64 with LP64 and no red zone](../specs/04-execution-abi.md#a1--calls-between-c-and-assembly). The same calls work in the loader’s native code, HAL, microkernel, drivers, services and applications. Keep PE32+ images, COFF objects and indexed archives. Require explicit [ABI identification](../specs/04-execution-abi.md#identifying-a-native-binary) because two objects with the same COFF machine type can disagree even about the width of `long`.

## Why this combination?

Consider an Objective-C message with three explicit integer or pointer arguments. Together with the receiver and selector it needs five argument slots. System V AMD64 provides six integer registers. Microsoft x64 provides four and requires caller home space. A [small comparison](../../research/abi-probes.md) shows the difference for this call. Whole-program costs still need measurement.

An existing convention gives assembly authors, compiler writers and language runtimes common rules for aggregates, variadic calls and register preservation. We give up the x86-64 red zone so preemption and exception entry never need to protect live temporaries below the current stack pointer. The cost includes additional stack adjustments in some leaf routines. Adopting a custom convention would commit us to maintaining all those rules and tool support for little demonstrated gain.

## Where firmware ends

Only the firmware adapter speaks the firmware calling convention. On UEFI x64 it handles entry, outgoing calls, callbacks and any future runtime services. The adapter owns argument conversion, stack space and register preservation in both directions. A platform can omit that adapter when booting another way.

**Bootstrap scope (Q141, Q145).** [A3](../specs/04-execution-abi.md#preparing-to-leave-firmware) permits the designated entry and calls that return normally. Keep the firmware stack through UEFI execution. The adapter would own any future callbacks, but none are permitted during bootstrap. This keeps the platform dependency at named service calls and leaves every Mega-DOS entry subject to [C6](../specs/06-base-languages.md#assembly-contracts).

The loader surrenders the machine by [jumping to the kernel’s stub](../specs/04-execution-abi.md#a3--disk-loader-entry-and-kernel-entry). The stub makes the first C call on the kernel’s own stack. The future monitor image command follows the same path. Neither offers a caller to return to. The record can change from private `QMD0` to shared `MDBH` on the [ADR 0008 schedule](0008-bootstrap-handoff.md) without changing the transfer.

Each CPU port binds the same address and length to its natural argument registers. Process entry uses its own [launch record and privilege level](../specs/04-execution-abi.md#a5--program-launch). Traps, interrupt frames and language-specific runtime contracts have separate specifications. None creates an alternate native C calling convention.

## Consequences for Stage 0

Migrate the cross-built system now. Rebuild and test both sides of each boundary together. Keep the firmware image acceptable to UEFI and prove the first native call independently. Reject stale native inputs. A successful COFF link alone cannot demonstrate the data model, stack discipline or argument registers. Stage 0 needs a reproducible cross-build path. It can precede the full compiler suite and the final ABI 1 encoding.
