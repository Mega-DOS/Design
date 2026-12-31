# Enforce block grants in the controller driver

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #18](https://github.com/Mega-DOS/Design/issues/18).** A pager can supply an approved DMA buffer and still ask to overwrite installation policy. An IOMMU checks where bytes go in memory. Only the component submitting the disk command sees the final sector address and operation.

Keep [direct device access](0007-hardware-enforced-grants.md). Trust the driver for everything the controller can reach. Starting with the first writable workspace, isolate a [volume service](../specs/08-disk-and-recovery.md#authorizing-disk-extents) that authorizes extents and validates changes to ownership. Give the file service and pager separate [driver-enforced grants](../specs/07-microkernel-and-hal.md#enforcing-block-grants). A file service that also controlled the allocator could give itself a snapshot’s blocks. Moving submission into the HAL would put ordinary I/O on the kernel side of the [service boundary](0011-kernel-boundary.md).

Pay for a resident control path, immutable lists, copies and independent restart material. Keep paging independent of file requests. Require [fresh authorization](../specs/02-reference-machine.md#authorizing-the-first-write) after the first read and after any break in continuity. A trusted driver can still issue a harmful command. A disk identifier cannot prove that later service bytes belong to the selected release. Verify them independently through launch.
