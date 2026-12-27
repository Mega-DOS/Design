# How much RAM can Stage 0 recover from UEFI?

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**About 42 MiB on the reference PC.** The [MD-Core allocator](#putting-the-frames-to-work) now releases 10,689–10,713 former boot services frames on the two reference Q35 cold boots. After accounting for low memory and the larger image, both have **118.61 MiB free** at the prompt. The [workstation budget](workstation-memory.md#what-the-guest-measured) uses the measured remaining reservations to model Stage 1.

The original experiment below used a temporary build of [MD-Core at `d3f615d`](https://github.com/Mega-DOS/MD-Core/tree/d3f615db45204d9ce532de24ea6b294a55e331d7) to overwrite former boot services memory after takeover. All four Q35 guests reached the prompt. All 16 native sector reads matched the disk. Independent inspection after the reads found every test word intact. The probe's conventional totals include low memory that the allocator withholds.

## Give the loader a short lifetime

For [Stage 0](../docs/specs/02-reference-machine.md#stage-0--self-hosting-tools), let firmware load the temporary EFI image. Finish boot I/O, copy the boot identity, map and required platform facts into memory owned by the incoming system, then [exit boot services](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/include/private/uefi/exit.h) with the final map key. Refresh the map and key on a stale-key rejection. Transfer once onto the native stack. Leave installation selection, trial policy and the full Recovery environment to the installed boot path.

[UEFI 2.11, Table 7.6](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html#memory-allocation-services) makes unused boot services code and data available after successful exit. Firmware exit alone cannot retire an inherited page table or a pending device transfer. The [Q35 startup order](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/microkernel/start.c) supplies a later point to try reuse.

1. Validate the saved handoff and account for every installed frame. Finish platform discovery while the required firmware mappings still exist.
2. [Contain inherited device activity](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/docs/dma.md), stop the old NVMe queues and establish VT-d confinement. Check an allowed transfer, a denied one and denial following revocation. Leave the controller stopped. On uncertain containment follow [K7](../docs/specs/07-microkernel-and-hal.md#k7--recovery-or-system-stop).
3. Switch to the kernel's own [stack, descriptors and translations](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/cpu/x86_64/protection.c). Retire inherited translations. On this fixture only one processor can retain them.
4. Before the first process, let the HAL identify eligible extents and the microkernel release only frames with no outstanding owner or reference. Clear them before exposing them to a new owner. Keep the original descriptor map for inspection and record actual releases separately.

**Two lifetimes.** The test concerns UEFI types 3 and 4. All 643 loader frames in these maps belong to the single live image, including the monitor, native code, stacks, tables and saved handoff. The test keeps that whole image. [02-Y](../docs/specs/02-reference-machine.md#acceptance-cases) still needs separately identifiable loader-only pages. Put temporary loader code and scratch in their own page-aligned ranges when separating the images. Keep everything needed after the jump outside those ranges. Repeat the overwrite, inspection and read test on the released loader pages.

## What the guest overwrote

The [guest probe](../scripts/probe-uefi/reclaim.inc) runs just after the kernel checks its new CPU root. It selects only whole 4 KiB boot services pages with the observed attributes `0xF`, entirely in installed RAM and above or at 1 MiB. It refuses overlap with the image. The low-memory exclusion is conservative. Runtime, ACPI, reserved pages, holes and all other types remain untouched. An Arm port must separately account for live platform data such as the [device tree](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/docs/uefi.md).

The probe borrows the virtual address of the unused first user code page. Each temporary mapping is supervisor-only, writable and non-executable. Invalidate that address on every change. Write an address-specific pattern to every 64-bit word of every candidate before checking any of them. Remap each page for verification, restore the original mapping and invalidate again. The monitor continues to report its original ledger.

| Firmware and console | Conventional | Boot code tested | Boot data tested | Low pages skipped | Verified MiB | Other retained frames | Conventional + verified MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference serial | 19,846 | 1,286 | 9,403 | 1 | 41.75 | 1,590 | 119.28 |
| Reference VGA | 19,822 | 1,286 | 9,427 | 1 | 41.85 | 1,590 | 119.28 |
| UTM serial | 22,913 | 495 | 7,321 | 0 | 30.53 | 1,396 | 120.04 |
| UTM VGA | 22,849 | 495 | 7,384 | 1 | 30.78 | 1,397 | 120.03 |

The count columns use frames. In each row, conventional + tested code + tested data + other retained + 643 image frames = 32,768. Other retained includes the skipped low pages. The 119–120 MiB figure precedes the rest of the operating system's allocations. UTM starts with more conventional memory, so the two firmware pairs converge after takeover.

The [host runner](../scripts/probe-uefi/reclaim.py) walks the active CPU tables, checks the saved ledger and reads sectors 0, 1, 2,048 and 135,167 through the isolated driver. It checks live and retired DMA mappings, compares the map before and after the reads, then asks QEMU for the physical bytes of each candidate extent and verifies the pattern independently. The run exercised a disposable boot disk and the early driver. It cannot establish safety for other devices, firmware callbacks, sleep states or multiple CPUs.

## Repeat the experiment

From MD-Design, use the [MD-Core build and QEMU prerequisites](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/docs/tools/qemu.md). Supply a sibling checkout containing the pinned commit and the reference OVMF pair in its `.build/firmware/`. The alternate pair defaults to UTM's QEMU resource directory. Pass `--core` or `--alternate` to change the paths. Both pairs are checked against the pinned manifest.

```sh
python3 -Bu scripts/probe-uefi/reclaim.py
```

The runner builds from an archive in a temporary directory and uses headless QEMU with private disk and variable copies. Keep this destructive memory test confined to those guests. The run used QEMU 10.0.12, UTM 5.0.9, TCG, one Nehalem CPU, `pc-q35-10.0`, 128 MiB and Apple Clang 21.0.0. Instrumented EFI SHA-256 was `88ecb385ea7123d0821f73df89b97312b4f1bccce49cc063bf62481f80e94cb7`.

## Putting the frames to work

[MD-Core #60](https://github.com/Mega-DOS/MD-Core/issues/60#issuecomment-8130384616) completed the single-image cold boot work at `1bdb9b2`.

1. [Eligibility in #61](https://github.com/Mega-DOS/MD-Core/issues/61) excludes low RAM and outstanding claims. The original firmware ledger survives takeover.
2. [Allocation in #62](https://github.com/Mega-DOS/MD-Core/issues/62) brings eligible frames into the physical pool once. The pressure test exhausted both sources, refused an extra allocation, checked native reads and restored the starting balance.
3. [Process use in #63](https://github.com/Mega-DOS/MD-Core/issues/63) puts a user stack on a reclaimed page. The host verified the physical backing, preservation through suspension and clearing before another process used the page.

Compared with the original serial boot's 19,846 conventional frames, the reference system gained **10,518 frames (41.09 MiB)**. Subtract 159 low conventional frames and 12 more image frames from the 10,689 released. VGA gained 10,542 frames (41.18 MiB). See the [four boot ledgers](workstation-memory.md#what-the-guest-measured) and [pressure tests](https://github.com/Mega-DOS/MD-Core/blob/1bdb9b295da1f723f4d9d3c737582304a9e7a7de/docs/test/regression.md#check-reclaimed-ram).

Independent kernel replacement still needs [MD-Core #59](https://github.com/Mega-DOS/MD-Core/issues/59). The cold boots give no credit for retiring a separate loader, a warm handoff or reclaiming memory on physical hardware or ArmVirt.
