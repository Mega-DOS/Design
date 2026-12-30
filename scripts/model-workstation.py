#!/usr/bin/env python3
"""Check the provisional 128 MiB budget for Design #21 in 4 KiB frames.

Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
This is a host calculation. See research/workstation-memory.md for assumptions.
"""
import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path
import re


MIB = 256  # Frames per MiB.
INSTALLED = 128 * MIB
FIRMWARE = 49 * MIB  # Before takeover or without verified frame release.
AFTER_RELEASE = 7 * MIB  # Round the 1,749 non-image frames up. Includes low RAM.
VOLUME_LIMIT = 32 * MIB
OFFLINE_SWAP_LIMIT = 32 * MIB  # P1, usable backing across all jobs.
KERNEL = (4 + 2 + 1 + 1) * MIB  # Resident image, metadata, tables, emergency.
PAGER = 2 * MIB
DRIVER = MIB // 2
FILE_SERVICE = 2 * MIB
FIRST_READ = 3 * (MIB // 2) + DRIVER + FILE_SERVICE  # Supervisor, console pair, storage.
SERVICES = FIRST_READ + MIB + MIB  # Namespace and launch, then settings and health.
FILE_IO = MIB
CONTROL = RESTART_WORK = MIB // 4
OVERLAP = MIB // 2
EXECUTIVE = SERVICES + FILE_IO + CONTROL + RESTART_WORK + OVERLAP


@dataclass(frozen=True)
class Job:
    minimum: int
    approved: int
    pinned: int = 0  # Distinct ordinary frames already inside approved.

    @property
    def resident(self):
        return max(self.minimum, self.pinned)


@dataclass(frozen=True)
class Budget:
    jobs: tuple
    transient: int = 0
    volume: int = 0
    pager: int = 0
    swap: int = 0
    withheld: int = FIRMWARE  # Live image is inside KERNEL in both cases.

    @property
    def ram(self):
        return INSTALLED - self.withheld - KERNEL - self.transient - self.volume - self.pager

    @property
    def room(self):
        return self.ram - sum(j.resident for j in self.jobs)

    @property
    def backing(self):
        return self.ram + self.swap - sum(j.approved for j in self.jobs)

    def fits(self):
        return (min(self.withheld, self.transient, self.volume, self.pager, self.swap) >= 0
                and self.volume <= VOLUME_LIMIT
                and (not self.swap or self.pager == PAGER)
                and all(0 <= j.minimum <= j.approved and 0 <= j.pinned <= j.approved
                        for j in self.jobs)
                and self.room >= 0 and self.backing >= 0)

    def after_probe(self, capacity, *, read_ok, reserved, round_trip_ok):
        # No swap backing exists until K3 succeeds with its own resident path.
        if self.pager != PAGER or not (read_ok and reserved and round_trip_ok):
            return self
        return replace(self, swap=capacity)

    def admit(self, minimum, preferred):
        # J5 negotiates the maximum once. Optional growth is disabled.
        if not self.fits() or not 0 <= minimum <= min(preferred, self.room, self.backing):
            return None
        return Job(minimum, min(preferred, self.backing))


def show(name, budget):
    if not budget.fits():
        raise ValueError(f"{name} exceeds the budget")
    print(f"{name:26}", *(f"{n:6}" for n in (
        budget.ram, budget.swap, sum(j.minimum for j in budget.jobs),
        sum(j.pinned for j in budget.jobs), sum(j.resident for j in budget.jobs),
        sum(j.approved for j in budget.jobs), budget.backing)))


def executive_pressure():
    # No borrowing even if the other protected operations are idle.
    limits = (SERVICES, FILE_IO, CONTROL, RESTART_WORK, OVERLAP)
    assert FIRST_READ == 4 * MIB and sum(limits) == 8 * MIB

    def fits(ordinary, io=0, control=0, scratch=0, extra=0):
        used = (ordinary, io, control, scratch, extra)
        return all(0 <= n <= cap for n, cap in zip(used, limits))

    assert fits(SERVICES)
    assert not fits(SERVICES + 1)
    assert not fits(SERVICES, FILE_IO + 1)
    assert not fits(SERVICES, FILE_IO, CONTROL + 1)
    assert not fits(SERVICES, FILE_IO, CONTROL, RESTART_WORK + 1)
    # Transfer window and the original and changed metadata paths.
    assert FILE_IO - 64 // 4 - 2 * 32 == 704 // 4

    # One same-size replacement after containment. The old allocation is
    # still in SERVICES. Count only additional physical pages at peak.
    def restart_fits(size, reusable):
        return (0 <= reusable <= size and
                fits(SERVICES, FILE_IO, CONTROL, RESTART_WORK, size - reusable))

    assert restart_fits(DRIVER, 0)
    assert restart_fits(FILE_SERVICE, 384)
    assert not restart_fits(FILE_SERVICE, 383)
    assert not restart_fits(FILE_SERVICE, 0)
    assert SERVICES + FILE_IO + CONTROL + RESTART_WORK + FILE_SERVICE == 19 * MIB // 2


def cache_pressure(link):
    # J7, no swap. One MiB of optional clean data can all disappear
    # except for any page protected during a copy. Assume mapping costs
    # already fit the system table budget and fixed tags fit the service.
    headroom = link.backing
    assert link.swap == 0 and headroom > MIB
    for unavailable in (MIB, 1, 0):
        charged = replace(link, transient=link.transient + unavailable)
        offer = charged.admit(1, headroom)
        assert offer.approved == headroom - unavailable
        assert (charged.admit(headroom, headroom) is not None) == (unavailable == 0)
    # A job with a full claim leaves no backing to protect another cache page.
    full = replace(link, jobs=link.jobs + (link.admit(headroom, headroom),))
    assert full.fits() and not replace(full, transient=full.transient + 1).fits()


def workloads():
    executive_pressure()
    services = Job(EXECUTIVE, EXECUTIVE, 128)
    early = Budget((services,))
    print("Frames of 4 KiB                 R      S      m   pins  floor      g   left")
    show("Handoff + kernel copy", replace(early, transient=8 * MIB))
    for withheld, label in ((FIRMWARE, "No release"), (AFTER_RELEASE, "Verified release")):
        print(f"{label}, {withheld // MIB} MiB withheld outside the kernel")
        after_takeover(replace(early, withheld=withheld))


def after_takeover(early):
    command = Job(MIB, MIB, 16)  # Line editor in Stage 0, DOS shell in Stage 1.
    editor = Job(4 * MIB, 4 * MIB, 32)
    tools = Job(16 * MIB, 32 * MIB, 64)
    full = replace(tools, approved=48 * MIB)
    probe = replace(early, pager=PAGER)
    show("Independent read", replace(early, transient=4 * MIB))
    workspace = replace(early, volume=4 * MIB)
    show("Stage 0 self-build", replace(workspace, jobs=early.jobs + (tools,)))
    show("First workstation build", replace(workspace, jobs=early.jobs + (command, full)))
    show("Pager probe", probe)
    success = dict(read_ok=True, reserved=True, round_trip_ok=True)
    assert early.after_probe(OFFLINE_SWAP_LIMIT, **success).swap == 0
    for missing in success:
        assert probe.after_probe(OFFLINE_SWAP_LIMIT, **{**success, missing: False}).swap == 0
    for capacity in (0, 16 * MIB, OFFLINE_SWAP_LIMIT):
        ready = probe.after_probe(capacity, **success)
        assert ready.swap == capacity
        print(f"Stage 1 with {ready.swap // MIB} MiB of usable swap")
        prompt = replace(ready, jobs=early.jobs + (command,))
        editing = replace(prompt, jobs=prompt.jobs + (editor,))
        show("Protected prompt", prompt)
        if not ready.swap:
            interactive = replace(editing, jobs=editing.jobs + (tools,))
            show("Interactive build", interactive)
            assert interactive.backing == (66 if ready.withheld == AFTER_RELEASE else 24) * MIB
        offline = replace(prompt, jobs=prompt.jobs + (full,))
        show("Offline compile or link", offline)
        assert offline.backing == (54 if ready.withheld == AFTER_RELEASE else 12) * MIB + capacity
        link = replace(editing, jobs=editing.jobs + (full,))
        show("Link with editor open", link)
        assert link.backing == (50 if ready.withheld == AFTER_RELEASE else 8) * MIB + ready.swap
        if not ready.swap:
            cache_pressure(link)
        # Exhaust either the RAM volume's own cap or the available backing.
        growth = min(VOLUME_LIMIT, link.backing)
        assert replace(link, volume=growth).fits()
        assert not replace(link, volume=growth + 1).fits()
        filled = replace(link, volume=VOLUME_LIMIT)
        expected = (18 if ready.withheld == AFTER_RELEASE else -24) * MIB + capacity
        assert filled.backing == expected
        assert filled.fits() == (expected >= 0)
        if filled.fits():
            show("Link + editor + full RAM:", filled)
        else:
            print("Link + editor + full RAM: short by", -filled.backing, "frames")
        if not capacity:
            # How much could still be withheld with both commitments?
            edge = replace(filled, withheld=25 * MIB)
            assert edge.fits() and edge.backing == 0
            assert not replace(edge, withheld=edge.withheld + 1).fits()
        pressure(editing)


def pressure(session):
    # Retain the old 80 MiB request as a comparison. It no longer
    # exhausts backing after release, so use a larger preference too.
    preferred = session.admit(16 * MIB, 80 * MIB)
    assert preferred.approved == min(80 * MIB, session.backing)
    show("80 MiB preference", replace(session, jobs=session.jobs + (replace(preferred, pinned=64),)))
    # At the offline ceiling, backing can exceed installed RAM.
    preference = INSTALLED + OFFLINE_SWAP_LIMIT
    build = session.admit(16 * MIB, preference)
    assert build.approved == (98 if session.withheld == AFTER_RELEASE else 56) * MIB + session.swap
    busy = replace(session, jobs=session.jobs + (replace(build, pinned=64),))
    show("Largest build", busy)
    assert busy.backing == 0 and busy.admit(1, 1) is None
    assert session.admit(build.approved + 1, build.approved + 1) is None
    if session.swap:
        # Backing still fits when one pin too many exhausts physical capacity.
        last = replace(build, pinned=session.room)
        assert replace(session, jobs=session.jobs + (last,)).fits()
        excess = replace(last, pinned=last.pinned + 1)
        assert excess.pinned <= build.approved
        assert not replace(session, jobs=session.jobs + (excess,)).fits()

    # On cancellation, transfer the outstanding charge before dropping the job.
    draining = replace(session, transient=session.transient + 64)
    show("Awaiting device retirement", draining)
    assert draining.backing + 64 == session.backing
    assert draining.admit(16 * MIB, preference).approved == build.approved - 64
    show("After retirement", session)
    assert session.admit(16 * MIB, preference) == build
    filled = replace(session, volume=VOLUME_LIMIT)
    limit = filled.admit(16 * MIB, preference)
    assert limit.approved == build.approved - VOLUME_LIMIT
    assert filled.admit(16 * MIB, 48 * MIB).approved == min(48 * MIB, limit.approved)
    print("Build limit with full RAM:", limit.approved, "frames")


def inspect_map(boot):
    """Recount a saved Q35 map and model the two pools on these idle boots."""
    frames = [None] * INSTALLED
    before = released = 0
    for line in boot["map"].splitlines():
        if not re.fullmatch(r"[0-9A-F]+(?:\s+[0-9A-F]+){3}", line):
            continue
        kind, base, count, attrs = (int(word, 16) for word in line.split())
        first, offset = divmod(base, 4096)
        if first >= INSTALLED:  # External apertures in these captures.
            continue
        end = first + count
        if offset or not count or end > INSTALLED or any(f is not None for f in frames[first:end]):
            raise ValueError(f"Invalid RAM descriptor {line}")
        frames[first:end] = [kind if not attrs >> 63 else -1] * count
        # These cold boots have no outstanding holds above the low MiB.
        high = max(0, end - max(first, MIB))
        if attrs == 0xF:
            if kind == 7:
                before += high
            elif kind in (3, 4):
                released += high
    if [i for i, f in enumerate(frames) if f is None] != list(range(160, 256)):
        raise ValueError("Expected only the Q35 hole at A0000–100000")
    conventional = frames.count(7)
    image = frames.count(1)  # In these fixtures the single loader range is the image.
    retained = INSTALLED - conventional - image
    if boot["pages"] != dict(conventional=conventional, image=image, retained=retained):
        raise ValueError("Map and guest ledger disagree")
    longest = run = 0
    for kind in frames:
        run = run + 1 if kind == 7 else 0
        longest = max(longest, run)
    layout = conventional, image, retained, frames.count(3) + frames.count(4), longest
    return layout, before, released


def recount(boot):
    """Keep the original map-only interface for the disposable UEFI probe."""
    return inspect_map(boot)[0]


def check_reports(directory):
    original = "d3f615db45204d9ce532de24ea6b294a55e331d7"
    allocator = "1bdb9b295da1f723f4d9d3c737582304a9e7a7de"
    # Original layout, then measured conventional and released pools at takeover.
    expected = {
        ("q35", "serial"): ((19846, 643, 12279, 10690, 10157), 19675, 10689),
        ("q35", "vga"): ((19822, 643, 12303, 10714, 10157), 19651, 10713),
        ("q35-utm", "serial"): ((22913, 643, 9212, 7816, 10806), 22741, 7816),
        ("q35-utm", "vga"): ((22849, 643, 9276, 7880, 10806), 22678, 7879),
    }
    revision = None
    for target in ("q35", "q35-utm"):
        report = json.loads((directory / target / "report.json").read_text())
        if revision is None:
            revision = report["revision"]
        if (report["outcome"] != "passed" or report["ram_mib"] != 128
                or report["target"] != target or report["machine"] != "pc-q35-10.0"
                or revision not in (original, allocator) or report["revision"] != revision):
            raise ValueError(f"Expected a matching, passing reference capture for {target}")
        for console in ("serial", "vga"):
            boot = report["boots"][console]
            actual, before, released = inspect_map(boot)
            layout, initial, extra = expected[target, console]
            if revision == allocator:
                # The new EFI image consumes twelve more conventional frames.
                layout = (layout[0] - 12, layout[1] + 12, *layout[2:])
            withheld = INSTALLED - actual[1] - before
            if actual != layout or withheld > FIRMWARE:
                raise ValueError(f"Recheck {target} {console} frame counts: {actual}")
            print(revision[:7], target, console, *actual)
            if revision == allocator:
                free = before + released
                status = (f"Frames before {before}  released {released}  free {free}"
                          "  owned 0  peak 0  stack 0")
                if ((before, released) != (initial, extra) or withheld - released > AFTER_RELEASE
                        or status not in boot["status"].splitlines()
                        or f"frames-{console}" not in report["scenarios"]):
                    raise ValueError(f"Recheck {target} {console} allocator ledger")
                print(f"  {status}  withheld outside image {withheld - released}")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to keep the budget checks enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, action="append", default=[],
                        help="Core regression directory for d3f615d or 1bdb9b2 (repeatable)")
    args = parser.parse_args()
    for directory in args.reports:
        check_reports(directory)
    workloads()
