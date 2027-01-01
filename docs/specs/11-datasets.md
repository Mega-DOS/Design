# 11 · Datasets and RAM volumes

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Design direction** · [ADR 0009](../adr/0009-native-filesystem.md) · [Disk and recovery](08-disk-and-recovery.md) · [Glossary](../../GLOSSARY.md#objects-and-types)

An assembler finishes and exits. The linker starts later, opens the object by name and reads it. Neither program needs to stay alive to keep the file in memory. A reset can discard the whole workspace.

## The first RAM workspace

**Stage 0 · [Design #40](https://github.com/Mega-DOS/Design/issues/40).** Before disk writes, let one ring 3 file service manage a single writable tree, its resident pages and publication. Present `RAM:` under [directory grants](10-executive-and-dos.md#opening-a-relative-name). The [workspace client](07-microkernel-and-hal.md#the-workspace-client) uses the same operations on RAM and [native disk](08-disk-and-recovery.md#d15--first-writable-workspace). Disk adds durable saves, protected metadata and recovery of a selected toolset.

Keep [monitor buffers](07-microkernel-and-hal.md#running-tools-from-memory) independent. Transfer only a specifically granted input or output, charging both copies while they coexist. The monitor can inspect buffers with scheduling stopped. If the service fails, close access to the workspace, fence outstanding uses and report it unavailable. Preserving a publication across service replacement belongs to the [later restart test](#publication-and-service-restart). Reset loses the workspace. No paging, disk spill or recovery from old handles.

### A named intermediate

1. Give the workspace client distinct permissions to create a directory and to remove an empty one. Prepare `src`, `include/sys`, `build` and `scratch`. Check the parent, final name and required right in one decision. A pending create prevents removal of its parent. Refuse listing, recursive removal, rename, links, extra streams and live writes in this subset.
2. Follow [the compiler and assembler](09-native-tools.md#stage-0--replacing-the-tools). Create each plain file privately under [D12](08-disk-and-recovery.md#open-and-transaction-lifetimes). Reserve its name until publication or safe abandonment. Publish the name and first revision together, even for an empty file. A tool can own a separate transaction for a temporary file in its authorized scratch directory.
3. Use [counted byte operations](12-streams-and-pipes.md#byte-operations) with at most 224 data bytes per file service call. The library splits larger transfers. Fit framing and bytes within 256 bytes in each direction. Copy through the call and reply. Neither process inspects the other’s address space. A short read advances only by the returned count. A zero-length request still needs authority and cannot establish EOF. The direct monitor’s [eight-byte transfers and short writes](https://github.com/Mega-DOS/Core/blob/5eaca66f8b03668d0d77df5a02137a25a3795681/monitor/docs/program.md#counted-raw-transfers) stay unchanged.
4. Each authorized staging write takes all its bytes or none. Check offsets and lengths without wrap. Reserve growth, metadata and the means to finish or unwind before touching even the first page. On staging failure leave bytes and cursor unchanged, report the failed chunk and bar publication of the entire draft. Earlier chunks stay private. Require abort or safe owner-loss cleanup before a fresh edit. Never replay an uncertain call.
5. To replace `build/copy.exe`, open the same object for truncation. Start the draft empty. Keep the previous revision readable. Only the transaction owner may explicitly commit, close with save or abort. Commit can continue the edit. Check the exact target, base revision, lock and live authority at acceptance. Order that decision against cancellation and owner loss. Before acceptance, loss of the owner abandons the draft. After acceptance, freeze and settle that save once even if the owner exits. Automatic cleanup never requests publication.
6. Publish a complete root and allocation state together. Default readers keep their revision while a fresh open sees the next one. Return the object and revision as **volatile**. Refuse a durability requirement before publication and keep a healthy transaction usable for an explicit volatile save or abort. Issue no durable receipt. If a delivered save loses its reply, the answer may remain [unknown](10-executive-and-dos.md#e5--when-a-service-fails). Stop automatic use. Even matching bytes cannot confirm the attempt. Resolve outstanding effects and require a new operator decision.
7. With explicit file deletion authority, check the parent, name, object and expected revision together. Remove the name atomically once no writer or pending publication remains. Readers keep their locks and revisions. A new file at that name gets a fresh object ID. Keep every page needed by a reader, outstanding operation or other reference until its last use ends.

### One page short

Count resident 4 KiB pages in this **worked test**. The [sponsoring job](01-jobs-and-memory.md#sponsoring-executive-work) pays for private edits. Count those same pages against the volume ceiling from allocation. Before accepting a save, secure the volume’s capacity to retain them. Transfer the charge at publication without counting a physical page twice. Protect existing guarantees. A ceiling alone supplies no backing.

- **Volume (V).** One page holds the tiny tree, revision records and allocation map. Keep a second resident metadata page for one authorized deletion at a time. Swap their roles at deletion. Preserve the references of held readers in the new state. Charge one page per nonempty file in this example, except the two-page replacement.
- **Draft (J).** Use one private metadata page and the new data pages. At publication transfer the private pages and release the superseded metadata page after its last use. Serialize root changes and refresh the proposed tree under that protection so another publication cannot be lost.
- **Service (E).** Charge one fixed Executive page for this test’s control records, including 1 KiB protected for deletion and cleanup. Reserve the associated worker, request and reply capacity, identifiers and retirement path independently of ordinary traffic under [J8](01-jobs-and-memory.md#j8--resource-accounting-and-safe-failure). Never lend these to growth. Use existing caller, kernel and service mappings and bounded call slots. Count their pins and uses separately. The table measures additional workspace backing over that fixed baseline.

For example, allow 256 bytes of tree bookkeeping, 12 entries of 240 bytes and 15 revision records of 64 bytes. Reserve a slot before creating a name or retaining another version. For E allow two 1 KiB work areas, one protected, 16 opens of 64 bytes, 24 grant references of 32 bytes and two transaction records of 128 bytes. Each layout uses 4,096 bytes. Charge client use of the bounded slots to the sponsor. Check slots and actual backing independently.

Start with a 12-page volume limit including private pages. Only nine pages including E can initially be backed. Keep the source, header and old executable. Publish and delete a one-page scratch file, then publish the one-page object and pin the old executable. Write 18 chunks of 224 bytes. At offset 4,032 the next chunk needs another page. The request fits the volume limit but lacks a physical page. Even its first 64 bytes must stay unwritten.

| After this step | V | J | E | Resident pages |
| --- | ---: | ---: | ---: | ---: |
| Empty tree with deletion reserve | 2 | 0 | 1 | 3 |
| Source, header and old executable | 5 | 0 | 1 | 6 |
| Temporary file published, then deleted | 6 → 5 | 0 | 1 | 7 → 6 |
| Assembler’s object published | 6 | 0 | 1 | 7 |
| First 4,032 bytes staged, next 224 refused | 6 | 2 | 1 | 9 |
| Failed close refused, owner aborts | 6 | 0 | 1 | 7 |
| One more page available, fresh edit reaches 4,256 bytes | 6 | 3 | 1 | 10 |
| Durable save refused, then explicit volatile close succeeds | 8 | 0 | 1 | 9 |
| Open new revision, remove name with both readers live and no free page | 8 | 0 | 1 | 9 |
| Release new reader, then old reader | 6 → 5 | 0 | 1 | 7 → 6 |
| Remove remaining files and empty directories | 2 | 0 | 1 | 3 |
| Retire every use and tear down workspace and service | 0 | 0 | 0 | 0 |

The peak is 40 KiB, including the service page. Withhold the released metadata frame from ordinary work before the pressured deletion. Check the reverse reader order too. Distinguish data still held after unlink from a leak. The page counts, tree capacity and control layout illustrate one small case. They set no production tree shape, volume size or whole-machine fit claim.

## The permanent RAM volume

**Permanent** describes support in the operating system. Each new `RAM:` starts empty unless the user loads saved work. It is useful for build products and ordinary scratch files long after bootstrapping.

[P1](02-reference-machine.md#p1--two-workloads-to-demonstrate) starts each acceptance workload with an empty volume. Its separate pressure test checks that a build and published RAM files can never claim the same backing.

- Grow on allocation and shrink as soon as storage can be reclaimed. **32 MiB is the ceiling on the reference machine**, including metadata. Do not reserve 32 MiB at boot. Allow a smaller limit and an explicit minimum if needed. Account for actual resident frames in the machine budget.
- Keep the contents resident. Never swap them, silently spill them to disk or discard a published file under pressure. A full volume or insufficient available RAM can stop growth below its limit. Reject the edit cleanly and leave the previous publication readable.
- Give the volume its own accounting lifetime. Charge a requesting job for sponsored work under [J2](01-jobs-and-memory.md#sponsoring-executive-work). Account for the transfer into volume ownership without losing or double-counting the charge. Client exit releases private drafts. A reader, another root or a clone can still hold shared pages after deletion.
- Assume reliable RAM. Keep bounds, ownership and transaction checks. Omit media redundancy, scrubbing and repair of defective memory from the RAM store.

### Publication and service restart

The service-loss row describes the later restart test. The first Stage 0 test requires only safe unavailability on service loss.

Use volume-relative references in the shared representation. A store supplies allocation, access, publication and recovery. A RAM store can map pages directly. A synthetic block device remains useful for testing the disk driver and disk format separately.

| Event | RAM store | Native disk store |
| --- | --- | --- |
| Commit | Publish one complete new root and its allocation state. | Apply the [partition checkpoint rules](08-disk-and-recovery.md#publishing-changes). |
| Explicit request for durability | Report that the store is volatile. Never issue a durable receipt. | Require the specified ordering, flush and evidence before confirming success. |
| File service dies | Retain the last complete publication independently of the worker. Discard uncommitted edits. | Select and validate the recoverable checkpoint and consult [save receipts](08-disk-and-recovery.md#save-receipts). |
| Machine resets or loses power | Contents are gone. | Recover the selected durable state. |

For restart, have an owner outside the replaceable process retain grants to the volume pages and a bounded publication record. Give a replacement service fresh mappings, deliberately at different addresses in the test. Recover a complete tree, allocator and identity counters before admitting writers. Reopen using fresh authority. Never revive handles, locks or the dead service’s pointers. If ownership cannot be established, leave the volume unavailable. The [optional recovery object](10-executive-and-dos.md#service-replacement) can retain the bounded record in Stage 1. The RAM service must validate it against independently retained backing. Prototype the page retention and publication together before relying on recovery.

## The fog

The following choices guide the native filesystem. **None is a Stage 0 exit condition.** Snapshots and writable clones are goals for the native system. Their encoding, administrative commands and policy defaults can evolve. The [installation and recovery rules](08-disk-and-recovery.md#d1--what-moves-together) still apply wherever an installed system relies on them.

### Three relationships

Take inspiration from ZFS for dataset administration and inheritance. A **dataset** is the unit of administration. Keep three relationships independent.

1. **Parentage** groups datasets and supplies inheritable properties. Start with very few. A child may inherit a mountpoint derived by appending its name, choose another location or explicitly have none. Clearing a local override restores inheritance. Moving or renaming a parent changes derived locations.
2. **Presentation** exposes a dataset in a job’s namespace under current grants. A mountpoint confers no authority. An unmounted dataset can still have a history. A [snapshot](08-disk-and-recovery.md#snapshot-boundary) stops at the dataset boundary even when another tree appears inside a directory.
3. **History** records the immutable state from which a writable branch grew. A clone can live under a different administrative parent. Moving a mountpoint, renaming a branch or moving a bookmark never rewrites ancestry.

A snapshot is read-only. Its identity must be unique across the volumes exchanging it, even when both volumes allocate the same local object numbers. A writable clone gets a fresh live identity and can share unchanged storage. Keep history by identity, with human names as movable bookmarks. Several bookmarks can name the same snapshot. A browse operation selects an exact version. A restore starts a fresh writable history and preserves the source. Keep shared ancestors and storage as long as anything still needs them. See [D10](08-disk-and-recovery.md#d10--object-identity-across-names-and-histories) for object IDs within branches.

### Saving a RAM workspace

Freeze a root briefly, then keep working while that immutable snapshot moves. A saved copy on disk can seed a new RAM workspace. The transfer can also go between persistent volumes. Transfer the selected state and the history the user chooses. Never serialize process addresses, active opens or authority.

1. Identify the source history, snapshot and any common base. Send a complete state when no usable base exists. An incremental transfer can omit data the receiver proves it already holds.
2. Stage the incoming objects privately. Preserve relationships, shared data and history identity across changes of physical layout. Map local IDs into the receiving filesystem as necessary. Compare identity and content before reusing a claimed match. A name collision alone cannot prove that two histories belong together. The same immutable identity with conflicting contents is an error. Never overwrite the good copy.
3. Publish only after verifying completeness and, for a saved disk copy, meeting the disk durability contract. Repeating an identical transfer is harmless. An interrupted transfer leaves the previous destination usable. Reclaim incomplete work. Salvage of fragments belongs to a possible future recovery tool.
4. Advance a selected destination automatically only when ancestry and the requested operation are unambiguous. If both sides changed after the common snapshot, keep both tips and report **“Can’t merge histories automatically.”** The user chooses what to keep, branch or reconcile. Neither timestamps nor matching names decide.

**Example.** Save R1 from RAM, edit to R2 and save again. With the disk still at R1 the receiver can advance. If the disk has its own D2 based on R1, preserve R2 and D2 separately. A later import of R1 must not silently rewind either branch.

### One dataset, two write policies

Choose the policy for the dataset as a whole. A contained stream cannot quietly disable history for part of an ordinary tree. Allocation preferences such as contiguous runs can make sense separately for individual streams.

| Capability | Copy on write | Prefer in-place writes |
| --- | --- | --- |
| Contents | Full object and directory model, with administrative children | Leaf with a flat set of named streams and properties |
| Ordinary writes | Publish a new version and retain referenced old blocks | Overwrite exclusively owned data when safe. Preserve shared or retained data first. |
| Historical views | Retain a branching snapshot history and bookmarks | Explicit, flat checkpoints only. No nested histories inside the image. |
| Writable clones | Branch from a snapshot | Branch from a retained checkpoint into a peer image. Either side can change. |

For a virtual disk, checkpoint A and start writable B. On the first write to a shared region by **either** image, preserve the old bytes for every remaining owner. Once a region is exclusive and no checkpoint or other guarantee protects it, an in-place update becomes possible. A write to B must never change A’s checkpoint. The image owner must coordinate application consistency. A checkpoint of a busy database cannot promise a clean shutdown. A writer that requires uninterrupted in-place access to every block must give up shared checkpoints and clones or arrange for private copies first.

Try copying a whole aligned writable unit reported by the storage stack when a smaller part changes. Measure write amplification and space use against page-sized copying. The media geometry, efficient transfer size and power-loss atomicity are separate facts. A preference for large contiguous extents is no promise of an atomic overwrite. Specify the reduced save and crash guarantees explicitly before enabling this mode. The [pager’s VM dataset](08-disk-and-recovery.md#vm-dataset) retains its separate exclusions.

**Organization.** Put related images, clones and history views beside one another under an ordinary dataset, so a user can browse them and share policy without descending into a giant stream. This is a convenient layout. Root-level images remain valid. A dedicated clone manager can wait.

### Retention and space

Supply a generous, volume-size-aware default snapshot policy at format time, with room for system maintenance. Show the space retained by shared references and the space deletion could actually free. Keep explicit user holds and required boot states distinct from automatic history. Thin eligible history under the chosen policy, respecting the [hard recovery reserve](08-disk-and-recovery.md#allocation-groups-and-pressure). Never promise that deleting one snapshot frees all its apparent bytes. Exact limits and the administrative interface remain open.

## Acceptance cases

| When | Exercise | Required observation |
| --- | --- | --- |
| Stage 0 · Files | Run 09-AM and 10-AX–AY. Create scratch, try removing a nonempty directory, remove its file and try again. | The linker sees complete published bytes. Only authorized empty removal succeeds. A scratch grant reaches no product. |
| Stage 0 · Pressure | Repeat [one page short](#one-page-short) with a held reader. Try a competing writer, deletion during edit, failed close, fresh save and deletion with no growth capacity. | Both published revisions remain exact for their readers. Match every charge through final release. Return no page on account of name removal alone while a reader still needs it. |
| Stage 0 · Recovery | Request durability, interrupt before and after acceptance, stop the service and inspect a monitor buffer. Reset with published files present. | A healthy draft remains usable after refusal. No false confirmation, automatic retry or partial publication. The monitor still works without the service. After reset no RAM file or old grant returns. |
| Resident service | Grow, pin an old view, delete, release and restart at a different mapping. | Only unreferenced pages return. The last publication survives service loss. Reset loses it. |
| Transfer | Interrupt a save, retry, diverge and present conflicting bytes under an existing identity. | No partial state becomes visible, no duplicate history appears and neither conflict destroys the earlier state. |
| Administration | Override and suppress mountpoints, restore a parent and write to both sides of an image clone. | Mounts respect grants, child histories stay independent and retained bytes remain unchanged. |
