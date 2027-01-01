# Let the stable loader read the native developer disk

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #12](https://github.com/Mega-DOS/Design/issues/12).** A developer changes a printer setting after staging an upgrade, saves a source file, then loses power just as the candidate starts. The next ordinary boot must find the previously accepted system with the printer setting and the latest durable source. Firmware options, boot acceptance and file publication have different owners.

## The read boundary

* **Q211–212, Q216–223.** Use exact checkpoint references to protected ordinary files. A portable manifest and installation-specific table bind the chosen bytes. Share the bounded native reader. Keep directory lookup in the Executive. Use direct contiguous runs or a complete, incrementally traversable extent tree. Give directory, object, extent and checksum trees a common checked page format. Put replica locations in each metadata reference. Require full protection for trial activation. Keep compatible accepted reads available with a known damaged replica. Scope mandatory features to the affected structures.
* **Q224–228.** Each independent recovery partition carries an immutable native image readable under the original subset. Identical bytes still have distinct GPT and runtime instances. Carry exact selected checkpoints across [independent takeover](../specs/08-disk-and-recovery.md#reading-the-same-generation). Limit filesystem scratch to 64 KiB even on fragmented input.
* **Q229–230.** Retain matching source and instructions in each immutable developer snapshot. Allow independently selected complete SDK bindings through [`DEVELOPER:`](../specs/09-native-tools.md#building-the-first-workstation).

## Who writes

* **Q213–215, Q236, Q239–244.** Earlier proposals had the updater prepare a second boot file and the loader switch the active reference on `CONFIG:`. The owner subsequently moved primary boot configuration to the ESP and prohibited native loader writes. This supersedes the two-file switch and analogous recovery writes. Retain staging, coordination at restart and exact preparation. Ordinary saves can advance the selected configuration branch. Fork a private branch for every candidate or developer experiment. Keep protected recovery coordination on `SYSTEM:` with [the revised pre-entry rule](../specs/05-boot-policy.md#b6--independent-recovery).
* **Q241–245, Q251.** The standard ESP entry `CURRENT` follows native acceptance. The updater writes a one-use variable for the exact preparation. Only the loader invocation consuming it can start the installed trial. The running system records its own results. A disk builder cannot pre-accept a new installation. Activate on the target through [B2–B4](../specs/05-boot-policy.md#b2--stage-and-arm-one-trial). Keep `BootNext` for developer tests. Isolate authorized runtime variable operations in the firmware adapter under [ADR 0014](0014-native-abi.md). The cost includes qualification of post-exit calls and variable durability. Ordinary upgrades leave the ESP unchanged.
* **Q231–235, Q237–238.** Permanently reserve four banks for each allocator page. Track direct references with checked 32-bit counters and 64-bit addresses. Rebuild free-space hints. Protect external data by logical block with CRC-32C. No blanket startup image mirroring. Permit bounded group publication with independent receipts. With recovery permission rescue individually verified files.
* **Q246–248.** Use a limited native FAT32 service for ESP management. Expose [filesystem capabilities](../specs/08-disk-and-recovery.md#d12--atomic-saves-by-default). Native private edits and atomic saves remain the default there. FAT32 uses conventional writes without mandatory temporary files. Protect the working loader by writing, flushing and verifying an inactive target before selection.

## One geometry

**Q249–250 revised by Q252–253.** The earlier 16-slot baseline gave way to one [32-slot layout](../specs/08-disk-and-recovery.md#metadata-protection-by-role) at all sizes. Four checkpoint copies, three upper copies and two ordinary copies apply in both stages. This adds 64 KiB of fixed reservations and one 4 KiB checkpoint write per publication over the earlier 16-slot comparison. Keep the experiments as evidence for their actual parameters. [ADR 0021](0021-writable-workspace.md) still limits the first workspace to a separate disk experiment with a checked transfer to a fresh installation. It confers no installation authority.

The [host example](../specs/08-disk-and-recovery.md#check-the-example) distinguishes byte agreement, proof of publication and proof of startup. Guest conformance, device durability and large-volume optimization remain separate work.
