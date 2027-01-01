# 12 · Streams and pipes

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

[ADR 0010](../adr/0010-streams-and-presentation.md) · [Launch record](04-execution-abi.md#launch-record) · [Monitor buffers](07-microkernel-and-hal.md#running-tools-from-memory) · [Glossary](../../GLOSSARY.md#objects-and-types)

An assembler writes its last output byte. Its log fills up. Can the linker use the object? **Yes**, if the assembler exits successfully and the object is complete. The launcher must still report the lost diagnostics, even when it has nowhere to print them.

**Stage 0** needs bounded streams, independent results and sequential tools. Supply named intermediates until live pipes earn their cost. The command examples below describe the intended interface. The developer monitor can use positional arguments and reject shared destinations. Shell syntax, concurrent jobs, enhanced formats and a network terminal are outside the first monitor.

## Standard roles

**Q68–Q71.** The native program gets opaque stream references backed by its grants. The launcher binds each role at most once, independently. These numbers identify purposes in the A5 record. A process resolves the supplied handle. Its value can differ from the role number.

| A5 role | Shell | Required operation | Example |
| --- | --- | --- | --- |
| 1 · input | `i` | Read | Source buffer |
| 2 · output | `o` | Write | Object under construction |
| 3 · diagnostics | `e` | Write | Assembler log |

A missing role is unavailable. Supply no implicit parent stream, console, permanent log or fallback to another role. A present, empty input returns EOF on a positive read. An explicit discard sink accepts bytes. A zero-length request consumes nothing and cannot establish EOF. Check authority even for a zero-length operation.

A library can wrap a reference in a C `FILE *` or offer small integer descriptors. The kernel needs no descriptor table for this convention. The IDL descriptor in A5 describes interfaces. It has no role in choosing standard input.

- **Retain locally.** Each alias keeps the same open alive, including its position and any shared wrapper state. Closing one releases that reference. Independent opens can have independent positions. Keep the underlying grant until its last local use ends, subject to revocation.
- **Delegate explicitly.** A child receives a fresh local handle only through authorized transfer. Preserve or narrow rights, interface view, scope and lifetime. A local retain never creates delegation rights, a new open or a second publication owner.
- **Retire.** A stale handle must fail even after another open. An adapter offering checked references must detect retirement. This does not make a freed C pointer safe. After revocation or service replacement, acquire a new authorized binding explicitly. Never redirect an old handle to the replacement or replay a possibly delivered write.

## Byte operations

**Q72, Q74, Q77, Q79–Q80.** A byte is an eight-bit octet. Preserve all values, including NUL, CR, LF, `0x1a` and invalid UTF-8. For a serialized bit sequence use the most significant bit first within an octet unless the format specifies otherwise. Each format specifies multibyte order separately. Prefer little-endian storage where appropriate. Keep the existing little-endian A4 and A5 layouts. Native working representation and physical transmission order are independent choices.

Return the exact count known to have transferred and a status. A short transfer is ordinary. Distinguish progress, EOF, capacity exhausted, would-block, cancellation, failure and an uncertain outcome. A bounded write can accept a prefix and report insufficient room. A fixed buffer never grows on its own. A wait for pipe space can make progress. Offer seek or replay only through an explicit capability.

A write-all helper advances by confirmed progress. Retry only a known remainder when the status permits. Stop on uncertainty and report it. Avoid spinning on zero progress. Accepted bytes can still be volatile.

**Buffering.** Basic operations are unbuffered. A library can add buffering above them. Diagnostics normally go out immediately. Output may accumulate. Aliases of one buffered wrapper share its pending bytes and errors. Serialize access to a shared destination and flush in the required order when switching wrappers. A flush failure counts against the affected transfer. Check the final flush before reporting success. Releasing a borrowed reference, flushing or exiting cannot publish a file. Only the publication owner can request a commit, including an [explicit close with save](08-disk-and-recovery.md#open-and-transaction-lifetimes).

## Independent results

**Q73, Q78–Q79.** Keep process outcome and transfer results separately. Apply the following to distinct, supplied destinations after all required writes and flushes settle. A completed zero-byte result is valid. An absent destination has no result. If service loss prevents confirmation, report the affected result as incomplete or uncertain and never certify missing bytes.

| Process outcome | Artifact `o` | Log `e` | Launcher observation |
| --- | --- | --- | --- |
| Exit 0, both transfers complete | Complete | Complete | Success |
| Exit 0, only log fails | Complete | Incomplete | Success with diagnostic loss |
| Exit 0, only artifact fails | Incomplete | Complete | Artifact unusable |
| Orderly nonzero exit, both transfers complete | Incomplete | Complete | Tool failed, log available |
| Orderly exit, both transfers fail | Incomplete | Incomplete | Both losses visible |
| Fault, forced stop or `abort` | Incomplete | Incomplete | No orderly completion |

For every other combination, require orderly exit **and** status zero **and** successful artifact transfer for `o`. Require orderly exit and successful diagnostic transfer for `e`. Latch each failure independently through suspension and continuation. Keep diagnostic loss observable in the result even if the logger disappears. A job may explicitly require a log before publishing. When the caller chooses a shared destination, it gets one mixed sequence. A launcher that requires a separate binary artifact must give it a distinct destination.

**Monitor test.** Give the producer a three-byte output and a two-byte log. Have it write three bytes to each and exit zero. Inspect the two log bytes with `exam` or export with `dump`, retaining the incomplete mark. Allow `save` and subsequent input for the object alone. Repeat with capacities reversed, an empty result, nonzero exit, BREAK followed by `cont`, then a separate run with `abort`. Partial bytes remain inspectable after safe teardown. No launcher may promote them to executable input.

## Names and redirection

**Q75–Q76, Q81, Q92.** Q92 settles the earlier case question for all native names. Compare exact spelling everywhere, including monitor commands and buffers, built-ins, options, role letters, external programs, paths and named streams. Use lowercase by default. `info.exe`, `Info.exe` and `INFO.EXE` are distinct. Preserve arguments. The first monitor uses ASCII. Defer Unicode normalization and locale rules. Existing firmware paths, protocol literals and numeric grammars retain their own spelling.

The DOS interpreter evaluates explicit redirections left to right. `<` and `>` default to `i` and `o` respectively. `>>` requests append. `e>&o` retains the current output binding. Later redirections do not retarget that reference.

| Command | Effect |
| --- | --- |
| `asm i<source o>object e>log` | Three distinct bindings. |
| `asm <source >object e>>log` | Append diagnostics to the log. |
| `report >listing e>&o` | Both writers share the listing open and position. Closing one leaves the other usable. |
| `report e>&o >listing` | Diagnostics retain the original output. Only ordinary output moves to the listing. |

In the shared listing, write `A` through `o`, release that reference, then write `B` through `e` and flush. Expect `AB` at the original open. Repeat with a failing final flush. Report the loss and withhold publication. After the last release, try the retired handle against a fresh open and expect refusal.

Reject a copy from an absent binding. Validate the plan before starting children or mutating destinations. A diagnostic-only launch can leave both other roles absent. The monitor may reject a request for two writers on one buffer before changing either binding.

## Presentation

**Q80–Q81, Q85, Q90–Q91, Q95–Q96.** Standard roles default to the library’s **Virtual Network Terminal (VNT)** behavior. A launcher or tool can select raw operation on each connection. Carry that choice with the binding, including on a pipe. Binary producers and consumers must do so for binary data, including `copy`, executable images and monitor transfers. No content sniffing. The raw stream never changes bytes.

Use UTF-8 with LF for native text. Put terminal functions and conversions such as CRLF at the chosen boundary, once per direction. Preserve partial text sequences across calls. A logical end in a text protocol can occur while transport bytes remain. Keep it distinct from physical EOF. A prompt must be able to flush without waiting for a newline. Use the same library for a local prompt and eventually a remote session. Protocol negotiation and SSH can wait.

Enhanced transport requires explicit agreement at both ends. Metadata can describe a format. An object transfer still requires authorized grants. Utilities offering richer output must also support the plain VNT text form. Refuse incompatible merged formats before starting work unless the user chooses a common representation or converter. Raw merging is an explicit choice and preserves no implicit record or origin information.

### Interactive console input

**Stage 1 (Q177–178, Q189, Q192–193).** The console service owns interactive input processing for each authorized connection. Provide serial input and output, video with a keyboard, or both. Never require an absent serial port for a usable local console. A display alone permits diagnostics. With no usable pair, withhold interactive readiness. The kernel and HAL can still protect and stop the machine. Preserve the separate [Stage 0 developer console](07-microkernel-and-hal.md#machine-monitor) rules.

Keep one active operator console. Optional diagnostic output to another authorized connection uses bounded independent storage. A stalled mirror cannot block the active path. Switch control only to an authorized connection, isolating previous input, pending commands and approvals. Never combine drafts. Losing a device cannot promote an arbitrary input stream. Apply [direct input checks](10-executive-and-dos.md#the-protected-prompt-without-login) again at the protected prompt.

| Input mode | Console service behavior |
| --- | --- |
| Cooked | Bounded line editing, echo, erase, line submission and configured control characters |
| Character | Immediate character delivery with selected controls active |
| Raw | Transparent bytes, including ASCII control characters |

For example, Ctrl+C can request interruption in cooked mode. In raw mode deliver `0x03` to the application, even if the application uses that byte for Copy. Apply terminal conversions once at the chosen boundary with the VNT library. Keep binary streams raw end to end. A pipe or file containing the same byte cannot request terminal control.

**Return to DOS** requires a protected action from the active console, independent of the foreground program. Use a reserved keyboard action or an unambiguous serial control indication outside ordinary data. No byte value alone can supply it on a transparent channel. The physical gesture and serial encoding remain to be specified and tested. Keep developer BREAK for the armed monitor. Restore DOS settings and input ownership, isolate background output from the protected display and let the displaced job continue. The operator can resume it, request cooperative interruption or separately authorize cancellation. None of these actions grants administrative rights.

## Live pipes

**Activation (Q203).** A shared Executive process supplies pipes on demand. Admit its fixed cost to the Executive and each pipeline's work to its own job. Before starting any stage, establish the service, [reserve every participant and connection](10-executive-and-dos.md#starting-a-pipeline) and protect [progress in both directions](07-microkernel-and-hal.md#progress-on-a-live-pipe). Failure here starts no stages. Loss during operation fails the affected work. Never recreate queued bytes by replay. Retire only after the last endpoint, transfer, retirement and result obligation has settled. Ordinary file redirection, sequential commands and the console remain independent.

**Q82–Q89.** An Executive service owns a bounded, ordered, one-way byte queue. The [pipeline coordinator](10-executive-and-dos.md#starting-a-pipeline) arranges a read grant and one or more write grants. Charge storage and pending work to the sponsoring job at admission. Establish the budget before starting the group. No hidden spool, unbounded growth, seek, replay or record boundaries. Running one tool to completion with a named intermediate remains a distinct operation.

| Connection | Writers feeding the next stage’s `i` |
| --- | --- |
| `a \| b` or `a o\| b` | Only `o`. Diagnostics remain separate. |
| `a e\| b` | Only `e`. Ordinary output keeps its binding. |
| `a oe\| b` | Distinct `o` and `e` writers feed one queue. |

A merged pipe combines accepted bytes. Copying a binding does not duplicate the bytes into two sinks. Preserve order within each writer. Order between writers follows acceptance. Check that every intended edge still has a reader and a writer. Reject orphaned ends, contradictory connections and incompatible formats before launch or file mutation. For example, `a | b <other` would strand the producer.

### Pipeline wiring

**Connect first, then redirect.** Plan every pipe before evaluating each command’s explicit redirections [left to right](#names-and-redirection). Copy the binding as it stands at the copy, including its presentation. Check every instruction, including an absent copy source. Only open destinations retained by the final bindings. Validate the entire group before running a command or changing a destination. Require an intended reader and at least one surviving writer on every edge, compatible formats and authority for each use. A coordinator’s spare cannot satisfy a missing role.

| Command | Final bindings |
| --- | --- |
| `a e>&o \| b` | Both roles refer to the same writer. Releasing one leaves the other live. |
| `a oe\| b` | Two distinct writers feed the queue. Bytes follow acceptance order without record boundaries. |
| `a e>&o >listing \| b` | Only diagnostics feed the pipe. Open the listing for output if the reader accepts the diagnostics format. |
| `a >listing \| b` or `a \| b <other` | Refuse the missing writer or reader. Leave the listing and other files untouched. |
| `a \| b >one >two` | Open only `two`. |
| `a \| b >one e>&o >two` | Open both. Diagnostics keep `one`. |

Supply an A5 entry per bound role. For a copy, the child’s separate local grants refer to the same writer target. Count both references and one writer. For an explicit merge use two writer targets. Neither case supplies two copies of the data. Check the resulting mixture before admission. A file redirect, including append, uses a [private draft by default](08-disk-and-recovery.md#d12--atomic-saves-by-default). Report bytes already visible on a console or explicitly live log. Cancellation cannot recall them.

### Backpressure and atomic writes

**Q83, Q87, Q93–Q96.** A full queue blocks a willing writer. An empty queue with a live writer blocks a willing reader. Wake on progress, closure or cancellation. Nonblocking operations return confirmed progress or would-block. A blocked client must leave a path for another client to drain, fill, close or cancel the pipe. Parking every service worker in a blocked request would deadlock it.

Advertise an atomic write limit no larger than capacity. **Trial value** 4 KiB where space permits. A write within the limit enters contiguously or waits for the entire request. Nonblocking insufficient space means zero bytes and would-block. Larger writes may interleave at partial transfers. Report any accepted prefix on interruption. The VNT layer keeps a split UTF-8 character together across calls from a writer and can submit a complete short line atomically. Raw writers receive only the byte guarantee.

### Closure and failure

**Q85–Q86, Q97–Q98.** Release the coordinator’s spare endpoints at [each handoff](10-executive-and-dos.md#starting-a-pipeline). The service holds no accidental writer. Count duplicates and resolve transfers of grants in flight before declaring an end gone. Readers drain accepted bytes before physical EOF on the last writer’s disappearance. A retained duplicate delays EOF.

When the final reader goes away, wake writers with broken pipe and the accepted count. For the primary output, default to a catchable request to terminate the producer. A handler can choose orderly recovery. An auxiliary diagnostic write reports loss without terminating the producer. Closing a reader conveys no authority to kill another process. [Supervisor action](13-kernel-and-ports.md#notifications-and-signals) remains separate.

**Losing the reader.** Resolve staged references, inherited grants and any transfer that can still consume bytes. Once no reader remains, account for the unread queue and discard it. For an intact service, accepted bytes equal confirmed reads plus queued bytes, bytes removed by a read whose delivery is uncertain, and discarded bytes. Preserve the accepted prefix on a service interruption. If [K5 cancellation](07-microkernel-and-hal.md#interruption-outcomes) already won, keep its transport result and do not write into the caller’s buffers. A worker’s remaining cleanup reference still costs storage but cannot authorize more I/O. Report uncertainty if the provider cannot account for an effect.

**Failed final launch.** Use a three-byte raw pipe with an atomic limit of two. Start the compiler with a five-byte write of `ABCDE`. Let its worker accept `ABC` and block on `DE`. The staged assembler reader keeps the queue open after the coordinator drops its copy. Revoke the assembler’s staged output grant before commit. Once the reader disappears, count three discarded bytes and wake the writer. If the service reply wins, report three and broken pipe. If cancellation wins after delivery, a surviving caller gets 8 without a byte count. The worker’s late reply returns 3. The service still accounts for the three bytes. Never retry the five bytes. [Stop and account for the job](10-executive-and-dos.md#starting-a-pipeline) and withhold the draft.

### Pipeline results

On the successful run, the [reserved worker](07-microkernel-and-hal.md#progress-on-a-live-pipe) reads `AB`, waking the ordinary writer to accept `DE`. The assembler can then read `CDE`. A deliberately inherited writer prevents EOF after the compiler closes its own end. Release it, perform a positive read and observe EOF. The assembler can now finish before the compiler reports its exit.

- **Full stream by default.** Check every required stage for successful exit. Confirm all required transfers and flushes, including delivery to the reader. No discard, unresolved effect or shortfall can count as a complete transfer. Preserve each [destination result](#independent-results). A producer exiting with `1099511627776` after EOF can leave a complete log and an incomplete artifact. Even a successful assembler cannot rescue that build.
- **Explicit prefix.** Before startup name the edge, designated reader and exact byte count for a deliberate early stop. Require the pipe service to confirm delivery of exactly that prefix to that reader and its orderly closure. Require clean exits on both sides and every other required result. Permit only the remaining loss caused by this expected closure, including a handled broken pipe. For example, deliver `AB` from `ABC`, discard `C` and report broken pipe for the write. `DE` never entered the queue. The pipe accepted three bytes and delivered two. Keep the producer’s output marked incomplete. This exception cannot turn a partial artifact into a complete one. A short or uncertain read, another error or an unexpected stop fails.
- **Publish separately.** Use the [shared pipeline result](10-executive-and-dos.md#starting-a-pipeline) and the owner’s save decision. A lost optional log stays visible. A required log must succeed. Repeat with the same programs and raw file redirection, checking the producer before supplying a named intermediate. Stage 0 can continue using this sequential path.

### Acceptance cases

| Case | Exercise | Required observation |
| --- | --- | --- |
| 12-A | Compare all [wiring examples](#pipeline-wiring). Try an absent source, incompatible merge and shared open. | Reject invalid plans before opening destinations. Verify target identities, surviving references, mixed acceptance order and untouched files. |
| 12-B | Repeat the five-byte transfer through a full pipe with a staged reader. Fail startup, cancel first, then allow startup in separate runs. | Account for every accepted byte, staged grant, spare, child and outstanding use. Drain before EOF. A retained writer delays it. |
| 12-C | Request a two-byte preview. Repeat with one byte, lost confirmation, a fault and a full-stream build. | Only the stated prefix and clean outcomes allow early consumption. Report all discarded and uncertain bytes. |
| 12-D | Finish the assembler before the compiler reports [04-Y](10-executive-and-dos.md#observing-a-tool-result). Repeat with success and a lost save reply. | Keep the exact exit and diagnostic result. Never publish on EOF or save twice. |
