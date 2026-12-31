# When a build exceeds its memory target

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Keep the successful build and report the overrun** if the only limit crossed was a planning estimate. A target helps its owner decide what to measure or change. It supplies no storage. Check the actual request, the backing promised to the job and any required proof independently. A build can finish and still fail workstation qualification.

This [Design #50](https://github.com/Mega-DOS/Design/issues/50) example uses host checks of the production compiler, its ordinary FILTER client and the critical boot path. The trial targets here and the [workstation estimates](workstation-memory.md#proposed-spending-limits) guide measurement. Only admission and allocation establish what the build can use.

## A warning on a successful translation

Give the **compiler maintainer** a trial target of **45 live intermediate representation (IR) rows per function**. Run the unchanged [597-byte FILTER caller](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/filter.c) twice. Compare the same observation first with a control target of 46, then with 45. These are comparisons outside the compiler. Neither value enters the translation.

| Target | Measured peak | Peak minus target | Usable reserve | Rows left | Outcome |
| ---: | ---: | ---: | ---: | ---: | --- |
| 46 | 46 | 0 | 127 | 81 | Success |
| 45 | 46 | +1 | 127 | 81 | Success with a warning for the maintainer |

The [six fixed arrays](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/parts/nodes.inc) reserve 128 rows of two one-byte tags and four eight-byte words. Their **4,352 bytes** include 34 for the zero sentinel, 1,564 for the peak and 2,754 unused. The whole allocation stays charged when the function ends. The next function can reuse it. The [independent check](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/check_ir.c) also sees 46 rows before code generation.

Both runs returned zero with identical 1,487-byte assembly and 701-byte log. The caller object matched an independent 692-byte expectation. Linking it with the helper and stream entry in all six orders produced the same checked 2,560-byte image. The maintainer can now inspect which operations created the extra demand, compare other inputs and decide whether to revise the estimate or reduce live rows. Review the cost to concurrent work before changing storage.

Repeat the measurement for a changed input, compiler or layout. Count live inputs, tables, staging, stack and simultaneous outputs before claiming a whole-job peak. A row count alone cannot support that claim. Recheck stack evidence when the image, runtime, machine or calling path changes.

## Where work stops

Keep each attempted destination separate. Withhold any short write from the next step. The host kept the source, completed assembly, diagnostics and linked program intact through both compiler refusals. A fresh translation and link reproduced the program byte for byte.

| Check | Exact fit | First refusal | Recovery observed on the host |
| --- | --- | --- | --- |
| Same caller, output stream | 1,487 bytes | With room for 1,486, the last byte fails. Exit 1, `byte 597 - output full`. The internal 32,768-byte staging array still fits. | Retain the incomplete 1,486-byte prefix separately. Restore room and reproduce the assembly and log. |
| [Compiler IR boundary](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/external.py) | 127 rows give 7,084 assembly bytes | Add one negation. The request for row 128 fails before a store, even with a planning target of 128. Exit 1, `byte 42 - IR limit`, no assembly. | Retry the fitting input in the same compiler instance. Both the boundary output and the original caller reproduce. |
| [FILTER with host streams](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/check_filter.c) | 4,099 bytes in and out | With room for 4,098, the last write fails. Exit 2 with exactly the transformed prefix. | The original input and complete output survive. A full retry returns zero and reproduces every byte. |

For FILTER, repeat bytes 0 through 255 sixteen times and append `00 0D FF`. Add one modulo 256 to each byte. The final three output bytes are `01 0E 00`. Clang ran the C client with instrumented streams on the host. The linked AMD64 image was checked as data.

**Check sizes before reserving.** Start [C4](../docs/specs/06-base-languages.md#c4--allocation-and-failure) with 8 bytes used for overhead in an aligned 4,096-byte arena. Check the cursor before subtraction. The remaining 4,088 bytes hold 511 eight-byte words. Reject 4,089 bytes or 512 words.

For an unsigned 64-bit byte count, multiplying `2^61 − 1` by eight fits. One more word would wrap the product to zero. Test `n <= available / 8` before multiplying. That also rejects representable sizes beyond the arena. Each refusal left the bytes, cursor and output offset intact. The exact request then succeeded.

## How much the job can obtain

Use the [model](../scripts/model-workstation.py) with no verified release, an empty RAM volume and swap disabled. These are **illustrative balances** in 4 KiB pages. Of 32,768 frames, withhold 12,544, charge 2,048 for the kernel and reserves and 512 for the resident pager. This leaves `R = 17,664` for ordinary jobs and `S = 0`.

The Executive, prompt, editor and build together commit 11,520 pages, including unused promises. Their resident floors total 7,424, with all pins inside those minima. Under [J5](../docs/specs/01-jobs-and-memory.md#j5--admission-and-ordinary-allocation), resident room is 10,240 pages but only **6,144** remain to commit. Try each additional job against that same starting state.

| Minimum | Preference | Launch result |
| ---: | ---: | --- |
| 6,144 | 6,144 | Reserve the full 6,144 atomically. Even one more committed page would lack backing. |
| 6,145 | 6,145 | Decline before launch. Resident room alone cannot pay for the promise. |
| 6,144 | 6,145 | Approve 6,144. Refusing a later increase leaves that guarantee intact. |

A failed admission leaves all earlier promises intact. Retry with the fitting request. Returning pages within a job leaves its guarantee in place. A valid allocation within that guarantee cannot lose its backing to a competing job. Charge system costs and protect [inspection, cancellation and cleanup](../docs/specs/01-jobs-and-memory.md#j8--resource-accounting-and-safe-failure) first.

A fallible request can report exhaustion. If a process cannot obtain storage required to continue, [terminate that process immediately](../docs/specs/01-jobs-and-memory.md#when-an-application-runs-out-of-memory) without relying on its cleanup. Losing backing already promised is a system fault.

## Why the critical build still fails

The ordinary compiler's [earlier Q35 trace](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/README.md#measure-the-compiler-stack) reached 4,032 bytes on a deep input. The host reproduced the assembly-specific calculation of 4,032, rejected a 4,031-byte comparison budget and demanded review for changed assembly. The actual program requests 16 KiB. A sample establishes only what that run reached.

The [critical build](../docs/specs/06-base-languages.md#first-independent-kernel-build) has a stronger obligation. Check source cycles before optimization, then cover every permitted entry, helper, indirect target, assembly path, stack switch and overlapping handler in the final code. [C6](../docs/specs/06-base-languages.md#static-stack-bounds) and [N3](../docs/specs/09-native-tools.md#required-stack-bounds) require a conservative bound on every execution stack.

- **Known local cost.** The NVMe driver's limiting path is `nvme_main → run → read_disk → read_blocks → submit → driver_relax`. Frames cost 8 + 56 + 56 + 40 + 56 + 0 bytes. Six return slots including the startup call add 48. The local checker accepts a trial budget of 264 bytes, refuses 263 and accepts 264 again. Removing the leaf leaves an unresolved call. The actual control uses 4,096 bytes. These checks cover only the local path.
- **Missing bound.** In the combined EFI image the path `efi_entry → efi_main → show_failure → firmware_blt` reaches the graphics protocol call at byte offset 16. Local cost through the call is 1,912 bytes including the outgoing return slot. The firmware target's frames, overlap and possible synchronous re-entry are unknown. Neither a sample nor a larger allowance fills the gap. Omitting the failure frame or bridge edge fails the local check. Restoring both recovers the local result.

Core deliberately stops the independent build with `C6/N3 proof missing`. The control has no publication destination. A retry preserved the combined EFI and non-booting example. The complete loader, kernel and driver proofs remain open.

Compare the **complete** bound with each [explicit positive byte budget](../docs/specs/09-native-tools.md#explicit-stack-budgets) before rounding. Equality passes. Reject a missing, zero, unrepresentable or exceeded budget. Never raise it automatically. Check page rounding for overflow. A change from 4,096 to 4,097 approved bytes costs one additional 4 KiB page per live instance. Keep the [guard](../docs/specs/04-execution-abi.md#stack-allocation-and-guard-pages) outside usable storage. Charge boot stacks to physical RAM and user stacks against job guarantees. Retry publication only with matching evidence for all paths.

## What qualifies on the reference machine

[M3](../docs/specs/02-reference-machine.md#m3--physical-accounting) counts all RAM banks from reset on the one-CPU Q35 machine. **128 MiB is 32,768 frames of 4 KiB.** One more installed frame fails even if idle. Include firmware holds until verified release, count shared frames once and charge every mapping's bookkeeping. Report peak simultaneous RAM, reservations, minima, commitments, reserved swap, peak use, traffic and intermediate storage separately.

- **Interactive P1.** Keep swap disabled throughout the session, including the background build, error, correction and run. Keep the prompt responsive and the unsaved edit intact. A shortfall fails even if a later experiment succeeds with swap.
- **[Stage 0 offline replacement](../docs/specs/02-reference-machine.md#when-the-tools-exceed-ram).** Try the entire replacement with zero swap first. Record the first shortage and overlapping lifetimes. Run tools sequentially, release dead storage, eliminate copies and try explicit scratch. Only a measured remaining pageable deficit can justify a [separately authorized retry](https://github.com/Mega-DOS/Design/issues/20#issuecomment-8265863705). Reserve just that deficit, at most 8,192 pages (32 MiB) system-wide. Hold it fixed through reset, clean repeat and tests. Repeat the zero-swap comparison on that configuration with identical inputs and requests. Preserve both results.
- **[Stage 1 offline P1](../docs/specs/02-reference-machine.md#p1--two-workloads-to-demonstrate).** Declare 0 to 32 MiB system-wide before starting. Keep it fixed across both clean guest rebuilds and boots. One extra page or a changed reservation fails even if unused. Attempt the full sequence without swap on the same installation with the same inputs and job requests. A documented shortage confined to that comparison is allowed. Both P1 workloads start with an empty RAM volume and deny optional allocations and increases.

On each boot start with zero usable swap. Charge the resident paging path first. Count exclusive backing only after the independent read and [verified paging probe](../docs/specs/01-jobs-and-memory.md#enabling-reserved-swap). For example, with 1,024 ordinary RAM pages left and no other claims, a request for 768 to 1,280 pages can get 1,279 with 255 swap slots or the full amount with 256. Pinning 1,025 pages still fails. Extra backing cannot fix a full tool buffer or a missing proof. Keep pressure tests, larger-machine experiments and host checks separate from qualification.

## Replay on the host

Use sibling checkouts of [Buildchain](https://github.com/Mega-DOS/Buildchain/tree/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601), its [Core-cc65 writer](https://github.com/Mega-DOS/Core/tree/ac82d547e7a8ab3bd1ab0c38ef29e6761cb0c3ab) and [Core](https://github.com/Mega-DOS/Core/tree/5eaca66f8b03668d0d77df5a02137a25a3795681). This run used Apple Clang 21.0.0 and Zig 0.14.1 with LLD 19.1.7 on arm64 macOS. From Design run

~~~sh
python3 -B scripts/model-workstation.py
make -C ../Buildchain compiler-source test-compiler MD_CORE=../Core-cc65
make -C ../Core build test-kernel-image kernel-fixture
make -C ../Core kernel-image
~~~

Expect the last command to fail for the specific missing proof. Compare the [control link](https://github.com/Mega-DOS/Core/blob/5eaca66f8b03668d0d77df5a02137a25a3795681/tools/build/kernel_evidence.py) and preserved files before and after. The 93,696-byte EFI had SHA-256 `2ded7705c27c0d1082a6e0045421849b91b6ec8df04b5e1feab93f6cb815e605`. The [earlier image](https://github.com/Mega-DOS/Core/blob/5eaca66f8b03668d0d77df5a02137a25a3795681/docs/tools/build.md#why-the-critical-build-refuses-output) has the same length and a different digest. Substituting its identity fails.

To repeat the stream limits, follow the [host tests](https://github.com/Mega-DOS/Buildchain/blob/ba4a1fb855bc86d9c6dcc5e07aa305c171c65601/compiler/filter_host.py). Link `.build/compiler/cc.c` with `experiments/ld/bootstrap_host.c` using Clang C23 in Buildchain. Feed `compiler/filter.c` on standard input with arguments `1487 4096` and `1486 4096` for output and log room. Keep stdout and stderr separate. Read `peak_nodes` on success. Use the IR pair from `limits()` and the independent FILTER harness for the other two rows. These host results establish neither a larger compiler workspace nor a live workstation run.
