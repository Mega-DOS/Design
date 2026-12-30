# What can we promise a build on the 128 MiB workstation?

*Co-authored by Mega-DOS contributors and OpenAI Codex. Grok’s [review via Grok-Bot](https://github.com/Mega-DOS/Design/issues/42) prompted this estimate.*

**Both planned builds fit without swap in the model**, even with 49 MiB withheld, when the RAM volume starts empty. The [Wayfinder #21](https://github.com/Mega-DOS/Design/issues/21) model keeps the ordinary build at 32 MiB, the largest translation or checked link at 48 MiB and the Executive at 8 MiB. Leave the difference available for costs we have yet to measure.

[P1](../docs/specs/02-reference-machine.md#p1--two-workloads-to-demonstrate) requires everyday work without swap. Aim to do the same for the offline rebuilds. Use **49 MiB** for firmware, low memory and holes at handoff and wherever release remains unproven. Use **7 MiB** to model the [measured Stage 0 state](https://github.com/Mega-DOS/Core/issues/60#issuecomment-8130384616) after takeover. Charge the actual unavailable frames on every run. The independent Stage 1 boot still needs its own evidence.

## What the guest measured

[Core at `1bdb9b2`](https://github.com/Mega-DOS/Core/tree/1bdb9b295da1f723f4d9d3c737582304a9e7a7de) put former boot services frames into the allocator and [used them for a process stack](uefi-reclamation.md#putting-the-frames-to-work). The saved QEMU run `run-xlb2a9a4` covers one CPU on `pc-q35-10.0`, two OVMF pairs and two consoles. Each row accounts for **32,768 frames of 4 KiB**. Add the two pools to get free frames at the idle prompt. Free, live image and other withheld frames sum to the whole machine.

| Boot | Usable conventional | Released boot services | Free | Live image | Other withheld |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference, serial | 19,675 | 10,689 | 30,364 | 655 | 1,749 |
| Reference, VGA | 19,651 | 10,713 | 30,364 | 655 | 1,749 |
| UTM, serial | 22,741 | 7,816 | 30,557 | 655 | 1,556 |
| UTM, VGA | 22,678 | 7,879 | 30,557 | 655 | 1,556 |

Reference firmware releases **41.75–41.85 MiB**. UTM starts with more conventional memory and releases **30.53–30.78 MiB**. The allocator excludes the low MiB, including 159–160 conventional frames and the 96-frame PC hole. External device windows cost no installed frames. The resulting free pools are **118.61 MiB** and **119.36 MiB** respectively, before the workstation exists.

The largest withholding outside the live image is 12,462 frames before release and 1,749 afterward. Rounding up to whole MiB leaves 82 frames of margin at 49 MiB and just **43 frames (172 KiB)** at 7 MiB. The 42 MiB difference is the change in the two rounded allowances. Never add a fixed 42 MiB to a boot map. Count each outstanding hold until retirement, including loader-only pages covered by [02-Y](../docs/specs/02-reference-machine.md#acceptance-cases).

The live image grew by 12 frames since the [earlier measurement at `d3f615d`](https://github.com/Mega-DOS/Core/issues/57#issuecomment-8112508799). Its 2,620 KiB includes the 2 MiB Monitor pool, allocator metadata and mapping window. The ledger below replaces the 655-frame charge with a 4 MiB image allowance. The largest conventional runs before release were 10,157 and 10,806 frames, both smaller than a 48 MiB build. Support scattered physical frames and test fixed, aligned placements separately with the [placement planner](https://github.com/Mega-DOS/Core/blob/1bdb9b295da1f723f4d9d3c737582304a9e7a7de/microkernel/docs/placement.md).

## Proposed spending limits

The maps and allocator counts above are guest measurements. The following figures are **trial allocations** to test with the next implementation. Count each physical page once. Each additional mapping still needs its own bookkeeping. The figures include no optional increases, purgeable caches or optional Monitor job.

| Owner or purpose | MiB | Frames | What the allowance buys |
| --- | ---: | ---: | --- |
| Firmware, low memory and holes | 7 | 1,792 | Worst measured withholding after release rounded up |
| HAL, microkernel and machine monitor | 4 | 1,024 | Entire present image, including its pool, plus 369 frames for growth |
| Additional kernel accounting | 2 | 512 | Try 32 bytes per installed frame for 1 MiB. Use the other MiB for grants, ancestry, targets, wait records, staging and process state |
| Additional translation tables | 1 | 256 | CPU and DMA mappings beyond those already in the image |
| Kernel emergency paths | 1 | 256 | Additional protected execution, fault records, cancellation, revocation and device containment |
| Resident paging path | 2 | 512 | Pager code, slot map, stacks, transfer buffers and dedicated queue storage. Carry the same allowance with swap disabled for comparison |
| Executive job | 8 | 2,048 | Essential services and protected progress within one guarantee |
| DOS shell | 1 | 256 | Independent prompt and job control client |
| Full-screen editor | 4 | 1,024 | Code, stack, document, unsaved changes, undo and bounded save workspace |
| Full build job | 48 | 12,288 | Driver, active tool, private drafts, runtime, checks and work sponsored in services |
| **Uncommitted** | **50** | **12,800** | Difference available to absorb estimation error, with the editor still open |
| **Total** | **128** | **32,768** | **Stage 1 stress case with no swap and an empty RAM volume** |

The first five rows leave 113 MiB. The pager takes 2 MiB from that as a [J5 system reserve](../docs/specs/01-jobs-and-memory.md#j5--admission-and-ordinary-allocation), even if implemented by an Executive process. Its dedicated pages stay outside the Executive's ordinary guarantee. Common driver pages remain charged once to their owner. That leaves **111 MiB for ordinary jobs** after release, or 69 MiB with the original reservation. Admission still needs grants, queue slots and mappings. For scale, [4,096 independent opens](open-grants.md#two-candidate-layouts) would consume 160 KiB for one proposed grant and target layout alone. Measure the additional records and reject a launch that cannot pay for them.

### Protecting services within the Executive

**Keep the Executive at 8 MiB.** Try 6 MiB for services, 1 MiB for one essential file operation and 1 MiB for control and recovery. Protect the last two independently within the Executive's resident guarantee. [E3](../docs/specs/10-executive-and-dos.md#e3--keeping-control-of-a-build) requires inspection, cancellation and fault handling to work even if the file operation stalls.

| Executive responsibility | KiB | Frames | What must fit |
| --- | ---: | ---: | --- |
| Supervisor | 512 | 128 | Startup and restart authority, service status, watchdog and minimal diagnostics |
| Console driver and console service | 1,024 | 256 | 512 KiB each for serial I/O, terminal state and switching back to the prompt without disk access |
| NVMe driver | 512 | 128 | Controller state, fixed DMA queues and buffers, tracking outstanding transfers and discards |
| File service | 2,048 | 512 | Mounts, opens, streams, bounded metadata walks, publication, receipts and restartable reclamation |
| Object manager and program launcher | 1,024 | 256 | 512 KiB each for namespaces and for launching, inspecting and stopping jobs |
| Machine state and health checks | 1,024 | 256 | Settings, migrations and trial checks. Count the startup peak until workers can exit |
| **Service subtotal** | **6,144** | **1,536** | **First four rows through the independent read cost 4 MiB** |
| Essential file operation | 1,024 | 256 | One authorized operation in bounded steps, including completion or reconciliation |
| Control under pressure | 256 | 64 | Independent console, fault reporting, job inspection and cancellation work |
| Restart workspace | 256 | 64 | Prepare, launch and test one replacement, including bounded recovery checks |
| Old pages still charged | 512 | 128 | Extra capacity while some of the failed service's pages remain unavailable |
| **Total** | **8,192** | **2,048** | **2 MiB protected against ordinary demand** |

Follow the [startup order and resident roster](../docs/specs/10-executive-and-dos.md#proposed-resident-services). Include code, read-only data, runtime state, worker stacks and fixed buffers in each service's row. Count shared pages once across [separate processes](../docs/specs/08-disk-and-recovery.md#d6--services-in-the-executive-job). For scale, the current Core [read launch](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/microkernel/process.c#L44-L50) declares eight pages plus [five report pages](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/drivers/include/public/md/drivers/nvme.h#L32), **52 KiB** already inside the boot image. This single read gives no bound for a concurrent read/write driver.

Charge client work to its [sponsoring job](../docs/specs/01-jobs-and-memory.md#sponsoring-executive-work). Published `RAM:` contents keep their own backing through service failure. Keep optional providers such as archive readers and indexers off the startup path. Refuse an ordinary sibling's next page at 6 MiB even when both reserves are idle. Only the selected operation can use its protected resources. Each admitted request still has to pay for [its own safe failure](../docs/specs/01-jobs-and-memory.md#j8--resource-accounting-and-safe-failure).

For the file operation, try a 64 KiB transfer window and space for both old and new versions of a 32-page metadata path. This leaves **704 KiB** for allocation, checksums, publication, deferred releases and unwinding. Measure the deepest supported update and a deletion that frees nothing. Reserve revision pins, disk space and I/O slots separately under [D8](../docs/specs/08-disk-and-recovery.md#allocation-groups-and-pressure).

#### Can the file service live in 2 MiB?

**Keep 2 MiB for the file service.** Start with the [first RAM workspace](../docs/specs/11-datasets.md#the-first-ram-workspace), plain files and the operations needed for the build. Grow the shared object, tree and transaction code incrementally. Gate extensions on [required format features](../docs/specs/08-disk-and-recovery.md#finding-a-native-volume). Refuse unsupported volumes. Always honor recovery and integrity rules for the format in use.

Read snapshot roots and metadata paths as needed. A flat bitmap with one bit per 4 KiB block on a 16 TiB volume would take 512 MiB by itself. Even on a small volume, attaching one 4 KiB buffer to each of 1,024 opens would cost 4 MiB. Allocate transfer buffers per active request.

| File service allowance | KiB | What to test |
| --- | ---: | --- |
| Linked image and constants | 512 | Disk and RAM engines, integrity checks, runtime, dispatch tables and diagnostics |
| Stacks | 128 | Four 32 KiB stacks, subject to the [linker's stack bounds](../docs/specs/06-base-languages.md#static-stack-bounds) |
| Fixed state | 128 | Mounts, queues, indexes, locks, heap bookkeeping and live runtime state |
| Opens, pins and transactions | 256 | Compact records for the entire service, including protected slots |
| File and directory metadata | 256 | Shared window for paths, object records and extent lookups |
| Publication and repair | 256 | Selectors, checksums, receipts, checkpoint and replica buffers. Stream copies and serialize publication |
| Allocation and reclamation | 256 | Up to 64 resident leaves for counts and deferred work |
| Sizing margin | 256 | Cover underestimated code, data or peak overlap |
| **Total** | **2,048** | **512 frames, with no draw on either Executive reserve** |

For scale, try 1,024 opens at 128 bytes each, 1,024 distinct revision pins at 64 bytes and 256 transactions at 256 bytes. These are record size targets. Many opens may share one pin. Reserve some slots for essential work and retain charges through cancellation. Charge the [kernel's grant records](open-grants.md) separately. Variable names, drafts and per-request I/O need explicit sponsorship. The service cannot retain an unlimited cache when a client exits.

**What the host could check.** The [leaf cache experiment](../scripts/model-file-service.py) repeats the [1 GiB pin fixture](depth-first-reclamation.md) in memory. Walk 255,741 nodes, park 1,024 final releases behind live readers, then reopen with only the disk image. The walk peaked at 20 allocator leaves (80 KiB). Rebuilding pending work touched 138 distinct leaves (552 KiB). Evicting clean leaves kept the restart within 64 frames. Dirty leaves stay until publication.

| Release order | Drops per batch | Peak leaf space without a cap | Page writes to drain without a cap | Result with 256 KiB |
| --- | ---: | ---: | ---: | --- |
| Record order | 1,024 | 552 KiB | 291 | First batch refused |
| Record order | 64 | 44 KiB | 486 | Completed |
| Every ninth record, wrapping | 64 | 284 KiB | 2,410 | First batch refused |
| Every ninth record, wrapping | 32 | 144 KiB | 2,587 | Completed |

Both refusals preceded any write. Each successful capped run reproduced every stored page of its uncapped counterpart and recovered all 1,024 slots. **Check the distinct pages a batch will dirty before admitting it.** A count of releases alone missed the difference between 44 and 284 KiB. Split reclamation at safe checkpoints. An atomic save must still publish as one unit. Stage its draft incrementally and reserve the final publication and failure costs before accepting it.

The experiment charges a 4 KiB frame per cached allocator leaf. It excludes the host image, Python objects, selectors, encoded writes and the rest of the service. The largest unknowns are the linked image and the simultaneous buffers for a fragmented save with reclamation active. An image of 768 KiB spends all the sizing margin. Measure a cold mount, that save, cancellation and restart on the guest with both Executive reserves protected. Revisit the split if mandatory work exceeds 512 frames.

#### Borrowing idle RAM for clean reads

Build and test the uncached path first. Try [J7 purgeable pages](../docs/specs/01-jobs-and-memory.md#j7--optional-allocations-and-pressure) outside the 2 MiB service cost and the 8 MiB Executive guarantee. Use only genuinely spare RAM after commitments and reserves. Never increase the guarantee to keep a hit. Avoid caching drafts, dirty pages, live recovery records or the only copy of any `RAM:` contents. Bypass the cache for independent disk verification.

Start with clean 4 KiB blocks from immutable, verified disk revisions. Check access and pin the requested revision before lookup. Give each stream revision a unique nonzero identifier covering the volume incarnation, history, object, revision and stream. Never recycle it while a tag can survive. A new revision gets a new identifier. A restart discards the cache.

Try one possible slot per key. A collision replaces the old entry. Protect one page and learn atomically whether its contents survived. If protection fails or the page was purged, take the normal read path. Release protection immediately after copying. The kernel can discard idle pages without disk I/O or a file service callback. While a copy is active, charge its page under [J5](../docs/specs/01-jobs-and-memory.md#j5--admission-and-ordinary-allocation). An idle page counts as available only if the kernel can actually withdraw it in time.

The [cache probe](../scripts/measure-file-cache.c) tries 256 slots, up to **1 MiB of optional payload**. It adds **278 bytes of x86-64 text and 4 KiB of fixed tags** with Apple Clang 21.0.0. Count the tags inside fixed state and the text inside the image. The host checked misses, loss, collisions, protection refusal, a busy page and complete withdrawal. The object leaves two protection calls unresolved. It excludes kernel implementation, mapping costs, view management, synchronization and the disk path. No hit rate or speedup is assumed.

Compare cache disabled, enabled and forcibly emptied during the same build. Count extra code in both linked images, actual page table and kernel records, reads avoided and cancellation latency. Keep the feature only if the saved I/O justifies its cost. With swap off and the RAM volume empty, withdrawing all idle pages makes the final 50 MiB available in the stress case (8 MiB without release). One still protected page reduces that offer by 4 KiB until release.

```sh
out=$(mktemp -d)
clang -std=c23 -O2 scripts/measure-file-cache.c -o "$out/cache"
"$out/cache"
clang -std=c23 --target=x86_64-unknown-none-elf -Oz -ffreestanding -mno-red-zone -mgeneral-regs-only -c scripts/measure-file-cache.c -o "$out/cache.o"
xcrun llvm-size -A "$out/cache.o"
xcrun llvm-nm -u "$out/cache.o"
```

#### How much must survive a restart?

Size for **one replacement after containment**, with the entire file allowance occupied. Keep control runnable on independent workers with reserved receive and reply capacity. No step can wait for a failed worker's lock or depend on loading code through the failed service. Try keeping verified, immutable restart images accessible to the supervisor within the standing costs. Count any additional copies. The kernel's separate emergency provision must already cover revocation and device containment even if the supervisor itself dies.

After [teardown](../docs/specs/07-microkernel-and-hal.md#worker-loss-and-service-teardown), count how much of the old allocation can safely serve the replacement, including clean code it can reuse in place. Subtract that from the replacement's footprint. **At most 512 KiB of additional pages fit** while control and restart workspace are both full.

- A fresh 512 KiB driver fits even if all 128 old frames remain charged. Device access still requires a proven fence, known device state and fresh grants under [K7](../docs/specs/07-microkernel-and-hal.md#k7--recovery-or-system-stop).
- A full 2 MiB file service needs **384 of its 512 frames** available to it. At 383, wait for safe release or leave the service offline. Holding all 512 old frames unavailable through a full replacement would cost **9.5 MiB** for the Executive at this peak. Rebuild the reserve before admitting more work that depends on it.

Test at zero free backing. Stall a save, return to the prompt and cancel the build. Separately fail the file worker and the storage driver after delivery. Keep the edit and save ID in the editor's own job. Query the [original receipt without repeating the write](../docs/specs/10-executive-and-dos.md#e5--when-a-service-fails). Keep uncertain storage closed to writes. If integrity cannot be protected, follow K7 immediately. The host calculation checks page limits only. The guest must demonstrate progress and measure peak pages, workers, grants, queues and device slots together.

### Inside the build job

Use [one translation at a time](../docs/specs/09-native-tools.md#n1--a-build-on-the-workstation). End the translator before compiling generated C, end the compiler before assembly and use named disk intermediates. Hold the same job commitment until the build ends. Compile and link peaks do not add unless their lifetimes overlap.

| Trial use in MiB | Ordinary compile | Largest compile | Checked link |
| --- | ---: | ---: | ---: |
| Driver, executable, runtime, stacks and diagnostics | 4 | 4 | 4 |
| Input, output, private draft windows and sponsored I/O | 4 | 4 | 4 |
| Source, preprocessing and syntax | 16 | 24 | 0 |
| Code generation and proof records | 8 | 16 | 0 |
| Archive validation, symbols and relocations | 0 | 0 | 16 |
| Call graph, stack and effect checks | 0 | 0 | 16 |
| Layout and image construction | 0 | 0 | 8 |
| **Total** | **32** | **48** | **48** |

**Keep 16 MiB for the graph, stack and effect checks.** The [checked-link experiment](checked-link.md) filled that allowance with 86,016 routines and 688,128 calls from a synthetic linked image. The original example of 65,536 routines and 524,288 edges uses 12.25 MiB including traversal and stream buffers. Budget for expanded targets. Decide whether to [share verified target sets](checked-link.md#is-sharing-target-sets-worth-doing-now) when the native tools can measure repetition, peak workspace and scratch files for each selected unit.

The [TinyCC host probe](native-compiler.md#what-the-host-experiments-showed) saw a median largest step of 6.08 MiB with separate compilation. It gives a reason to try sequential tools. It cannot size the native compiler, language runtime or checks. Measure the assembler, translator, generators and image tools against the same job allowance.

## Simultaneous commitments

Subtract unavailable frames, system reserves, temporary overlap and published RAM volume contents from installed RAM to obtain `R`. Use `S = 0` throughout this table. Count the larger of each job's minimum and its distinct pinned ordinary pages. All pins here fit within the minima. Separately fund every approved maximum `g`, including its unused part. **Left** is unpromised backing, `R + S − sum(g)`. Actual resident use still needs measurement.

All figures except pins are MiB. The last two pairs show the same commitments with 49 MiB withheld and with 7 MiB withheld. At handoff the firmware pages are still unavailable.

| Phase | Minima | Pins (frames) | Sum of g | R, no release | Left | R, after release | Left |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Handoff and kernel relocation | 8 | 128 | 8 | 63 | 55 | — | — |
| First independent service read | 8 | 128 | 8 | 67 | 59 | 109 | 101 |
| Stage 0 tool replacement | 24 | 192 | 40 | 67 | 27 | 109 | 69 |
| First workstation built on Stage 0 | 25 | 208 | 57 | 67 | 10 | 109 | 52 |
| Stage 1 pager probe | 8 | 128 | 8 | 69 | 61 | 111 | 103 |
| DOS prompt | 9 | 144 | 9 | 69 | 60 | 111 | 102 |
| Editor and ordinary build | 29 | 240 | 45 | 69 | 24 | 111 | **66** |
| Offline compile or checked link, editor closed | 25 | 208 | 57 | 69 | 12 | 111 | **54** |
| Full link with editor retained | 29 | 240 | 61 | 69 | 8 | 111 | **50** |
| Same link and editor, full 32 MiB `RAM:` | 29 | 240 | 61 | 37 | 24 short | 79 | **18** |

- **Startup** includes 4 MiB for a second kernel copy and 4 MiB for temporary loader, handoff, tables and scratch above the permanent allowance. Keep the latter through the read. Budget all 8 MiB of service capacity from handoff, including any startup modules already staged in their final pages. A live loader or extra copy surviving a transition remains charged. If release has yet to occur, use the first pair of columns. Booting the new image follows the build and resets the ledger.
- **Stage 0** includes 4 MiB of published `RAM:` files including metadata during both builds. The first workstation build keeps a 1 MiB line editor alongside the tools. Stage 0 has no pager or swap. Prove that completed tools reopen from disk. Track any additional published RAM pages separately from the producer's private drafts.
- **Jobs** have equal minima and maxima for the Executive, shell or line editor, and full-screen editor. The build has a 16 MiB minimum and requests 32 or 48 MiB. Try 128, 16, 32 and 64 pinned frames respectively. Count aliases of a pinned frame once until the last pin ends. Disable optional growth and caches. A shortfall means admission must shrink the offer or fail.

## Where the budget breaks

**The full-volume pressure test can absorb 25 MiB of withheld RAM without swap.** Allow 10 MiB for kernel and pager, 61 MiB for the jobs and 32 MiB for published files. If firmware and other holds account for 49 MiB, the allocator must recover 24 MiB to grant the full request. With one more frame withheld the full offer fails. Every additional MiB spent elsewhere reduces that tolerance by one MiB.

1. **Ask for the last page.** With the editor open and an empty volume, the old 16–80 MiB build request now gets all 80 MiB after release. Raise the preference to 160 MiB to reach the limit even at maximum swap. With swap disabled, J5 offers **98 MiB** after release or **56 MiB** without it. One further frame of required backing must fail, whether for a new job or as an increase in the requested minimum. These limits test admission. Keep the planned link at 48 MiB.
2. **Cancel at that peak.** Transfer 64 still device-reachable frames to a reserve as the build guarantee ends. The next identical request can get 97.75 MiB until retirement, then 98 MiB. Without release it gets 55.75 MiB, then 56 MiB. Keep the editor's 4 MiB throughout. In the guest, block a file operation, inspect and cancel the build and check the unsaved bytes and previous executable independently.
3. **Fill the RAM volume.** The [32 MiB ceiling](../docs/specs/11-datasets.md#the-permanent-ram-volume) reserves nothing at boot. With that much published, the largest build offer is **66 MiB** after release or **24 MiB** without it. Start the 48 MiB job first and the volume can grow to 32 MiB or 8 MiB respectively. A transfer to volume ownership must leave every remaining promise backed.
4. **Vary offline backing.** Compare 0, 16 and 32 MiB of usable swap. Count it only after the independent read, exclusive reservation and successful resident write/read probe. A failed probe leaves `S = 0`. With the editor open, verified release and 16 MiB of swap, the largest build offer is 114 MiB. Pinning 98 MiB fits exactly. One more pinned frame fails the resident test even with backing available.

**Why stop at 32 MiB?** The [offline ceiling](../docs/specs/02-reference-machine.md#p1--two-workloads-to-demonstrate) allows as much additional backing as a full RAM volume occupies. With 49 MiB withheld, the 48 MiB link, editor and full volume fall short by 24 MiB without swap. A 16 MiB reservation still leaves an 8 MiB shortfall. At 32 MiB the same commitments leave 8 MiB spare. These extra trials explain the ceiling. The required pressure test still runs with swap disabled.

Swap cannot move the volume itself out of RAM or increase the resident limit. At 4 KiB per page, 32 MiB supplies 8,192 usable slots. Check that the pager and its slot map fit their resident allowance. Measure peak slot use, traffic, build time and progress with all slots busy. The model establishes no minimum swap requirement for a real rebuild.

## Reproduce and replace the estimates

Run the [host model](../scripts/model-workstation.py) from Design. The second command checks the original four maps and the four allocator maps against the saved Core reports. It also compares the new pools with the guest counters and requires the frame pressure scenarios to have passed.

```sh
python3 -B scripts/model-workstation.py
python3 -B scripts/model-workstation.py --reports ../Core/.build/regression/run-m3k8nbxl \
  --reports ../Core/.build/regression/run-xlb2a9a4
python3 -B scripts/model-file-service.py
```

For each phase retain the boot and build identities, actual owners, distinct resident frames, table and pin counts, minima, requested and approved maxima, unused commitments, demonstrably reclaimable frames and last device reference. Record disk scratch, reserved and used swap, paging traffic, elapsed time and input latency separately. When a limit fails, record the first refused operation and surviving outputs before revising it.

Keep #21 open. Replace the startup and service estimates with [#20](https://github.com/Mega-DOS/Design/issues/20) and [#13](https://github.com/Mega-DOS/Design/issues/13), size handles and ancestry with [#14](https://github.com/Mega-DOS/Design/issues/14), challenge progress with [#16](https://github.com/Mega-DOS/Design/issues/16) and [#19](https://github.com/Mega-DOS/Design/issues/19), and reconcile both rebuild inventories with [#39](https://github.com/Mega-DOS/Design/issues/39). P1 still requires the two native generations, fresh disk reads and continuous isolation.
