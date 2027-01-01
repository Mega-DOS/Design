# Use one native filesystem with two backing stores

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** A compiler that encounters a header name while parsing needs a directory it can search. A [monitor buffer](../specs/07-microkernel-and-hal.md#running-tools-from-memory) gives it only the operations granted on that stream. Keep the monitor useful even with every service down. Put ordinary name lookup and file operations in a ring 3 service, starting with [a small RAM workspace](../specs/11-datasets.md#the-first-ram-workspace).

Share the native object, tree, revision, transaction and ownership algorithms. Address stored pages relative to the volume so a replacement service can map them elsewhere. Each store supplies allocation, access, publication and recovery. A RAM volume can publish a complete tree without a disk layout. On persistent media the same edit must meet the [disk checkpoint contract](../specs/08-disk-and-recovery.md#publishing-changes) before reporting durability.

This gives the tools useful file operations before writable storage and lets us exercise the common code early. It costs us an explicit distinction between publication and durability at every client that cares about survival across reset. A RAM-backed block device remains useful for exercising disk formats separately.

**Scope.** The [first persistent workspace](https://github.com/Mega-DOS/Design/issues/34) can still use a temporary format. Stage 0 needs a small subset of this engine. The [longer-term dataset design](../specs/11-datasets.md#the-fog) sets no bootstrap gate.

## Where the first RAM workspace stops

For [Design #40](https://github.com/Mega-DOS/Design/issues/40), let one protected file service manage the resident pages and publish revisions. A compiler can follow an include through a [directory grant](../specs/10-executive-and-dos.md#opening-a-relative-name). Keeping lookup in the monitor would make its recovery path depend on a working filesystem. Small counted calls cost more round trips but keep both processes’ memory private.

Reserve enough space to [delete under pressure](../specs/11-datasets.md#one-page-short). Deletion can succeed while an open still holds every byte. Accept loss of the workspace on reset and unavailability on service failure for this first test. Retaining a root across worker replacement and [selecting a durable toolset](0021-writable-workspace.md) need additional evidence.
