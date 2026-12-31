# Keep a verified toolset on a small native workspace

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #34](https://github.com/Mega-DOS/Design/issues/34).** The linker can successfully replace `LD` with a program that cannot rebuild the tools. The earlier executable must still work with its own assembler, compiler and sources after the machine resets. Retain one [selected toolset](../../GLOSSARY.md#objects-and-types) independently of ordinary saves. Change it in one authorized save after a [clean trial across reset](../specs/09-native-tools.md#selecting-a-working-toolset).

Use [the native subset](../specs/08-disk-and-recovery.md#d15--first-writable-workspace) on a separate data partition. Reuse [the RAM filesystem’s logic](0009-native-filesystem.md) and [the volume service’s authority checks](0020-block-grants.md). Pay for private edits, version retention, redundant metadata and bounded evidence of individual saves. A receipt can settle a lost reply without keeping the program. The selection keeps the program even after that receipt expires.

An early exFAT driver would ease host interchange. [Basic exFAT, §§3.1.13.2 and 8.1](https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification) describes a dirty flag and recommended write ordering. Those supply neither Mega-DOS revision holds nor a durable answer about a specific save. We would have to design and test additional recovery machinery alongside the foreign driver. Interchange can wait. Carry checked files forward without making [the Stage 1 loader](https://github.com/Mega-DOS/Design/issues/12) read this experiment.
