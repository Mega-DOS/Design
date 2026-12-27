# Keep representations of one object coherent

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** Let callers use the representation that suits the operation. A byte reader, a directory browser and a tool editing one stream can all work with the same filesystem object. Bind each view to a [revision of that object](../specs/08-disk-and-recovery.md#d10--object-identity-across-names-and-histories) so the views agree without keeping independently editable copies in sync.

For example, a directory tool can list the children of `tools.zip` while a transfer program reads the original ZIP bytes. If the optional ZIP reader stops, [copying the stored archive still works](../specs/08-disk-and-recovery.md#d6--services-in-the-executive-job).

## A portable file keeps its bytes

Store a file marked portable in its packed form. Its seekable main stream holds the authoritative bytes. For a universal `copy.exe`, filesystem metadata can describe where the directory, architecture slices and resources lie in that stream. An [access method](../specs/08-disk-and-recovery.md#d5--virtual-streams-and-directory-views) can expose them as properties and virtual streams over the same bytes. A reader can copy the file even when the access method is unavailable.

Never thin a portable file. Running it, inspecting it or rebuilding its index leaves its object ID, revision and bytes unchanged, including the DOS stub, padding and unfamiliar slices. Serialization reproduces the packed stream byte for byte. The same preservation rule applies to a portable library. Each executable slice remains a complete PE32+ unit under [ADR 0001](0001-program-units-and-applications.md).

## Installation creates a separate object

An installer reads its source and creates a [locally optimized application](../future-goals.md#local-installation-and-optimization). It leaves the source and all its hard links intact. The installed application can use native streams and omit declared optional components. Its views describe what was installed. This transformation is one-way. Serializing the installed object cannot promise the original installer, the omitted contents or portability to another machine.

## What an edit means

Changing representations cannot expand a caller’s grants or bypass [sharing rules](../specs/08-disk-and-recovery.md#d13--access-sharing-and-visibility). The right to run an executable grants no right to edit it. Stage a supported edit privately, validate the resulting structure and publish the affected streams and their directory together in [one atomic save](../specs/08-disk-and-recovery.md#d12--atomic-saves-by-default). If validation fails, leave the old revision in place. A tool may offer to save the rejected bytes separately as opaque data.

Bind each derived index to its source revision. Account for the storage and ignore a stale or unavailable index. An active reader or running image must keep the revision it validated for as long as it needs the bytes, including later page faults. Pin that revision or keep an exact private copy of the required contents. Looking up the pathname again could splice two revisions together.

**Test.** Give a portable installer two hard links. Start copying revision 7 and pause after the directory. Install its x86-64 application. Verify that both names still expose revision 7, including ARM64. In a separate authorized edit publish a complete revision 8 with a larger ARM64 slice. Finish the pinned copy. It must contain exactly revision 7, even where the new layout moved the x86-64 slice. A fresh open sees revision 8.
