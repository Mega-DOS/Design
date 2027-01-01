# 05 · Boot policy

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Draft for review** · Requires [02 Reference machine](02-reference-machine.md) and [03 Installation trust](03-installation-trust.md) · Informs 07 and 08

An update has staged system B with private configuration branch 8. If B starts but migration of 8 fails, A/7 remains the accepted pair. Return to A/7 even if the publisher has withdrawn A. Preserve the latest user data. If no accepted pair works, use verified recovery. See [ADR 0005 · The owner controls installed software](../adr/0005-owner-control-of-installed-software.md).

**Must** identifies an invariant. The state names, attempt numbers and recording procedure below are proposed for the first implementation. [04 Execution ABI](04-execution-abi.md) describes the resulting handoff. See the [glossary](../../GLOSSARY.md) for the distinction between a boot record and a release manifest.

## B1 · Trusted inputs at loader entry

Begin with the running disk loader. Trust firmware-controlled boot under [02 M4](02-reference-machine.md#m4--from-disk-loader-to-independent-operation). State independently whether the platform verified the loader. On the reference PC the named firmware option selects the loader. The loader selects the system and state pair from the disk. The native disk records acceptance. A separate single-use firmware variable permits one installed trial. Loss of firmware state grants no new attempt. Platform key enrollment and exceptional replacement of an installed release loader are separate work. The stable loader must reach retained boot pairs and both recovery images across configuration migrations. Its long-lived distribution root must allow independent verification of recovery even after loss of the installation records.

| Input | What it may decide | What it cannot authorize |
| --- | --- | --- |
| Primary boot configuration on the ESP (UEFI) | Installation and partition locators, menu, `CURRENT`, explicit accepted or developer choices and recovery routes | Admission, mode, success or permission to start a staged pair |
| Protected installation records on `SYSTEM:` | Identity, mode, publisher, installed image evidence and authority for new software | Reversing a developer designation or treating a restored system checkpoint as current policy |
| Protected boot record on `CONFIG:` | Accepted pairs, prepared candidate, attempt allocation and health results | Mixing unrelated images and branches or authorizing an attempt by itself |
| Single-use trial variable | One invocation may try the exact prepared candidate after durable consumption | Admission of software, developer authority or acceptance |
| Release manifest on `SYSTEM:` | Authenticated component identities, allowed combinations, hardware matches, dependencies and state compatibility | Trust in a different installation or a grant inferred from device discovery |
| Recovery manifest and independent loader trust | Which exact recovery environment can run | Authority to install a system from those files without its separate system manifest |
| Recovery preference and attempt records | Which local copy to try first | Permission to execute a copy or exclude the other one |

**Before loader entry.** On a dedicated Mega-DOS disk also install the x64 [default boot file](https://uefi.org/specs/UEFI/2.11/13_Protocols_Media_Access.html#directory-structure) at `\EFI\BOOT\BOOTX64.EFI`. Keep it usable independently of the named firmware entry. Apply the same installation, trust and recovery rules on both routes. Respect the [shared ESP rule](03-installation-trust.md#installing-alongside-other-systems). Firmware may start another working option first. External recovery media must offer to restore the named entry for an identified installation without reinstalling the OS or resetting its trial state.

The boot record must remain readable without opening the configuration database. Locate recovery independently of both that record and the active system. For normal boot and repair, bind all selections to the same installation. Treat malformed configuration and unknown mandatory versions as unusable. Keep parsing and I/O bounded.

**Selection (Q241, Q243).** The UEFI loader reads the ESP through firmware and **never writes native filesystems**. For `CURRENT` follow the installation's durable accepted pair subject to B2. Keep explicit earlier accepted choices and developer experiments separate. The ESP names the intended disk, installation and GPT partitions. Verify their identities, roles and extents against live discovery and the protected records before use. A different installation with a valid manifest cannot substitute. Use [08 D16](08-disk-and-recovery.md#d16--native-developer-disk) for exact reads. Stop at the required startup set. Leave pathname search, ordinary commands and the configuration database to the Executive.

If the menu is lost while the loader survives, enumerate bounded GPT entries on its actual source disk. Require a unique verified installation and matching native bindings. Boot its accepted pair if established, without initiating a trial or inferring developer privileges. Rebuild the menu only from a running, authorized system. Ambiguous, contradictory or unsupported choices never select an arbitrary installation. Apply B1 or stop. Both recovery instances remain discoverable by their partition identities and independent trust even without the menu or either installed volume.

**After interruption.** Distinguish a lost boot choice from a lost installation. Never reconstruct missing trust from a candidate's own claims, a support notice or an older checkpoint. Apply the disk-only limits in [03 T1](03-installation-trust.md#t1--what-belongs-to-an-installation).

| Evidence the loader can establish | Action |
| --- | --- |
| Current installation trust, unreadable or ambiguous boot record | Enter verified recovery. Preserve the installation and trial history. |
| Known identity, publisher and mode, but a policy write left two or more credible outcomes | Enter restricted recovery only with an image verified under **every** credible outcome. If none qualifies, report the conflict and stop. |
| Installation continuity lost, independent loader trust survives | Offer independently authenticated recovery for rescue or an explicit fresh installation. Honor surviving evidence about signing authority for new content. Never silently change mode or claim continuity. |
| No independently verifiable recovery path when needed | Stop with a diagnostic. Require independently trusted installation media. |

In restricted recovery, allow diagnostics, owner-authorized data rescue and reconciliation from authoritative records. Until the committed policy is established, withhold ordinary boot, trials and changes that depend on the disputed authority. Never pick a policy by preference, copy count or convenience. A missing record cannot authorize a new key. If all newer evidence is lost, the loader cannot detect an unseen key change.

## B2 · Stage and arm one trial

**One example (Q215, Q239–245, Q251).** The installation service can stage the immutable candidate B during operation. Verify authorization, exact contents, space, compatibility with the installed loader and a viable recovery path. A/7 names system snapshot A and configuration branch 7. If a printer is added after staging, branch 7 may advance from revision 100 to 101 without any boot record edit. At coordinated restart quiesce state writers and fork private writable branch 8 from the final durable revision 101, even for compatible schemas. Reprepare on a stale base. Keep 7 intact and `USER:` independent. Guard migration so only 8 changes. A one-shot developer boot likewise gets its own branch.

**Prepare, then arm.** Once both members are durable, publish the protected boot record outside those branches as the final `CONFIG:` change before restart. Serialize against further state writes. It binds the installation, record generation, accepted pair if any, prepared pair, phase, exact attempt and its nondecreasing allocation bound. Use fresh unsigned 64-bit attempt numbers, never wrap, reuse or rewind through repair. If freshness is uncertain, refuse. Only the running authorized service can arm the exact durable preparation once. Invalidate any outstanding authorization before replacing a preparation. Never issue a second variable for the same attempt, even after a lost reply. Its last operation writes a single nonvolatile, runtime-accessible Mega-DOS trial variable for that installation. No ESP change, `BootNext`, loader replacement or native write by the loader is required.

| Durable record | Variable | Loader decision after reset |
| --- | --- | --- |
| 39 accepted A/7 | None | Verify A/7 |
| 40 prepared B/8, accepted A/7 | Absent, mismatched or unusable | Keep A/7. Never reconstruct authorization from 40. |
| 40, same preparation | Matching 41 | Check prerequisites and consume 41 before handing B/8 control. |
| 40, consumption succeeded | Absent | Use A/7 even if the preceding invocation failed before B's first instruction. |
| 42 system confirmed | Any | Keep A/7. Preserve B's result. |
| 43 accepted B/8 | Any | `CURRENT` now selects B/8. Ignore stale authorization. |

**Single use.** Bind the versioned, length-checked variable to the installation, policy generation, prepared record identity and generation, exact candidate pair, attempt and the final `SYSTEM:` and `CONFIG:` partition checkpoints including checksums. Check the active record, versions, identity, current trust, actual loader choice and full required redundancy before attempting a trial. Check every required metadata replica on the selection paths, including the prepared record, before relying on it. A damaged copy with an unambiguous verified survivor permits read-only accepted boot, never a trial. An unresolved successor or conflicting history follows B1, even with clean VPBs. No lookup of an older preparation can refill a gap.

Require serialized durable removal of the exact matching variable through firmware before trial transfer and before freezing the firmware map. Only the invocation that completes this operation may start B. Confirm absence after success. A readback alone cannot establish platform durability. On error, uncertainty or a rejected candidate with a live authorization, do not enter B. Invalidate and reconcile a possibly live authorization before ordinary writable operation or another activation. Withhold automatic trial dispatch on unresolved evidence. A reset before durable consumption can still find the original unspent authorization. After consumption, only a fresh explicit activation with a new number permits another attempt. No path may infer success from consumption. The guarantee assumes conforming variable storage and no external replay of consumed firmware state. Firmware authorization can only narrow the durable native selection. It cannot override mode or image checks. Disclose that a complete coherent rollback of all governing evidence cannot be detected locally.

**First installation.** A builder can deliver an unaccepted installation. On a dedicated disk the default EFI route reaches the installation environment. The authorized installer on the target verifies the preparation, registers the named option under [03 T1](03-installation-trust.md#t1--what-belongs-to-an-installation) and arms a fresh trial as above. No accepted pair exists until B4 succeeds. Failure goes to independent recovery. Never rearm automatically from an unaccepted disk.

**History.** The earlier [disk-only experiment](../../research/checkpoint-freshness.md#replaying-the-boot-decision) modeled a loader-written transition from Ready 40 to Attempted 41. Q241–244 supersede that switch. Here 41 identifies consumption in firmware. It is never a loader-written file revision. The experiment's disk freshness limits still apply to native records.

## B3 · Decide which bytes may execute

Verify that the selected pair matches its protected installation evidence under [03 T3](03-installation-trust.md#t3--publisher-authority-and-verified-rotation). Check recovery under its own authorization. A previous boot, a reference or a hash in ordinary writable state cannot establish the identity of the bytes. A publisher warning, withdrawal or change of signing authority cannot veto an installed copy. Never require a network lookup or renewed publisher approval.

The release manifest selects the permitted startup units. Each unit’s image description tells the loader how to map it. For the [minimal system](04-execution-abi.md), read the selected PE32+ streams directly with the loader’s built-in reader. Boot and recovery must work with no type registry, application unpacker or general serialization service. Optional file properties cannot confer execution rights.

For a distribution release, apply the following checks before transferring control.

1. Verify installation and distribution binding, release authorization, architecture, supported loader and handoff versions, exact snapshot identity and checkpoint compatibility. Validate the manifest before using its selection rules. Bound reads and counts before allocating memory.
2. Match actual devices against the permitted combinations. Select one kernel, one initial process and the drivers, libraries and services needed through the first independent disk read. Include every dependency once. Require an explicit priority for conflicting matches. Reject unresolved ties, missing components, dependency cycles and incompatible versions. Use a bounded work list.
3. Check each required device, driver and available DMA route against 02 M5 and 03 T4. Reject known incompatibilities before handoff. Where permitted, verify any reduced-protection exception against the exact installed pairing and disclose it. The HAL must enforce the chosen policy on the actual hardware under [07 K2](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read). A failed isolation check never silently selects an exception. A failed trial must leave no driver approval behind in writable state.
4. Check the bytes and lengths actually loaded against the authenticated selection. Use those same verified bytes through handoff. Protect the assembled image against later writes, including boot DMA. Require verified access to remaining immutable system content after startup. Reject a module from another snapshot even if it has an independently valid signature, unless this manifest explicitly authorizes those exact bytes.
5. Check aligned placement, entry points, permissions and the complete RAM budget, including enough room to start the first isolated processes. Prepare the handoff directory. Finish loader requests, retire boot I/O and transfer control once. Keep exposed memory reserved across handoff until inherited transfers can no longer reach it. No mixed or incomplete image may run.

[Signed boot configurations in U-Boot](https://docs.u-boot.org/en/latest/usage/fit/signature.html#signed-configurations) illustrate why authorizing a combination matters. If selection fails before handoff, discard all tentative bindings and reservations once safe. Rebuild the fallback from its own manifest. After platform services have been retired, reset into the durable selection state if further I/O is needed.

**Developer path.** A positively established developer installation can explicitly select a local build. Report that path and retain hardware isolation and structural checks. A failed release verification must never select it implicitly. An ordinary release on the same installation retains the developer designation. Recovery and distribution updates still require the selected publisher. Consumer builds, including reduced-protection builds, contain no monitor entry points.

## B4 · Confirm only the running attempt

At trial handoff identify the installation, current policy generation, image, configuration branch, exact partition selections and consumed attempt. Recheck them on native takeover before the first mutation. Give only the trusted health service the right to request confirmation for that running attempt. Knowing the number or launching a replacement shell confers no such right. Use the independent watchdog wherever available and arrange a handoff of responsibility through startup. The [UEFI watchdog](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html#efi-boot-services-exitbootservices) ends when boot services exit.

**Confirm B.** Start from the immutable system baseline, before applying machine overrides or opening a user session. Check that the running release and mounted read-only snapshot agree with the attempted image. Read the system through its own storage driver with loader I/O retired. The Executive must reach the protected DOS interpreter and launch a minimal test program in a fresh process with only a completion channel. Verify its identity and exit. Durably record system confirmation while keeping A/7 selected for fallback.

**Accept B/8.** In that same startup, open the candidate machine state, finish required migrations and verify all mandatory machine services and software. The distribution decides whether to require a login provider. If required, verify a functioning machine login. A failed or missing required provider blocks acceptance. On an installation configured [without login](10-executive-and-dos.md#the-protected-prompt-without-login), use the verified launch through the protected interpreter from this attempt together with the mandatory machine checks. A visible prompt alone is insufficient.

Before loading personal state, publish B/8 as the accepted pair and clear the pending attempt in one durable file update. Only now does B/8 become the default. No one has to sign in or type a command. An absent `USER:`, broken preference, optional shell or desktop cannot invalidate either check.

Serialize each transition with a fresh check of policy, installation, expected record generation, attempted pair and attempt number. Reject stale, duplicate or unauthorized requests. If a required check fails, report which stage failed and restart. A stall needs a watchdog reset or, where unavailable, a manual reset. Once the variable has been consumed, a reset before acceptance leaves the attempt spent, including after successful system confirmation. If publication is uncertain, resolve the current record under B1–B2 before choosing any pair.

## B5 · Fallback

Start automatic fallback with the latest accepted pair the boot record can establish. Check it under B3. Evaluate retained fallbacks in descending acceptance order. Try each eligible pair at most once per selection. Never search snapshots for an arbitrary image that happens to start. Preserve identity, current signing policy, developer designation and all user files and preferences.

The owner may also select a retained, previously accepted pair with its compatible state. Keep its evidence while retained. Explain known risks without blocking selection. After a failed update report which pair started. Advisories never select, retire or suppress a fallback.

The ordinary accepted path writes no attempt marker. A reset alone cannot distinguish a hang from an intentional reboot. Provide a way to request verified recovery before starting an accepted system that repeatedly stalls.

**Startup epochs.** After every successful machine startup, record an epoch in a protected file on `CONFIG:`, then capture a matching snapshot set. Bind the exact system, compatible machine state and required software to the installation and epoch. Keep personal data on its own history. Count the epoch toward retention only once all members and the record identifying the set are durable. After interruption ignore partial sets. A missed epoch delays retirement and cannot reopen a trial.

Retain a bounded history. Only after enough complete successful epochs of B/8 may the installation retire the previous A/7 fallback, subject to existing references and a verified independent recovery path. The history depth and retirement threshold remain open. A local set cannot establish current trust, supersede the boot record or replace either recovery image.

## B6 · Independent recovery

When no accepted pair works, try the preferred local recovery image and then the other copy. Apply B1 and B3's architecture, dependency, isolation, memory and handoff checks independently to each image. A failed preference or invalid copy must never hide the other. Always offer manual selection of either verified copy, including with no writable media. A recovery boot cannot confirm a pending OS trial.

**Recovery progress (Q236 revised by Q241).** The ESP can direct a preferred or manual recovery choice. Keep protected preference and progress in the installation dataset on `SYSTEM:` outside the images and OS boot record. Only an authorized running environment updates those files. For automatic failover use bounded firmware progress tied to the installation, recovery generation and selected partition before entry. On a hang try the other verified instance once. Reconcile and record readiness in the running environment before repair. Never consume or issue an OS trial on that path. If reliable progress is unavailable, offer explicit selection after reset. Exhaustion stops automatic attempts. Neither copy can hide its peer.

**Repair or reinstall.** Follow [03 T6](03-installation-trust.md#t6--independent-recovery). Repair offline where possible, requesting removable media when needed. Apply 03 T3 to new content from every source. A repaired release must pass the ordinary trial. Without an accepted pair a failed trial returns to recovery. A fresh install requires the owner's explicit choice and establishes a new identity.

**Power cuts during planned rotation.** For each step in 1 → 2 → 3, record the last durable policy, both image identities and the verified path after every interrupted write. The example below starts under 1. Use the same ordering from 2 to 3.

| Last operation attempted | What the next loader may do |
| --- | --- |
| Write or verify the inactive recovery image | Keep 1. The untouched copy works. Never rely on a partial replacement. |
| Publish replacement evidence or switch preference | Keep 1. Validate copies independently. Either preference, or no preference, must leave a verified choice. |
| Replace the other copy | Keep 1. Use the already verified replacement. |
| Commit 2 after both complete copies verify under 1 and 2 | Use the established policy if certain. If both remain credible, follow B1 in restricted recovery. Never undo a completed transition. |
| Verify a corrupt successor 3 after durable 2 | Keep 2 and its working system and recovery paths. Report the failed step. |

## Acceptance cases

Keep the trusted loader identity, selected manifest and module identities, policy generation, recorded phase, attempt, boot path, reason and peak RAM for each run. Record the actual durable outcome after reset. Exclude secrets, private files and usable handles. The release engineering demonstration follows the two offline builds. The rules below apply to its design now.

| Case | Exercise | Required observation |
| --- | --- | --- |
| 05-A · B1–B2 | Redirect the ESP locator to another installation. Repeat with a damaged boot record, then remove both installation evidence and independent loader trust. | No publisher substitution. With intact trust use independent recovery. With no trust anchor stop. |
| 05-B · B2–B3 | Interrupt preparation and firmware arming separately. Fail variable consumption. | Preparation alone cannot launch B. Uncertain consumption withholds B. No loader write to native volumes. |
| 05-C · B3 | Boot the same release with two supported controllers. Try a tied match, missing dependency, substituted driver, unapproved DMA pairing and an oversized image. | Select only the permitted set. Every invalid required combination fails before handoff. Rebuild a fallback independently. |
| 05-D · B2–B5 | Cut power after variable consumption, before kernel entry, during storage startup and after system confirmation but before acceptance. Stall with and without a watchdog. | Every next boot skips B and starts verified A/7 or recovery. No second automatic attempt. |
| 05-E · B4 | Break the optional shell, then the built-in launcher. Interrupt the final write. On a later trial send a stale confirmation for attempt 41. | A broken launcher or stale request cannot confirm B. An optional shell failure cannot block acceptance. Only a complete acceptance selects B/8. |
| 05-F · B3–B6 | Rotate 1 → 2 → 3. Retire A's signer, withdraw A and fail B. Restore an old checkpoint and offer a new package signed only by the former signer. | A/7 starts offline with a warning. Keep 3. Decline the new package. Preserve user data and developer status. |
| 05-G · B1, B5–B6 | Damage the preferred recovery copy, then simulate a hang and interrupt an offline repair. Cut power during replacement of the inactive copy. | A complete, verified copy remains reachable. A successful repair starts a fresh trial. No on-device qualification boot is required. |
| 05-H · B1, B3 | Offer a local build to a reduced-protection release and then to a deliberately converted developer installation. | Only the explicit developer selection may run the local build. Neither path silently changes installation mode. |
| 05-I · B2–B5 | Confirm B, then fail migration, fail a required machine service or reset before acceptance. Repeat with only a damaged user preference. | The first three preserve B’s system result and use verified A/7 or verified recovery. No retry. The last permits B/8 acceptance. |
| 05-J · B5 | Interrupt each step from the epoch write to publication of the complete snapshot set. Repeat after retirement. | No partial set counts toward retirement. No discarded pair becomes selectable. Both independent recovery images remain available. |
| 05-K · B1–B2 | Replay prepared 40 after consuming 41. Lose the variable, leave one damaged replica, tear a possible successor or restore an older tree. | No new trial. Distinguish read-only accepted fallback from uncertain history requiring B1. Preserve evidence and never recreate a ticket. |
| 05-L · B1, B6 | Interrupt every operation in the rotation table. Leave 1 and 2 both credible, first with a common recovery image and then with only images valid under one policy each. | Only an image verified under both policies can enter restricted recovery. No ordinary handoff, guessed policy or downgrade. Without a common image, stop and explain. |
| 05-M · B1, B6 | Lose `SYSTEM:` and `CONFIG:`. Select each recovery copy with writes disabled. Supply a blank target and disconnect the network. | Verify each from loader trust. On owner request install a minimal system under its separate manifest. Preserve `USER:` and grant no machine authority from it. |
| 05-N · B3–B5 | After B/8 succeeds, withdraw A and issue a warning naming its exact contents. Select retained A/7 offline. Repeat after altering an executable in A. | The intact pair boots without forced action. Detect the substitution independently of any advisory. |
| 05-O · B4 | Try separate installed trials without login or `USER:`. Break the fresh launch, fail a mandatory service, then restore both. Separately remove a required login provider. Compare a successful [developer boot](09-native-tools.md#n5--proving-independence). | Only the healthy installed trial accepts B/8. The other trials retain A/7 for fallback. The developer boot leaves the accepted pair unchanged. |
| 05-P · B1–B4 | Boot an unaccepted disk without target variables. Activate on target. Lose the ESP menu separately after acceptance. | Only the installer arms the first trial. With a working loader find the unique verified accepted pair without replaying the trial. |

07 owns the enforcement of startup grants and watchdog handoff. 08 must demonstrate durable file updates, compatibility with the oldest supported loader and reclamation of unused snapshots. The installation must keep recovery discoverable independently of `CONFIG:` damage. 10 defines the trusted service checks, fallback to the built-in shell and user-facing diagnostics.
