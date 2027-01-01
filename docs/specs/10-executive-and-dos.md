# 10 · Executive and DOS

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Opening draft** · Requires [04 Execution ABI](04-execution-abi.md), [05 Boot policy](05-boot-policy.md), [07 Microkernel and HAL](07-microkernel-and-hal.md) and [08 Disk and recovery](08-disk-and-recovery.md) · Informs [P1 Self-hosting](02-reference-machine.md#p1--two-workloads-to-demonstrate)

**DOS is the whole base operating system.** A person at the prompt can inspect the machine, edit a file, build a program and run it. The shell and the tools that ship with it give DOS much of its character. A user who replaces the shell or boots into a desktop is still running DOS.

Keep the system as small as the work allows. The [Stage 1 workstation](02-reference-machine.md#from-the-bootstrap-system-to-stage-1) provides a minimal command line and a usable full-screen editor. A general TUI library and richer utilities are [Stage 2 goals](../future-goals.md#stage-2--complete-text-system). Running a graphical program should bring in the services that program needs. The test for a new dependency is which user task would fail without it.

You save `COPY.C`, start a build and continue editing. The compiler stops responding. You switch to the prompt, inspect the build, cancel it and return to your unsaved edit. What has to keep running for that to work?

**Must** identifies a requirement. **Proposed** identifies a design to test. The `info` command is required. Other command names and example output are illustrative.

## E1 · Who runs the machine

The microkernel enforces isolation, grants, job commitments, scheduling and message delivery. The **Executive** supplies system services in user space. Each service runs in a separate user process in the [Executive job](08-disk-and-recovery.md#d6--services-in-the-executive-job). A shared guarantee gives services a common memory budget. Each still needs its own grants to call a sibling or map a buffer.

Executive services may use full C23 and [Objective-C23](06-base-languages.md#objective-c23-in-the-executive). Use ARC for local Objective-C ownership. Select critical services explicitly for static stack proofs. All services remain isolated and accountable for their resources. The built-in command interpreter is an ordinary user process outside the Executive. The [immutable release](03-installation-trust.md#t4--scope-of-trust) protects the copy available for startup and fallback. Its running instance receives only the grants provided at launch or explicitly granted later. A user can choose another everyday shell.

**Shared functions.** The editor, shell and command-line tools use the same Executive services. Use small libraries where several programs need the same complex operation. A library runs with its caller’s grants. For example, a reusable text reader can assemble a line across several reads. The file service controls which revision is open and whether another writer can open it. The editor can keep reading while the shell is stopped.

### Other clients of the microkernel

Build the Executive as one coherent release of [independently linked and protected services](../../research/executive-boundaries.md). A release can replace the whole set together. A contained fault can still restart one service under E5. An interface describes what a caller may request. A library runs in its caller. A service that needs independent authority or fault containment runs in its own process.

Other operating environments can use the [same job mechanisms](01-jobs-and-memory.md#execution-and-authority) and call Executive services through grants. For example, a library can translate a descriptor to an existing stream reference and call the file service directly. A shared compatibility service can have its own job. Keep DOS launch, naming and stream conventions usable with [POSIX compatibility](../future-goals.md#posix-compatibility) absent. Optional environments can start later. They leave the [single initial process](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read) unchanged.

### Objective-C base library

Follow the [Clang source compatibility goal](06-base-languages.md#clang-source-compatibility). Keep public C interfaces usable from ISO C23. Use ordinary Objective-C classes, protocols and ARC for local implementations. The Executive must work without Foundation or an `NSObject` hierarchy. Host experiments may use platform frameworks when they identify those dependencies.

**Proposed public root.** Start with two methods for constructing a local instance.

```objective-c
__attribute__((objc_root_class))
@interface Object
+ (instancetype)alloc;
- (instancetype)init;
@end
```

The compiler supplies ARC operations and field cleanup. The runtime manages instance storage, reference counts, class metadata and message dispatch. Keep manual ownership operations out of the public interface. A subclass can implement [`-dealloc`](https://clang.llvm.org/docs/AutomaticReferenceCounting.html#dealloc) to relinquish a handle or other resource outside ARC. ARC supplies the superclass call. Cleanup must never publish a draft.

**Local type information.** Provide runtime functions to query the actual class, its ancestry, declared protocol conformance and available selectors without sending an overridable message. Leave room for a proxy to describe itself differently through a method such as `-class`. Neither answer establishes authority. Use pointer equality for local instance identity. Express value comparison, hashing, copying and [service behavior](#proposed-interface-contracts) through protocols as needed.

**Dispatch in services.** Follow [06 C2](06-base-languages.md#dynamic-dispatch-and-method-replacement). A service may select a different receiver for each request. It must never swizzle a method. Swizzling a proxy in an application cannot change the service’s method bindings or widen a grant. The service checks the live grant on every request, even when the proxy claims to support the operation.

A service can expose thousands of inspectable objects through one receiver backed by a table of C records. A service handle and a local object pointer have separate lifetimes. Only objects exposed through the Executive require [inspection](#inspection-and-info).

Start with caller-owned buffers, counted text and byte spans, typed status results and the collections a service actually uses. The [inspection experiment](../../scripts/probe-base/README.md) returns a small page of fields directly to a C caller. It needs no boxed numbers, dictionary or string conversion. Keep formatting in the DOS client. Add shared library facilities when a concrete service needs them.

**Library dependencies in source.** Clang’s [object literals](https://clang.llvm.org/docs/ObjectiveCLiterals.html) can introduce class dependencies. For example, `@42` and `@[item]` expect `NSNumber` and `NSArray`. Prefer ordinary integers and typed buffers in base services. Indexed subscripting can use a method on a Mega-DOS class directly.

### What is an object?

An **object** is a resource the Executive can refer to as an individual. Its service can tell whether two references still designate the same thing, when that thing ceases to exist and what a caller can do with it. The filesystem gives some objects persistence. [08 D4–D5](08-disk-and-recovery.md#d4--projecting-properties-from-typed-streams) already use this model for files and their projected contents.

**Identity and access.** Consider a build visible as both `/Jobs/7` and `BUILD:`. Two bindings name one job. A process with a direct grant can work with it even if neither name appears in its namespace. An inspector and a supervisor can hold different grants to that object. Each process uses its own handle. Closing the inspector’s handle leaves the build running. If the job ends and its number is reused, the old reference cannot reach the new job.

**Common model.** Ask what this object is, which interfaces it supports and which operations this caller may perform. A UTI describes a type. An interface describes behavior. A grant supplies authority. A type declaration in a file cannot give the file the behavior or privileges of a live job. Basic operations must work with the type registry absent.

| An object can offer | Example | Meaning |
| --- | --- | --- |
| Properties | A job’s current memory use | Read a typed value. A later query can return a different value for the same job. |
| Streams | A console’s output stream | Send bytes. The stream can support writing without supporting seeks or replay. |
| Named children | A ZIP archive’s directory view | Look up and open a member with its own identity within that archive revision. |
| Other operations | Cancel a job | Request an action through the job control interface. Reading job status gives no permission to cancel. |

All objects support [inspection](#inspection-and-info). The behaviors above are optional. A plain file can still consist of a single main stream. A directory and a job can both offer enumeration if they expose children. A command such as `DIR` can use that one interface. The service supplies the result and enforces the caller’s rights.

**Use a stream for byte I/O.** A memory buffer, serial console, file, pipe or connected stream socket can supply the same sequential operations. A compiler can write assembly to a bounded memory stream today and to a file or pipe later. It needs no knowledge of the destination. Ask separately for seeking or replay when necessary. Preserve message boundaries on transports that carry discrete messages. Networking can wait until after Stage 1.

**Command bindings.** Apply [exact case and left-to-right redirection](12-streams-and-pipes.md#names-and-redirection). Arrange only the requested [standard roles](12-streams-and-pipes.md#standard-roles). The library supplies switchable VNT presentation. The Executive supplies [live pipes](12-streams-and-pipes.md#live-pipes) and reports stage outcomes to the shell. Keep a file’s publication grant with its sole owner. Follow [one numbered attempt](#launching-a-tool) through preparation, cancellation and completion.

**Cost and lifetime.** Give the service freedom to represent identity within its own scope. A stored file has an object ID scoped to its filesystem. The selected tree determines which state is visible. A ZIP member can use a pinned archive revision and member key. A live job needs an identity valid for that particular run. No universal UUID, disk record or permanently allocated entry in the object manager is required. If the service can no longer identify the original target, report the reference as stale. Never silently resolve its former name again.

### Opens and delegation

Opens, streams, transactions, directory enumerators and namespace views are first-class objects. A service can expose each independently through a grant, even when the object has no name. A file owns its content. Each open carries its own access mode, sharing agreement and position in the selected stream. There is no requirement to allocate a separate Objective-C instance for every object.

Open a file containing `ABCDEFGHIJ` twice. Call the opens A and B. Delegate a read handle to A to a helper. The helper gets a fresh local handle with its own rights and lifetime. Both handles to A **must share its cursor**.

| Operation in order | Result | Cursor A | Cursor B |
| --- | --- | --- | --- |
| Read 3 through A | `ABC` | 3 | 0 |
| Helper reads 2 through its grant to A | `DE` | 5 | 0 |
| Read 2 through B | `AB` | 5 | 2 |
| Helper releases its handle. Read 2 through A. | `FG` | 7 | 2 |

Serialize cursor changes on the open, including across processes. Advance by the actual byte count. A short read advances only that far. If the reply is lost after delivery, the position may have changed under [07 K5](07-microkernel-and-hal.md#k5--calls-delivery-and-replies). Never silently repeat a consuming read. A new open gives an independent position subject to [08 D13](08-disk-and-recovery.md#d13--access-sharing-and-visibility).

**Ordinary writes.** Let an application use the same file calls on native storage or a writable FAT32 volume. Expose the actual [filesystem capabilities](08-disk-and-recovery.md#d12--atomic-saves-by-default) on the binding and resulting open. Check explicitly required semantics before any truncation. The file library hides the choice of ordinary transaction or conventional buffered write. A conventional file can change before close and may lack a durable receipt. Report partial transfer and uncertain results honestly. The atomic copy, build and save examples require their stated guarantees.

**Atomic writable opens.** The file library can present one file to the application while holding an open and a separate transaction under [08 D12](08-disk-and-recovery.md#open-and-transaction-lifetimes). Share the open when delegation is permitted. Keep the transaction grant with its sole owner. The library routes an owner’s explicit close, commit or abort through that transaction. Closing a borrowed handle drops only that reference. ARC cleanup releases handles without requesting publication.

For example, an editor shares a read handle with a helper and then exits. The helper can finish reading the published file at their shared position if its grant remains live. It cannot recover the editor’s unpublished changes. A pending create that never published leaves the helper with a stale handle.

### Inspection and info

Every object the Executive exposes **must support read-only inspection**. This includes anonymous opens, transactions, enumerators, projected objects and live jobs. The responsible service answers for the object using the caller’s grant. Internal Objective-C instances and C records need no inspection method of their own.

The DOS environment **must provide** `info` as an ordinary client of this interface. Resolve the supplied name in the caller’s namespace and inspect that target. A program holding a handle can inspect the same object without a name. The prompt may issue the call itself when its grant cannot be delegated. Give the command no special authority. An authorized user might see the following for the build in [E3](#e3--keeping-control-of-a-build).

```text
> info BUILD:
Job 7     running
Memory    4 MiB resident minimum   7 MiB committed maximum
Usage     5 MiB resident           6 MiB allocated
          Used / limit
Workspace 384 / 1024 KiB
Handles   43 / 256
File pins 17 / 128
I/O       6 / 32 outstanding
Threads   4 / 16
Supports  Inspect  JobStatus  Cancel
Allowed   Inspect  JobStatus
```

Show authorized [job charges and limits](01-jobs-and-memory.md#j8--resource-accounting-and-safe-failure) from the owners’ existing counters. These figures illustrate a report. They set no default limits. File pins count distinct revisions charged to this job. Usage can change between pages. Never present an unknown value as zero or unused headroom as a reservation.

- **Filter at the source.** Start with the kernel-supplied view and rights of the invoked grant. Report the kind or UTI, versioned interfaces, permitted operations and typed properties only to the extent authorized. The example permits discovery of cancellation support without granting cancellation. Another caller may be unable to discover that interface at all. Omit hidden facts, including their names and counts. Filter before paging so hidden entries cannot create extra pages. Refuse unauthorized inspection without returning object details.
- **Keep inspection observational.** Return no usable handles, raw addresses or private contents. Never consume input, advance a shared cursor, publish a draft, change a lock or enumerate children as a side effect. A report grants no authority. Recheck every operation at use under [01 J2–J4](01-jobs-and-memory.md#j2--delegation).
- **Keep the basic report available.** Use information the owning service already has. `info SRC:TOOLS.ZIP` can describe the stored file without starting a ZIP reader. Inspecting an already exposed archive view describes that view. The basic command works without the type registry, indexer or machine monitor. Render unfamiliar field identifiers generically and quote control characters in displayed text.

**Bind every page to the original grant.** Check the same live grant, endpoint instance, target, interface view and inspection authority on every fetch. A second grant cannot resume the report even if its rights and view match. Reject a mismatched continuation without returning fields or disturbing the original report. On revocation or replacement, stop and report the interruption. Revocation cannot retract fields already delivered. Never splice another object’s fields into a report or present a partial report as complete.

**Proposed representation.** Return versioned, typed fields in bounded pages within [04 A6](04-execution-abi.md#shared-targets). The proposed 256-byte reply limit includes framing. A continuation names only a position in a report. Keep its binding to the grant in bounded service state, check it against kernel-supplied identity and reject stale positions. A continuation carries no rights.

### Proposed interface contracts

An interface groups operations with the same meaning across implementations. Define the arguments, results, rights, side effects on shared state and failure behavior for each operation. Version the interface independently of the class or process that implements it. The names below illustrate how small the contracts could be.

| Interface | Operation | Observable behavior |
| --- | --- | --- |
| Inspectable | Describe the target | Return only the facts visible through this grant. |
| Readable | Read up to a requested byte count | Return the bytes actually read. For an open, consume them from its shared position. |
| Writable | Write bytes | Report the actual byte count. Writing to an atomic draft leaves publication to its owner. |
| Seekable | Set the position | Change the position of that open for all its holders. A readable source can omit this interface. |
| Enumerable | Begin enumeration | Return a new enumerator. Starting a second enumeration gives it a separate position. |
| Lookup | Resolve a child by name | Enforce the view boundary and the caller’s grants even if enumeration is unavailable. |
| Enumerator | Next | Advance that enumerator and return the next visible entries or the end condition. |
| Transaction | Commit or abort | Decide the pending changes within the transaction’s scope. Check separate authority for each action. |

A service checks each operation independently of [inspection](#inspection-and-info). For example, a successful lookup does not imply the caller can list adjacent entries.

**Across processes.** Use the [04 A6](04-execution-abi.md#a6--service-calls-and-buffer-lifetime) handle and operation to select a versioned request. The service validates the [interface view and rights](#local-interface-discovery) before decoding operation-specific fields. A reply distinguishes transport failure from the service’s result. Return objects as [grant attachments](07-microkernel-and-hal.md#returning-grants). Never interpret an incoming integer as a local object pointer, method address or Objective-C selector.

**Inside a service.** A typed C function or an Objective-C protocol can implement the same operation. A C client can read from either service. One call into a service can involve several local method calls. Keep receiver selection and runtime metadata private to the service. The [Readable probe](../../scripts/probe-readable.m) shows how a service might ask a local receiver to fill its own buffer. A client cannot select an arbitrary method by supplying a string.

### Interface definition language

Define each public Executive service interface once in a dedicated **interface definition language (IDL)**. The [interface compiler](09-native-tools.md#generating-service-interfaces) generates client calls and service dispatch from the same declaration. An Objective-C proxy implements each declared method as an ordinary call to the C binding. A service can keep private protocols and helper methods local. Only documented, versioned IDL operations may cross the service boundary. Provide no private operation numbers, selector lookup or fallback dispatch for undeclared calls.

**Proposed first vocabulary.** Give each interface a stable identity and version and each operation a stable number. Never reuse a retired number within that interface. Describe requests, replies and service errors with fixed-width integers, booleans, enumerations, records and bounded byte or element sequences. Distinguish a transferred grant from every numeric field. Declare the required rights and the operation’s effects on shared state. Keep transport failures separate from service results. Leave the spelling and encoding open. See [Cap’n Proto’s numbered declarations](https://capnproto.org/language.html) and [FIDL’s bounded vectors and typed handles](https://fuchsia.dev/fuchsia-src/reference/fidl/language/language).

For a local call, check maximum encoded request and reply sizes, including framing, against [04 A6](04-execution-abi.md#a6--service-calls-and-buffer-lifetime). Reject an oversized inline declaration or use an explicit bulk transfer. Check actual lengths and grant attachments again at the receiver. The service checks live authority and the operation’s preconditions even for calls made without the generated client.

The generated binding supplies [one private reply page](04-execution-abi.md#calling-a-service) for any inline outputs. A synchronous call has room for one result. The binding can reuse that storage after consuming the result. An oversized reply leaves the slot empty and available for correction while the call remains live. For variable-length reports, request another bounded page explicitly under [inspection](#inspection-and-info).

For example, fetching an inspection page leaves the target untouched. Reading the next bytes from an open consumes them for every holder of that cursor. If delivery succeeded and the reply was lost, report the uncertainty under [07 K5](07-microkernel-and-hal.md#k5--calls-delivery-and-replies). A generated proxy must never silently repeat a consuming read.

### Interfaces as types

**Interfaces are first-class IDL types.** An operation can accept or return a `Readable`, and a record can contain one. The value refers to an object through a grant. A file open, a ZIP member and a remote stream can all satisfy the same contract. An interface reference crossing a process boundary requires real grant transfer even when nested inside a record. Each returned reference uses one [reply grant slot](07-microkernel-and-hal.md#returning-grants), including a reference implementing several interfaces.

**Proposed composition.** Write `Readable & Seekable` to require both interfaces on the same object through one grant. For an open, both operations use the same cursor. Deliver the complete result or report failure. A pipe offering only `Readable` can satisfy a copier but cannot satisfy this result. Two independent references require two fields. Never combine separate grants implicitly.

Keep each operation’s identity within its declaring interface. Reversing the order of the interfaces changes nothing. A common combination can have a local type alias without a new interface number, extra handle or additional request. Use [Objective-C protocol lists](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/ProgrammingWithObjectiveC/WorkingwithProtocols/WorkingwithProtocols.html) such as `id<Readable, Seekable>` and [Swift protocol composition](https://docs.swift.org/swift-book/documentation/the-swift-programming-language/protocols/#Protocol-Composition) such as `any Readable & Seekable`.

**A narrower type leaves the grant unchanged.** A local routine accepting `Readable` can use the same reference without reopening the stream. A cast may recover a method the type omitted only within the grant’s fixed view. To give a helper process read access alone, explicitly [delegate](01-jobs-and-memory.md#j2--delegation) a grant without seek rights. Even a proxy implementing both methods cannot use that grant to seek. Recheck rights on each operation. Revocation affects all views of the revoked grant.

### Local interface discovery

**Discover interfaces locally.** Supply the caller’s view of the interfaces with the reference. Testing for a known interface must require no additional IPC or HTTP request, even on first use. The result type already promises its required interfaces. For example, `Readable & Seekable` needs no extra description of either one. A result promising only `Readable` can advertise optional seeking.

**The advertised interfaces and their versions must remain fixed for the lifetime of each handle.** Establish the set when delivering the handle, including any optional interfaces. A new handle to the same object may advertise a different set. Delegation filters the new holder’s view without changing the original. A change in object state, an operation failure or a later inspection cannot add, remove or upgrade an interface on an existing handle.

For example, a stream may initially permit only sequential reading. Once the service has buffered the complete stream, it can offer seeking through a new handle. The original handle still advertises sequential reading alone. A client can keep using its original view without checking for interface changes.

**Bind the view to the grant.** The authorized issuer selects supported interfaces and versions for the recipient. The kernel protects that selection and delivers it with the handle at launch, in a request or in a reply under [04 A5–A6](04-execution-abi.md#launch-record). Delegation can remove optional versions. It cannot add or substitute a version. Reject a binding that no longer satisfies the required type. Omit any reason an interface is absent. The client can answer discovery questions locally, even after copying the reference. A cached answer cannot restore a revoked grant.

**Check every call at the service.** For local calls, the kernel checks the envelope and live authority to call the endpoint. The dispatcher takes the view and rights only from the kernel. Apply these checks even to callers that construct their own messages.

1. Resolve the operation against the documented interfaces and exact versions visible through this grant. For a hidden, absent, unknown or undeclared operation, return the same `unsupported` result with no details or grants. Use identical reply bytes for these cases. Check visibility before operation-specific rights or argument decoding. Never fall back to another version.
2. For a visible operation without the required rights, return `denied`. Neither refusal may reach the implementation or change the object.
3. For a visible, authorized operation, validate its arguments, attachments and preconditions before invoking it.

For example, give one process two grants to open 91, both with read and inspection rights. Both share the cursor. Neither the target ID nor the rights distinguish the views.

| Grant | Visible stream interfaces | Raw request for Seekable v1 |
| --- | --- | --- |
| A | Readable v1 | `unsupported`, even if the sender copies B’s mask |
| B | Readable v2 and Seekable v1 | `denied` |

Even a grant carrying the seek right receives `unsupported` if its view hides Seekable v1. [Inspection](#inspection-and-info) through A omits seeking entirely. Inspection through B can show that seeking exists and is denied.

**Proposed representation.** Generate one read-only descriptor per versioned contract, shared by all matching references in a process. It identifies required interface versions and assigns stable bits to optional ones. Keep grant identity, rights, lifetime and cursor out of the descriptor. The [A5 layout](04-execution-abi.md#launch-record) packs the descriptor identifier and optional mask into the existing flags word. The [host experiments](../../scripts/probe-inspection/README.md#interface-discovery) examine discovery exchanges and [raw calls](../../scripts/probe-inspection/README.md#grant-views).

### Local calls and network RPC

Use kernel-mediated IPC locally. **HTTP is the standard transport for network RPC.** Keep the interface independent of its transport bindings, as in [WSDL 2.0](https://www.w3.org/TR/wsdl20/). The local build must work offline without an HTTP stack. A network binding can map an operation to an HTTP method and route without changing the service contract. Negotiate HTTP versions separately, allowing fallback through HTTP/1.1.

**Proposed network binding.** Expose only explicitly selected operations. A route identifies a target. Enforce the same visibility and rights checks on each remote call using the server’s binding. A hidden route must return the same response as an absent one. A path, a serialized local handle or a client’s declaration of rights cannot supply a grant. Leave local grant transfers unexported until the network binding defines equivalent delegation, lifetime and revocation rules.

| Operation | Proposed HTTP mapping | Reason |
| --- | --- | --- |
| Fetch an inspection page | `GET /objects/{object}/inspection/{page}` | The page can change between requests. Filter it for this caller and return [`Cache-Control: no-store`](https://www.rfc-editor.org/rfc/rfc9111.html#section-5.2.2.5). |
| Consume bytes at an open’s cursor | `POST /opens/{open}/read` | Advancing the shared cursor is an intended state change. Report a lost outcome even if the client reconnects using another HTTP version. |

Check the mapping against the operation’s [safety and idempotency](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2). For example, reject a consuming read mapped to `GET`. Connection fallback cannot justify replay after possible delivery. Keep streaming, payload formats and network authentication open for the networking design. [Smithy’s HTTP bindings](https://smithy.io/2.0/spec/http-bindings.html) illustrate how to specify routes separately from operation behavior.

### Protocols and Swift clients

Choose the smallest contract that describes the operation. A copier needs `Readable` and `Writable` on its two ends. A directory tool needs `Enumerable`. A client that looks up one child needs `Lookup`. Neither lookup nor enumeration automatically implies the other. Keep independent behaviors composable, with shared semantics for cursor movement, ownership, errors and revocation.

The base system must supply `info` without Swift. Keep the proposed [Swift clients and graphical inspector](../future-goals.md#swift-clients) for the fuller system.

### Collection indices

Support **integer and opaque indices** for local collections. Use an integer position for a dense buffer. For variable-length records, let the collection supply a small value that callers can copy, compare and advance without allocating an object per step. For example, the next record after byte 2 might start at byte 5. Only the collection knows how to find it.

An index identifies a position in a view. Advancing a copy leaves the original usable. A slice preserves the parent’s indices for its elements and checks its own bounds. The end position can be compared but cannot be read or advanced. An index neither keeps storage alive nor grants access. Live service cursors and report continuations retain their separate rules.

**Working size.** Use **16 bytes** for a local opaque index. Revisit this choice if real collections show a better tradeoff. A local Objective-C method can take and return the plain C structure by value. At the [04 A1](04-execution-abi.md#a1--calls-between-c-and-assembly) boundary use caller storage and an explicit status. Swift’s [`Collection.Index`](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/Collection.swift) needs an ordering that two indices can evaluate without a receiver. Comparing saved positions cannot establish that they are still valid.

#### When indices expire

**Generation rule.** A checked opaque index **must** carry a 64-bit generation and a 64-bit position. Issue generations from a process-wide counter. Each independently created collection starts with a fresh generation. A copy or slice that preserves positions inherits the source generation. On a committed structural edit, give only the changed view a fresh generation. Each view stores its current generation. Reading or advancing a position checks that local value and needs no access to the counter.

A generation describes which positions are valid. Two copies can have different values in those slots and still accept the same indices. Never use the generation to decide whether bytes are equal, storage is shared or a [file revision](08-disk-and-recovery.md#d10--object-identity-across-names-and-histories) is current.

| Change | Effect on existing indices |
| --- | --- |
| Replace a value in the same slot without changing the position scheme | Keep them. The saved position reads the new value. |
| Insert, remove, append or change record boundaries | Invalidate all positions in the changed view, including its old end. |
| Move or copy storage without changing the meaning of any position | Keep the generation. A retained snapshot or slice of the original keeps its own positions when the writer diverges. |
| Fail an edit before publication | Keep both the old contents and their generation. |

In the [generation experiment](../../scripts/probe-indices/README.md), replacing `B` in `AB` gives `AX`. Position 1 now reads `X`. Save a snapshot and insert `Z` at the front. In `ZAX`, offsets 1 and 2 are both in bounds. Reject the old position and the old end on the changed view. The saved position still reads `X` on the snapshot. This distinction matches Swift’s [element replacement](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/MutableCollection.swift) and [structural mutation](https://github.com/swiftlang/swift/blob/main/stdlib/public/core/RangeReplaceableCollection.swift) contracts.

A checked operation must validate the generation, bounds and element boundary before use. Report a stale index separately from normal end. Protect validation and access together with the same lock or use one immutable version throughout. Publish contents and generation together. Never recycle a generation on address reuse or counter wrap. If no fresh value remains, refuse the structural change. Bare integer indices carry no generation. Bounds-check them and require callers to discard them on invalidation or use a checked position instead.

### Copy-on-write collections

**Independent values.** Editing one local collection value must leave its copies unchanged. This covers the elements stored in each position and their order. If an element refers to a mutable object, two copies can still refer to that same object. Copying a collection of handles cannot duplicate a grant, give an open a second cursor or publish a file edit.

**Objective-C storage.** Ordinary assignment of an object pointer creates another reference to the same instance. Provide an explicit operation to branch a collection into an independent descriptor. Descriptors can share backing storage. The Objective-C implementation owns the decision to copy payload bytes. Before a write, isolate the affected shared storage. Reuse private storage when safe. Keep mutable access exclusive throughout the edit. A change in storage alone preserves [index validity](#when-indices-expire).

The [Swift value experiment](../future-goals.md#swift-clients) can reuse this storage model later.

**Memory.** Charge storage to the job under [01 J5](01-jobs-and-memory.md#reservations-within-a-job). The allocator and collection library handle preparation and cleanup. The kernel needs no collection-specific operation. For a fallible edit, prepare the entire change before publishing the new contents and any new generation together.

**Proposed allocator example.** Copy a 64 KiB buffer in sixteen shared chunks of 4 KiB. If an edit touches two shared chunks, [prepare the operation](01-jobs-and-memory.md#reservations-within-a-job) with 8 KiB of private payload space plus any required metadata and scratch space. Keep the affected range exclusive while editing. For a fallible edit, return an error on preparation failure and leave both copies and their indices intact. A promise to write anywhere in the buffer would need room for all sixteen chunks in the worst case. If the application requires the edit to proceed and cannot obtain the memory, [stop the process](01-jobs-and-memory.md#when-an-application-runs-out-of-memory).

**Objective-C library experiment.** The [host probe](../../scripts/probe-cow/README.md#value-assignment-in-objective-c) uses Clang’s ARC-managed structures and passes a variable’s address to an edit function. The function branches once per batch and replaces the caller’s descriptor on success. Use existing language constructs for independent edits. Preserve ordinary pointer assignment. The choice of library interface and storage granularity remains open.

## E2 · From the first process to the prompt

**[Design #38](https://github.com/Mega-DOS/Design/issues/38), Q177–210.** Begin on one CPU with empty namespaces. Use the [six layers](13-kernel-and-ports.md#where-behavior-belongs) and the [supervisor boundary](../adr/0022-executive-startup.md). An interface such as Writable specifies the exchange. A linked stream library prepares the request with its caller's grants. A running console service owns its endpoint, memory, workers and state. The HAL and microkernel must still preempt, protect memory, retire grants and contain hardware with all these processes stalled.

The [Stage 0 line editor](09-native-tools.md#building-the-first-workstation) can run independently of DOS. A Stage 1 prompt must work without graphics. It must be able to navigate directories, inspect, create, copy, rename and delete files, launch a fresh program, inspect a job and stop it under memory pressure. Retain the full-screen editor checks for cursor movement, scrolling, search, insertion, deletion, load and save.

### Two stages of startup

**Initial image, steps 1–3 (Q182, Q198 revised).** The [release selection](05-boot-policy.md#b3--decide-which-bytes-may-execute) includes the kernel, supervisor, selected console path, storage driver, volume and file services and their linked dependencies through the independent read. Preload the selected service images for the boot disk and required installation volumes. Retire loader I/O and its private reader. Reuse the native format logic with independent I/O. Match the [exact boot partition checkpoints](08-disk-and-recovery.md#reading-the-same-generation) before any writes, confirmation or operator handoff. The volume service owns the runtime identity across verified file-service replacement. The [Stage 0 monitor](07-microkernel-and-hal.md#machine-monitor) can remain independently armed on developer systems. Neither it nor a Monitor or POSIX job supplies a DOS service. Keep the temporary [path 6 experiment](07-microkernel-and-hal.md#redeeming-a-startup-recipe) separate.

**Verified snapshot, steps 4–7.** The supervisor can start designated services by protected reference using the selected plan. Share checked executable preparation code with the launcher. Verify the exact protected bytes, role, revision, dependency set and budget under [M4](02-reference-machine.md#authorizing-the-first-write) and B3. Map those same bytes. Forbid reopening a name, choosing another program or conferring a child's grants on the supervisor. Check required interface publications before each dependent operation. Reject missing or cyclic prerequisites. If a provider stalls, use a bounded deadline. A service's startup plan identifies its authorized supervisor and approved replacement rights. A verified image can supply several isolated instances. Retain essential restart material independently before relying on each provider.

| Step | Who acts | Required result before proceeding |
| --- | --- | --- |
| 1 | Microkernel | Establish protection, accounting and independent timing under [K2](07-microkernel-and-hal.md#k2--from-handoff-to-the-first-independent-read). Admit one Executive job and start exactly one initial process, its supervisor. Establish control and watchdog coverage before blocking. |
| 2 | Supervisor, console driver and console service | Redeem fixed recipes. Complete the [nested write](07-microkernel-and-hal.md#the-first-console-call-on-one-cpu). Establish at least one trusted input and output path with no dependency on disk, including for errors. |
| 3 | Storage driver, volume and file services | [Discover the volume read-only](08-disk-and-recovery.md#authorizing-disk-extents). The file service requests an independently checked read through its driver grant, walks the selected tree and verifies the mounted release before anyone can resolve `SYSTEM:`. A read never authorizes mutation. |
| 4 | Supervisor, object manager, job control, launcher and health service | Start by exact references from step 3. Use protected root grants to build the initial view. Arrange supervision before launching clients. Start health independently of the launcher. Before any native write require the separate session and region checks of M4. |
| 5 | Job control, launcher and protected interpreter | Launch the interpreter in its own job and the file-command client separately. Use the real console path. Have the interpreter launch a known immutable test program in a fresh process with only a completion channel. Verify the actual child's identity and successful exit, even if it exited before the launch reply. Preserve the checked [grant descriptions](../adr/0018-launch-delivery.md). |
| 6 | Health service | Verify the current immutable core, independent storage read and step 5 evidence. On trial, only this service can request confirmation for this system and attempt. |
| 7 | Machine state service and health service | Open the exact selected configuration branch revision, finish required migrations and verify mandatory services and software. Only health can request trial pair acceptance. Establish the protected operational reserves. Finish required durable transitions before operator control. |

**A visible but unusable prompt.** If step 5 displays a prompt but cannot start the child, withhold operator control and confirmation. A lost reply requires the original [launch outcome](#launching-a-tool). A substitute process, old success or second launch cannot prove the first. Report the failing stage without a login or disk error catalog. On failed required trial checks follow [B4–B5](05-boot-policy.md#b4--confirm-only-the-running-attempt), including after system confirmation but before pair acceptance. A restart allowance cannot reset a spent trial. Later failure of an optional shell leaves the protected interpreter available.

**RAM first (Q204, Q210).** Complete the working protected prompt in RAM with no pager dependency. Only then may the supervisor start a pager for an authorized workload. Require [verified backing](07-microkernel-and-hal.md#k3--memory-and-authority), a resident paging path and [admission](01-jobs-and-memory.md#enabling-reserved-swap) before counting any slots. Keep the entire essential set resident even then. A failed probe adds zero backing. Refuse excess work and preserve previous guarantees. Keep swap disabled throughout P1 interactive work.

### The protected prompt without login

Stage 1 can start on a machine with no login provider and no personal volume. Finish steps 1–7 before giving the local operator control. The unattended launch in step 5 exercises the protected interpreter without anyone’s administrative authority. For an installed trial apply [05 B4](05-boot-policy.md#b4--confirm-only-the-running-attempt) before opening the session.

| Scope | Names and configuration | Authority at launch |
| --- | --- | --- |
| Immutable system | The verified snapshot supplies `SYSTEM:`, the protected interpreter and commands, essential service registrations and baseline launch defaults. Resolve startup programs by trusted reference before consulting any search path. | Startup recipes give each service its own grants. Only the health service can request trial confirmation or acceptance. |
| Machine | The selected branch on `CONFIG:` supplies driver settings, mandatory machine services, shared software registrations and permitted machine defaults. Preserve the protected system names and minimum startup requirements. | Machine policy limits what a launch may receive. Changing machine policy requires machine administration. A registration alone grants no access. |
| Personal | After machine readiness, a personal session may use `USER:` for preferences, aliases, private registrations and launch defaults. They can select ordinary tools within machine policy. They cannot replace protected commands or change required services. | A default can suggest a binding. An authorized caller must supply the grant for the child. The launch service sees only its [checked description](../adr/0018-launch-delivery.md). |

**Direct commands.** With no login provider the local operator has machine administration by default at the protected prompt. This trusts whoever controls the local console. Keep a way back to that prompt from a replacement shell. The shell remains an ordinary client. Check the origin of a direct administrative request independently of its text. A console stream, a program name or a claim in a preferences file proves nothing about who made the request.

**Delegation.** A script, alias expansion, pasted command stream or replacement shell can ask for an administrative operation. Require an explicit grant for the operation or separate approval of that specific request at the protected prompt. If the console cannot distinguish direct input from supplied bytes, do not treat those bytes as approval. Give every new job only the bindings and grants selected for that launch under [E4](#job-namespaces). This lets the operator administer the machine while running an unfamiliar build. Even direct administration cannot replace the [immutable release core](03-installation-trust.md#t4--scope-of-trust) or confirm a trial.

**Two boots.** Put a second interpreter and an alias for a protected command on `USER:`. Have the alias claim administrative rights. Start the verified interpreter and resolve the protected command from `SYSTEM:Commands` on both boots. Launch a build with read access to `SRC:`, write access to a selected project output directory and console output. Refuse its attempt to register a machine service. On the second boot remove `USER:`. Omit its binding and all personal defaults. The operator can still run the same build and save its project output. Report a failed personal save visibly and leave `CONFIG:`, the project and `RAM:` untouched by that save.

<a id="proposed-resident-services"></a>

### Resident services

**The minimum installed example.** Count processes after successful startup, before optional activation. Assume one serial path, one independently managed disk with `SYSTEM:` and `CONFIG:` mounted, no `USER:` or RAM filesystem, no paging, login, window system or mandatory extras. There are ten processes in the [Executive job](08-disk-and-recovery.md#d6--services-in-the-executive-job) and two protected ordinary clients. Every row keeps its whole running image, private state, stacks, tables, connections and queues resident. Count workers separately. Apply [E5](#service-replacement) to every replacement.

| Processes | Startup inputs and resident responsibilities | First loss and recovery owner |
| --- | --- | --- |
| 1 Executive supervisor | Selected plans, clean service images, status and restart grants, independent control thread, diagnostics and armed watchdog duty | Loss ends the operating session. Kernel containment and boot recovery remain. |
| 1 console driver | Authorized HAL stream or selected device grants, bounded I/O and notification state | Lose that path. Use another authorized connection where available. |
| 1 console service | Live driver connection, independent input modes, foreground bindings and protected switch capacity | Withhold interaction until restored. Armed monitor entry stays independent. |
| 1 storage driver | Confined controller, queues, pins, interrupt binding and enforced extent lists | Fence the controller, check affected sessions and reconcile through K7. |
| 1 volume service | Verified disk geometry, checkpoint and allocation state for both partitions | Pause paging on the affected disk and permanently invalidate all pending and issued block grants for the lost session. Verify the disk again before reuse. |
| 2 file services | One per mounted filesystem, with roots, opens, locks, pins and transactions | Other mounts can survive. Recover the affected filesystem from verified state and query receipts. |
| 1 object manager | Trusted roots, bindings and live namespace tables | New views and live lookups wait or fail. Captured bindings can remain usable. |
| 1 program launcher | Authorized image references and staged launch work | New programs cannot start. Use recorded decisions and preserve independent jobs. |
| 1 job control service | Session grants, ownership, exit and command records, inspection and cancellation capacity | End the affected session. Start fresh only after safe cleanup. |
| 1 protected DOS interpreter | Verified command image, protected input, control loop and command worker | Job control can request a fresh protected launch. A replacement shell never inherits direct administration. |
| 1 file-command client | Selected file grants, bounded buffers and current operation | Job control can request a new client. Resolve any uncertain publication independently. |

Count the kernel and HAL separately. Share clean immutable pages safely and charge backing once. A second console path can need more drivers. Add a volume process per additional independent disk and a file process per additional mounted filesystem. A second name for one tree adds no process. Measure the [editor and build workloads](02-reference-machine.md#p1--two-workloads-to-demonstrate) separately. Charge transient peaks separately. Supply the measured costs to [#21](https://github.com/Mega-DOS/Design/issues/21) and the full inventory to the [base manifest](https://github.com/Mega-DOS/Design/issues/39).

**Temporary work (Q195–196).** Start the state service using the selected branch grant. It can run migration workers with bounded rights to the candidate. A failed required migration prevents acceptance. Charge the health process, test child, installation operations, state and migration workers through their last use. Installation services own the [boot record](08-disk-and-recovery.md#d1--what-moves-together). Health retires after successful checks, required durable results and handoff of continuing duties. The supervisor retains watchdog supervision. Each service retains validated operating settings. The state service owns persistent changes on `CONFIG:`. It can retire when obligations have settled and restart for a query or update. Require current policy where needed. A cached setting never confers authority.

**Device changes (Q197).** Start with fixed devices. Use an interface for reporting arrival or loss, identifying the live binding and withdrawing it. The supervisor starts or stops selected instances. Drivers report device facts. The kernel and HAL contain access immediately, independently of notifications. The HAL must keep newly discovered devices contained until authorized. On loss of a data disk, the storage services settle transfers, quarantine uncertain state and report affected volumes. Withdraw affected live names through the object manager. Captured names confer no right to a replacement. Revalidate and reconnect explicitly. Keep [general Plug-and-Play](../future-goals.md#the-fog) separate.

**On demand.** A shared [pipe service](12-streams-and-pipes.md#live-pipes) can start on the first pipeline. Start richer configuration queries, other device drivers, access methods, the type registry, indexing, package handling, update preparation, networking, audio and graphics when authorized work requires them. Keep both [offline rebuilds](09-native-tools.md#n5--proving-independence) independent of those optional extensions.

**Progressive interfaces (Q208).** Starting a process does not publish a service. Bind each ready interface to an authorized view and live endpoint. For example, a volume can offer inspection, then verified reads, then separately authorized allocation. Keep the supervisor aware of required publications and deadlines. The service owns the checks. A read grant never grows write rights. A privileged caller cannot bypass publication by knowing the endpoint number. On withdrawal, stop dependent operations, resolve calls and require explicit reconnection under fresh authority for a replacement.

An authorized registration can remain visible while its provider is stopped. Listing names must not start providers. Only a permitted operation can request activation through the supervisor. For example, copying a ZIP file needs only the file service. Opening its directory view can start the ZIP reader. Reject circular startup dependencies. A failed optional start must leave essential services usable.

Reserve capacity for cancellation, fault reporting and essential I/O before admitting optional work. On the [128 MiB workstation](02-reference-machine.md#p1--two-workloads-to-demonstrate), measure physical usage, swap use and unused commitments separately at the first prompt, after the first optional activation and after releasing its last client. Include the peak while starting the service. An idle provider can exit only after settling outstanding operations and accounting for its live grants.

### Remove one dependency

Begin with the protected CLI. Add each feature, exercise it, then remove it and repeat. Keep the operator's [way back](12-streams-and-pipes.md#interactive-console-input) and the resident inspection and cancellation paths independent of these features.

| Missing component | First lost operation | Surviving path |
| --- | --- | --- |
| Optional Monitor or POSIX job | Hosted debugging or compatibility calls | Native DOS. Privileged diagnostics on an armed developer boot have their own entry. |
| One console path | Input and output on that connection | Another authorized console after explicit transfer. Without one, withhold interaction. |
| Optional login, personal storage, desktop or alternative shell | Sign-in, personal access or the selected interface | Direct protected prompt under the no-login policy. Never redirect a personal write. A mandatory provider must pass step 7. |
| Idle configuration provider or dynamic device manager | New authoritative query or automatic configuration of new hardware | Validated current operation. Restart the provider for queries. Enforce device withdrawal independently. |
| Pipe service, pager or calendar service | New live pipeline, new swap capacity or persistent alarm | Sequential tools, RAM-backed commitments and local deadlines. Loss of live paging state instead requires K3 recovery. |
| Optional type registry, indexer or archive handler | Discovery, search or member access | Open and copy ordinary file bytes directly. |
| Launcher after readiness | Start a new program | Existing interpreter, file-command client and job control. A failed launch test before readiness blocks the session. |

### A read-only ZIP directory

List the members of `TOOLS.ZIP` with the same C23 client that lists a stored directory. Open a member and read its bytes without extracting a copy to disk. This [directory view](08-disk-and-recovery.md#d5--virtual-streams-and-directory-views) is the first Executive service to compare in C23 and Objective-C23. Use archives with **stored, uncompressed members** for the first trial. Keep the view read-only.

**One contract, two implementations.** Run the same client binary against each provider on the reference machine. Hold the archive, grants, job limits and sequence of requests fixed. Use the same [interfaces](#proposed-interface-contracts) for inspection, enumeration, lookup and reading. Compare names, bytes, positions and errors. The C client must link without an Objective-C runtime. Keep local protocols and [ARC](06-base-languages.md#objective-c23-in-the-executive) inside the Objective-C23 provider. Run both implementations without Foundation.

**Who owns the view?** Open two enumerators on the same archive view. Read two entries through A. B must still return the first entry. Fail construction of a third enumerator just after it acquires the view. Release that reference exactly once. Cancel A and, in a separate run, revoke its grant. B must still be able to read the second entry under its independent grant. Replace the archive while a member is open. The old handle returns bytes from its original revision or reports a stale view.

**Measure the tradeoff.** Compare linked code, metadata, runtime dependencies, translation cost, dispatch time, peak resident and committed memory, and the deepest cleanup path. Measure cold activation, repeated operations and cleanup after the last client leaves. Account for live objects and revision pins. Review implementation complexity side by side, including ownership bookkeeping, failure paths and generated helpers. Report where either implementation simplifies the work and what it costs.

**Keep the provider optional.** Start the [access method](08-disk-and-recovery.md#d6--services-in-the-executive-job) on demand. With it absent or stopped, ordinary copying of the archive must still work. Boot, paging and both offline rebuilds must succeed without the provider. [Native Objective-C23 support](09-native-tools.md#when-a-service-needs-objective-c23) remains part of Stage 1 whatever the comparison shows.

## E3 · Keeping control of a build

**Session ownership (Q184–190).** Start job control and program launch in separate Executive processes. The launcher prepares an authorized image and submits a launch. Job control supervises the interactive session, tracks completion and accepts authorized inspection, interruption and cancellation requests independently. The kernel enforces admission, termination, revocation and the decision for each launch attempt. Even if every launch worker stalls, use existing grants for `info` and `cancel` without starting a utility or contacting the stalled job.

Keep the protected interpreter in its own job for the session. While a replacement shell has the foreground, the interpreter waits with its own control capacity. The [Return to DOS action](12-streams-and-pipes.md#interactive-console-input) switches the console back without interrupting or killing the other program. Give the interpreter an ordinary command worker and an independently runnable control loop. Use ordinary threads, notifications, waits and calls. Keep a blocked launch, copy or inspection off the cancellation path. Preserve command identity and report outstanding work on return. Cancel the specific wait or request, or use authorized termination of the whole offending process. Never forcibly remove just its worker.

**File commands (Q191, Q201–202).** Evolve the Stage 0 [workspace client](07-microkernel-and-hal.md#the-workspace-client) into a separately protected resident client for listing, reading, creating, copying, renaming and deleting. The interpreter parses and dispatches. Reserve the whole route for one user-directed command. The client receives only the selected operations and grants. Keep this client outside the interpreter's process so it can be stopped independently. The file service owns directory and transaction semantics. The volume service protects the physical publication.

**One walk.** Resolve `SRC:` from a captured binding. List with a directory grant that permits enumeration. Give the file-command client scoped directory grants. It opens `SRC:COPY.C` for reading and asks the destination file service on another mount for an atomic edit. The destination service issues the open and nondelegable transaction directly to the client. Stream bounded chunks, track confirmed counts and keep the prior destination intact on prepublication refusal. The services need no grants to one another. A second file command may wait. Keep protected command input, inspection, cancellation, fault handling and their replies available while the transfer stalls.

Before requesting a disk commit, the client as sole publication owner registers a bounded command record with **session supervision**. Reserve space before work, including the filesystem identity, save ID, target, tree, expected revision or creation, operation and status. The record grants no access. If the client dies after delivery, a replacement with fresh inspection authority can query the [receipt](08-disk-and-recovery.md#save-receipts). Retain uncertainty under E5. No automatic replay or path substitution. A future move between filesystems would require confirmed destination publication and separately authorized removal of the exact source. A copy never deletes its source.

Test a new directory, copy, rename within one tree, edit, save and reopen after reset using fresh authority. Compare bytes, object and revision against the expected history. Check durable receipts with independently retained attempt identity. Delete only the intended entry. The session record and RAM files do not survive reset. An editor holding a newer unsaved draft keeps it while a previous save is reconciled.

**Under pressure.** Keep the entire route from console input to a visible result available, including [service dispatch](07-microkernel-and-hal.md#queue-order-and-storage). When ordinary capacity is exhausted, protect enough capacity for **one user-directed file operation at a time**. The user can list a directory, read a file, copy it out, save work or delete a file within the usual grants and [storage constraints](08-disk-and-recovery.md#allocation-groups-and-pressure). Allow large transfers to proceed in bounded, cancellable steps. Keep inspection, cancellation and fault handling available independently, even if that transfer stalls.

Protect the work required for the selected operation. Invoking a command gives neither the shell nor a program it launches general access to the reserve. A full working volume can refuse a save. Preserve the editor’s unsaved text and the ability to save elsewhere with the necessary grants and writable space.

**Default grant lifetime.** Independently launched interactive programs belong to the session by default. Give the shell, editor and build separate jobs. A script may explicitly tie subordinate work to its own lifetime. Separate jobs alone cannot keep a build running if it depends on grants derived from the shell’s job. Under [01 J2](01-jobs-and-memory.md#j2--delegation), ending that job revokes the entire chain. For work intended to survive, have the longer-lived job control service arrange independent grants to the editor and build using its own explicitly delegable authority. If only the shell holds a grant, respect its original lifetime. Give a replacement shell fresh, scoped access to session jobs. It cannot recover the old shell’s handles by knowing their numbers.

For the [09 build](09-native-tools.md#n1--a-build-on-the-workstation), put the build driver, compiler and assembler in one job. They share its approved maximum. An editor holding unsaved changes stays outside that job. To see the difference, assume the build requested a resident minimum of 4 MiB and preferred maximum of 10 MiB. It received a committed maximum of 7 MiB.

```text
> jobs
  7  build COPY.C   running   4 MiB resident minimum   7 MiB committed maximum
> cancel 7
  7  cancellation requested
```

- **Inspect.** Where authorized, show the job’s state and what it is waiting for. Report its resident minimum, preferred and approved maxima, actual allocation and current residency. A description of a grant must omit usable handles, private data and raw addresses.
- **Cancel.** Require independent authority to cancel this job. The displayed number only selects an entry. A stale selection must never cancel a replacement job. A read-only inspector can run the first command and must be refused the second. Job cancellation can terminate its member processes. A call into another job gives the caller no authority to terminate a service worker.
- **Finish.** Distinguish accepting cancellation from completing it. Revoke the build’s derived grants, including those held by longer-lived services. Account for any pages still reachable by a device. Preserve the editor and unrelated jobs under [01 J2–J4](01-jobs-and-memory.md#j2--delegation).

On a consumer system these operations must work with the machine monitor entirely absent. A developer installation gives the shell no automatic monitor access. A debugger may [request entry](07-microkernel-and-hal.md#machine-monitor) on an armed boot through a specific monitor-entry grant. Neither a console stream nor a job inspection or cancellation grant authorizes that request.

## E4 · Opening a file and starting a program

### Job namespaces

**Q183.** The object manager constructs views from authorized roots. Resolve captured bindings locally in a linked library. Keep immutable descriptions shareable and local handles private. Send a relative lookup directly to the owning provider. With the object manager down, a compiler can still open another header under a captured `SRC:` grant. Explicitly live lookups require the object manager. Reject stale or revoked bindings without substituting a root.

By default a job **must capture its namespace at launch**. If the shell changes `SRC:` from project A to project B, the next assembler launched by the running build still sees A when given the build’s source binding. A new build can use B. Each process receives only the bindings and grants explicitly supplied to it under [01 J1–J2](01-jobs-and-memory.md#j1--launch).

Capture fixes the choice of root. A file saved in A can still change. Pass a pinned revision when the exact contents matter under [08 D13](08-disk-and-recovery.md#d13--access-sharing-and-visibility). Revocation still takes effect.

**Live tables are explicit.** A job can opt into live changes for one name table while retaining captured bindings everywhere else. Rebinding a name changes subsequent lookups through that table. An existing open continues to identify its original object subject to revocation. Permission to observe changes gives no permission to edit the table. A new target still requires a valid grant. If the selected binding fails, never silently try a more privileged root.

Present [`RAM:`](11-datasets.md#the-first-ram-workspace) through the file service using ordinary directory grants. For later [dataset administration](11-datasets.md#three-relationships), distinguish browsing an immutable snapshot from following a live mount. A user can find a clone beside a large image even when the image itself contains no directories. Check current authority for both views.

### Opening a relative name

The personal machine has one human operator. Assign permissions by the role each program performs and enforce them through live grants. Programs need no separate user accounts. A program name or a role claimed in a message gives no authority.

| Role in the first RAM build | Authority |
| --- | --- |
| Compiler | Read the source open. Look up and read headers under `include` without listing that directory. |
| Workspace client | Prepare directories, create or replace named build products and hold their transactions as authorized by the operator. |
| Assembler or linker | Write the assigned product stream. The linker can also look up and read the object. Write access alone cannot publish. |
| Tool using scratch | A separate grant can allow creation, private editing, publication and deletion within `scratch` alone. |

**One lookup.** Call the file service on the chosen directory grant. Resolve `sys/types.h` in one [A6 request](04-execution-abi.md#calling-a-service). Reserve 32 bytes for operation fields and allow up to 224 bytes of counted relative path, including slash separators. Compare [exact spelling](12-streams-and-pipes.md#names-and-redirection). In this trial reject inconsistent lengths, NUL, empty components, `.`, `..`, a leading slash or a volume switch. No parent search, aliases or fallback to another root. Check the whole request before effects. Check traversal at each directory, lookup for the name and the requested access to the final object. A missing entry, wrong kind or denied step leaves the tree and existing opens alone.

**Delivery.** Under [D13 sharing](08-disk-and-recovery.md#d13--access-sharing-and-visibility) and [K5 reply delivery](07-microkernel-and-hal.md#returning-grants), give the caller a new local handle to the final open, initially at zero. For an atomic edit deliver the open and its sole transaction grant together. Never expose intermediate handles. Recheck the issuing authority and directory chain through delivery. On abandonment release provisional locks, grants and reservations. A correctable reply error alone leaves the call live.

**Lifetime.** Bind both issued targets to that directory grant’s revocation chain. Closing the directory handle ends that use alone. Revocation cuts off the derived grants, including delegations, while independent grants survive. Settle accepted work and hold each reference through [its actual last use](07-microkernel-and-hal.md#shared-target-lifetime). An open continues to address its object even when the name disappears.

**Position.** Apply [the shared cursor rule](#opens-and-delegation). Require the seek right and a visible seek interface for an absolute position from zero through the current end of the selected stream, inclusive. Refusal leaves the cursor alone. A writer can extend its draft at EOF. Reading a header through another open cannot consume source bytes.

### Proposed object manager

Give the Executive a single namespace rooted at `/`. The **object manager** constructs named views of its subtrees. An application can see `SRC:` without being able to enumerate `/Volumes` or reach adjacent projects. The paths below illustrate the model. Their spelling and the visibility of absolute paths remain open.

| Executive location | Example binding | What the owner supplies |
| --- | --- | --- |
| `/Devices/Console/0` | `CON:` | The console service exposes authorized input and output. |
| `/Jobs/7` | `BUILD:` | Job control exposes inspection. Cancellation needs its own right. |
| `/Volumes/User/Projects/A` | `SRC:` | The file service resolves `SRC:COPY.C` within A and enforces sharing and revision rules. |
| `/Configuration/Console` | `SETTINGS:` | The state service supplies a typed value for `SETTINGS:Rows` without exposing the underlying partition. |

The file service persists directory entries and object identities. The state service persists keys and values. Jobs and devices can appear in the same tree for as long as they exist. A captured reference to job 7 must never reach a new job that reuses the displayed number.

Keep the root bindings small. Share immutable table descriptions between jobs and store only local changes. Keep process-local handles out of shared descriptions. Resolve a name against one consistent table version and enforce the granted boundary through parent traversal, aliases and service handoffs. Once open, use the handle directly with the owning service.

[OpenVMS logical names, chapter 11](https://docs.vmssoftware.com/vsi-openvms-user-s-manual/) illustrate scoped lookup. [NT object directories](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/object-directories) illustrate naming live objects independently of disk directories. [Plan 9](https://9p.io/plan9/about.html) illustrates composing a view for one process.

### Exploring a system view across snapshots

Can the distribution replace just the tools without changing what a program calls `SYSTEM:`? [Apple’s cryptexes](https://support.apple.com/guide/security/background-security-improvements-sec87fc038c2/web) provide a precedent for updating selected system components separately. Try using the existing read-only snapshots on the system partition. Keep the [08 D1](08-disk-and-recovery.md#d1--what-moves-together) storage layout. The job sees a directory assembled from selected subtrees.

| Name in a job | Confirmed release A | Trial release B |
| --- | --- | --- |
| `SYSTEM:Commands` | `/Volumes/System/A/Commands` | `/Volumes/System/B/Commands` (unchanged contents) |
| `SYSTEM:Libraries` | `/Volumes/System/A/Libraries` | `/Volumes/System/B/Libraries` (unchanged contents) |
| `SYSTEM:Tools` | `/Volumes/System/Tools3` | `/Volumes/System/Tools4` |

**Proposed experiment.** Keep one primary snapshot per release so the existing boot pair still selects the complete system. B can share unchanged blocks with A under [08 D8](08-disk-and-recovery.md#d8--proposed-copy-on-write-layout). Have the distribution sign a release manifest binding each destination to an exact source snapshot and subtree. The names in the table are labels for verified identities. Start with disjoint destinations so every name has one owner. Reject ambiguous mappings, missing components and combinations the distribution did not authorize, even if each snapshot is signed separately.

Keep everything needed through the first independent disk read in the primary snapshot. After that read, the Executive can assemble one read-only view for the release. Jobs can capture references to the authorized parts of that view without copying its directory trees. Use the verified system reference to launch the protected fallback shell. A user’s live table cannot redirect trusted startup.

Exercise [05 B2–B5](05-boot-policy.md#b2--stage-and-arm-one-trial) with this example. Stage all referenced snapshots before arming B/8. Try substituting signed Tools3 for Tools4 under B. Reject the mismatched view and withhold confirmation. In a separate run use the correct view. Interrupt that trial before confirmation and verify that the next boot restores permitted A/7 with Tools3 and its matching machine state. Retain each referenced snapshot while a bootable release or live view needs it. Never substitute the latest available component for a missing one.

**What would justify the extra machinery?** Compare a tools-only update using a single copy-on-write snapshot with the same update using separate signed snapshots. Measure update bytes transferred, additional blocks retained through rollback, boot time and peak RAM. Both designs can share unchanged blocks. Separate snapshots earn their cost if the distribution can usefully build, verify and deliver a component independently.

The Stage 1 tools link [static libraries](04-execution-abi.md#a2--object-files-static-libraries-and-program-units). Updating a `.LIB` affects subsequent links. Fixing code already linked into a program requires replacing that program too. Shared library loading, activation without reboot and multi-snapshot support in the bootstrap remain outside this experiment.

### Launching a tool

Use the saved revision of `COPY.C`. Give the compiler input, a private output draft and a diagnostics channel. A name in the command line cannot authorize an open. A process that can open the selected source need not have permission to enumerate its parent or read a neighboring file. A stream grant to write output gives no authority to publish it. A tool that must publish needs its own transaction issued directly to it. A parent cannot delegate its transaction.

**One request, one possible child.** Use a [program launch grant](../adr/0018-launch-delivery.md) bound to the launcher instance, checked program revision, operation and destination job. Validate the selected entry, job and required interfaces. The launcher sees the arguments and checked descriptions. It cannot open the source, redirect the output or exercise the child’s authorities through those descriptions. Permission to start an assembler never supplies implicit access to the compiler’s files.

**Attempt number.** The caller chooses a strictly increasing nonzero `u64` under the exact invoking grant. Serialize acceptance against a protected high-water mark shared by its users. The first accepted number establishes the mark. Skipped and older numbers remain unavailable. Accept the number only when admitting the inline call or reserving a preparation. A delegated launch grant is a distinct, constrained grant with its own sequence. At exhaustion require separately authorized fresh authority. Do not wrap or reset. The caller records the number before sending, including when the reply itself might be lost.

**Status and release.** Reserve a bounded kernel record per accepted attempt. Check the status right and exact grant instance with the number on every query. Numbers alone confer no access. Report preparing with accepted counts, queued, delivered, ended without a child and reason, or committed with the same child identity and [results](#observing-a-tool-result). Repeating a submission cannot start work. Return the existing status through query or reject an old number with no retained record. Never treat an unknown outcome as permission to repeat the launch.

The original holder’s read access can survive launcher death. Reserve the original grant’s kernel status access at admission. If the endpoint dies, retire the call authority and its target reference under K5. Preserve the local status access without issuing a new handle or enabling calls to a successor. Explicit loss of the grant itself ends that access. Allow a build to arrange an independent read-only status grant before delegating launch to a compiler. Bind the observer to that delegation and job, restrict it to the designated attempts and charge its handle and retained interest. It conveys no launch, stop, stream or publication rights. A live launcher may observe decisions and results for its own launches through a bounded status interest. A replacement inherits none.

Each observer releases its own interest or loses it under its grant’s lifetime. Caller exit ends its own interest. Keep the decision and eventual results for surviving authorized observers, including after launcher or compiler exit. Release the record after the last interest and outstanding work end. Keep the high-water mark for the grant’s lifetime. Bound record count, observer count and cleanup capacity before accepting work. Refuse shortages with 5. No durable history across reset is implied.

**Returning handles.** The generated caller reserves the maximum number of returned references for the operation, up to four under [04 A6](04-execution-abi.md#a6--service-calls-and-buffer-lifetime). For example, opening a source as `Readable & Seekable` needs one slot. An atomic writable open requires two slots even if both objects use the same endpoint. The service returns the requested grants together under [07 K5](07-microkernel-and-hal.md#returning-grants). On refusal it can return just an error. Check the result, attachment count, roles, rights and kernel-delivered views together before exposing a proxy. Release all received handles on a malformed result. Never retry an open merely because the reply was lost.

#### Preparing a launch

Use the [A6 header](04-execution-abi.md#program-launch-requests). The following are logical operations. Leave port traps, final IDL assignments and production capacities open.

- **Inline launch.** Snapshot the arguments and the whole vector, validate every delegation and reserve the plan and [K5 call](07-microkernel-and-hal.md#receiving-a-program-launch) together. Queue exactly once. A rejected admission has no effect.
- **Prepare.** For a larger launch submit the staged header directly to the kernel. Reserve the declared totals before copying any batches. Bind the attempt to its caller, grant, pinned selection and job. Check limits before multiplying or allocating. Reject impossible sizes including more argument length words than can fit.
- **Append.** Supply the same grant and number, expected byte and grant offsets and the next nonempty batch. Allow up to 232 encoded argument bytes and up to four whole source entries per operation. Check both offsets against accepted counts, including the offset of an empty part. Reject any excess before acquiring a reference. Snapshot and append the batch in order or change nothing. Arguments may cross batches. Validate all completed fields and check the complete encoding before submission. Query progress on uncertainty. Replaying a batch cannot duplicate its holds.
- **Submit.** Require matching totals and a complete well-formed plan. Freeze it and admit the single final call atomically. Neither Prepare nor Append consumes a launcher token. A bad batch, incomplete submission or unavailable queue before admission leaves a valid preparation unchanged for correction. To replace already accepted bytes, cancel and use a fresh number.
- **Cancel.** Allow the holder to end preparation directly. On caller exit, loss of launch authority, launcher failure or invalidation of a held delegation, end uncommitted attempts. Discard tentative state and wake any waiting caller under [K5](07-microkernel-and-hal.md#receiving-a-program-launch). A late cancellation cannot reverse a decision. Status and cleanup must remain available at ordinary exhaustion.

**Two examples.** Use [A5’s assembler](04-execution-abi.md#launch-record) with child handles 11 and 12. For the compiler, start with the three optional stream roles. Add experimental role 4 for permission to launch that assembler and role 5 for a private scratch stream. For this fixture use rights 4 with descriptor 2 requiring the launch operation (`0x00000200`), and rights 3 with descriptor 1 exposing Readable and Writable (`0x00090100`), respectively. Grant no onward delegation on either. A delegable source is still required for each transfer. For assembler output, explicitly retain delegation on the compiler’s output alone (`0x00080101`) and clear it in the assembler (`0x00080100`). Use a separately authorized intermediate as assembler input.

Prepare five entries and one argument `COPY.C` (12 encoded bytes). Append four entries and the first six bytes, then scratch and the last six bytes. Submit the header alone. The worker checks all five descriptions through its token. Supply child handles 11–15 in this example. The compiler sees `48 + 80 + 12 = 140` bytes. A fifth **inline** attachment never reaches the worker. Revoking scratch before commit prevents the entire launch.

#### Launch preparation costs

Charge the [sponsoring job](01-jobs-and-memory.md#sponsoring-executive-work) for client work. Bound both job and system use. Reserve copied arguments, protected source records, target references, ancestry, future child numbers and slots, status interests and all unwind work up front. Each append converts reserved places to actual holds. Reserve the launcher call separately at admission. Check image, stack, guard, job guarantee, page tables, private launch record and simultaneous copies at peak **before** commit. A late shortage ends the attempt without issuing child handles. Return safe resources exactly once. Keep the decision for its readers and any outstanding worker state until safe release.

**Illustrative field costs.** In a small host model take 24 bytes for the header, 80 for status, 16 for one extra observer, and 72 per grant (32 for the held description and protected references, 24 for ancestry, 16 for a child slot). Count the encoded arguments once in staging. Convert the reserved slot and ancestry to live use on commit. Include a simultaneous 336-byte receive record and a second argument copy inside `MDLP`.

| Example | Preparation | Child record | Simultaneous field subtotal |
| --- | ---: | ---: | ---: |
| Assembler | 120 + 2 × 72 = 264 | 80 | 680 bytes |
| Compiler | 120 + 12 + 5 × 72 = 492 | 140 | 968 bytes |

These are field subtotals. Also budget the per-grant high-water mark, real grant and target storage, watchers, pins, call and worker state, other copies, synchronization and page rounding. One token and a private reply mapping suffice for either call. Protect cleanup and cancellation independently. Count existing backing once. Prove the actual fit on the selected machine before relying on these figures.

#### Observing a tool result

Keep the committed child identity stable. Record its full unsigned exit status or termination reason when known, even before the launch reply. Report the [independent destinations](12-streams-and-pipes.md#independent-results) as absent, pending or settled. Before starting, bind the expected reporting authority to each supplied destination. Check its evidence against this attempt, child and exact destination. The Executive interprets transfer results. The kernel protects the binding and records the outcome. Require confirmed transfers and final flushes. Withhold completion on missing evidence and report uncertainty on provider loss. Accept each final result only once. An unsupported worker claim, an alias or EOF cannot certify a build. The launcher and authorized observers can read status without acquiring the writes or the stream contents.

**04-Y.** Transfer every byte to distinct output and diagnostics and exit with `2⁴⁰`. Preserve `1099511627776` through supervision and scripts. Once transfers settle, the object is incomplete and the log complete. Exit zero with a failed log can instead produce a usable artifact with diagnostic loss. Forced stop leaves both incomplete.

**Publication.** For a build, retain the sole [transaction](08-disk-and-recovery.md#d12--atomic-saves-by-default) with the publication owner. Delegate only the needed stream access. Stop new writes and settle all writer references and outstanding effects, including delegates, before checking the exact draft, inputs, required child outcomes and any required log. Only the owner can then explicitly publish. On failure or cancellation before acceptance, abort the draft and preserve the last good artifact. Never use a saving close for cleanup. Reconcile an accepted save or lost reply through its [save receipt](08-disk-and-recovery.md#save-receipts), separately from launch status. Keep [volatile results](09-native-tools.md) distinct from durable publication.

### Starting a pipeline

**One job per live pipeline.** The shell or build acts as [pipeline coordinator](../../GLOSSARY.md#objects-and-types) outside the stages’ dedicated job. Give it explicit authority over the planned launches, their results and cancellation of just that job. Before the first launch, arm the Executive job supervisor with independent status and cancellation rights for the same work. Keep both sets of rights independent of the stages’ lifetime. The supervisor can act while the coordinator is blocked. On coordinator death it takes over cleanup and cancels unfinished work. Neither supervision nor sponsorship grants stream access or permission to save. See [ADR 0019](../adr/0019-pipeline-startup.md).

1. **Plan.** Validate the [final connections](12-streams-and-pipes.md#pipeline-wiring), selected revisions, job, source grants, formats, required results and success policy. Prepare only the retained destinations. Keep the exact draft’s transaction with its publication owner outside the pipeline job. Make every stage and helper subject to the pipeline job’s lifetime. Bound the job’s chains even in a longer-lived service. Leave independent opens, the editor and other jobs alone.
2. **Admit together.** Check the simultaneous peak against the job and system before starting anyone. Charge pipeline work to its dedicated job. Arrange [explicit sponsorship](07-microkernel-and-hal.md#sponsoring-a-service-call) across coordinator and service handoffs. Fixed service costs remain with the Executive. Reserve the [launch costs](#launch-preparation-costs) for every stage, including execution backing and all copies. Include pipe buffers, provisional and spare grants, issued numbers and slots, ancestry, calls, worker uses, pins, notifications, result interests, [protected progress](07-microkernel-and-hal.md#progress-on-a-live-pipe), cancellation and settlement. Subtract prior promises and control margins once. At each use convert the matching reservation, recheck authority and release surplus. Never spend the same promise twice. Refuse a known shortage before startup. Release tentative resources and abandon private edits without saving.
3. **Start left to right.** Establish every connection, including the next reader, before starting the first producer. Record each [attempt](#launching-a-tool) before sending. Wait only for its launch decision. On interruption query the original attempt, even if the child could already have exited. Never resubmit to discover what happened. A committed stage can fill its pipe while the coordinator starts the reader. No stage may need to finish for the next to start.
4. **Release each spare.** The coordinator holds the source grants. The launch service sees descriptions alone. After the last planned use, close each source as soon as the kernel confirms the staged hold, or on return from the inline call or resolution of its lost reply. Account for each alias and intended duplicate. Transfer holds directly into child grants at commit. A reservation alone keeps no end open. A forgotten duplicate can stall EOF and must be located and released or revoked under authority.
5. **Stop on failure.** On a failed startup or cancellation, close admission to this job before scanning attempts. Order that cut against commit. Cancel preparations and outstanding launch waits, release spares and resolve every accepted attempt. A commit that won still names one child. Stop each surviving member under [J4](01-jobs-and-memory.md#j4--completion-and-cancellation) and retain any earlier exit. Revocation reaches descendants. Never kill a service worker to cancel its caller. Record each cleanup obligation once. If the coordinator fails halfway through, the supervisor can identify and finish the outstanding work. Rechecking a finished one has no effect.
6. **Settle.** End further access, wake peers, reconcile [accepted bytes](12-streams-and-pipes.md#closure-and-failure) and outstanding effects, and retire every call, grant and backing charge once safe. Report cancellation requested separately from cleanup complete. Unresolved effects stay isolated and charged. No progress step may depend on a reply from a stopped child.

**One bounded result.** Reserve one record outside the job’s cancellation boundary, with separate interests for the coordinator, supervisor and authorized build owner. Identify the exact job instance and plan. For each stage record whether it was never submitted, refused before admission, ended without a child or committed. For a commit keep the child identity, full exit or stop reason and independent destination reports. Keep unresolved decisions pending. Track each pipe’s accepted, delivered, discarded and uncertain transfers, required policy, cleanup still owed, and the exact draft and its disposition. Only checked reports bound to this run can settle a field. A job number, EOF or stage’s own claim cannot substitute. Keep underlying evidence until captured, release each interest separately and free the record after the last reader and obligation. Budget retained work under [J2](01-jobs-and-memory.md#sponsoring-executive-work) even after the job ends.

**Publication.** Check [pipeline success](12-streams-and-pipes.md#pipeline-results) and [the exact draft](#observing-a-tool-result) after the last writer and I/O settle. Keep the pipeline result independent of the owner’s save result. Serialize cancellation with the owner’s request for [save acceptance](08-disk-and-recovery.md#open-and-transaction-lifetimes). Failure, cancellation or owner loss before acceptance means abandon once. After acceptance resolve that save once, even after owner loss. A lost reply requires its own receipt. No second save or automatic rollback. The supervisor can report status within its rights. Only the owner can request a save or abort. On owner loss the file service handles retirement. Report visible live effects and diagnostic loss separately.

**Worked peak.** Give the compiler three inline roles and no arguments. Stage the assembler’s two roles and one 232-byte argument (236 encoded bytes). Hold the reader with the first 232 encoded bytes, then append the output and final four bytes. Using the [example costs](#launch-preparation-costs), the compiler needs `336 + 96 + 336 = 768` bytes and the assembler `500 + 316 + 336 = 1,152`. Reserving both subtotals together costs 1,920 bytes before the queue and other costs above. This conservative allowance covers both receive areas even though submission is ordered. Prove actual fit separately.

#### Following one pair of ends

For the [five-byte write](12-streams-and-pipes.md#closure-and-failure), issue the coordinator one delegable writer and one delegable reader. Count the pipe service’s provisional issuer handles until transfer or abandonment under [K5](07-microkernel-and-hal.md#returning-grants). The service keeps the queue and no usable end. The table begins after successful issuance. Count usable or staged grants separately from calls on their targets.

| Event | Writer references | Reader references | Other obligations |
| --- | --- | --- | --- |
| Before compiler submission | Coordinator | Coordinator | Both launch budgets and cleanup are reserved. |
| Inline call admitted | Coordinator and kernel hold | Coordinator | Protect the reply mapping. The launcher receives no end. |
| Compiler committed, reply pending | Coordinator and compiler | Coordinator | The child can run. Resolve an interrupted call by status. |
| Reply resolved, compiler blocked | Compiler | Coordinator | Three bytes queued. Retain the writer call’s own use. |
| Assembler’s first append confirmed, source released | Compiler | Kernel hold | Keep the read target alive through the final append. |
| Assembler commits | Compiler | Assembler | Transfer the hold without a gap. Both children and status records can be live. |
| Instead, the last grant is revoked before commit | Compiler until stopped | None | Drop both staged grants. Discard three bytes. Cancel the job. |

After either branch, keep a cancelled worker’s own target use and ancestry until the matching late completion or teardown. Release its caller’s pin as soon as kernel access ends. Never count a cleanup reference as an open writer. Free the queue once no use can reach it and the result has captured its accounting. Released slots and unused promises are available again. [Exposed numbers](04-execution-abi.md#numbering-grants-and-replies) stay spent.

## E5 · When a service fails

**Recover the service as a process.** Unexpected loss of a worker ends the entire service instance, even with other threads ready to receive. No sibling inherits the failed worker’s partially processed message or retirement. Preserve unrelated processes in the Executive job and surviving clients whenever containment permits.

Close all endpoints of the failed process and resolve outstanding calls under [07 K5](07-microkernel-and-hal.md#k5--calls-delivery-and-replies). If [07 K7](07-microkernel-and-hal.md#k7--recovery-or-system-stop) permits a restart, give the replacement fresh grants and test it before reopening service. Recheck the client’s authority before connecting it to the new instance. An old handle must never silently address the replacement. If containment fails, follow the system stop rule in K7 immediately.

### Service replacement

**Q180–181, Q205, Q206 revised.** The Executive supervisor manages service lifecycles. Services own their state and recovery procedures. For a required Executive service the supervisor alone holds the plan’s separate stop and restart authority. Job control supervises the interpreter and file-command client and uses the launcher for authorized relaunch. Before any replacement the supervisor responsible for that process waits for proof that the old instance cannot act, checks the applicable authorization, safety verdicts and capacity, then launches clean bytes under fresh grants. Each provider checks its own operational state before reopening. Conflicting operations remain fenced until the responsible services reconcile effects. Never depend on the failed process running cleanup code.

- **Essential service.** Give the supervisor separate, limited authority for one automatic replacement during startup and one after readiness per designated service instance in the plan. Track use by the planned role and binding across replacements. A failed preparation spends no allowance. Replacement commit spends it even if verification fails. A new endpoint, a restart or a new session cannot replenish a spent allowance. Further replacements require explicit administrative authorization and all safety checks. Before operator readiness withhold the failed prerequisite. After readiness leave unavailable work offline where safe. Apply [K7](07-microkernel-and-hal.md#k7--recovery-or-system-stop) on lost integrity. A spent trial cannot be retried by replacing a service.
- **Job control.** Loss ends the affected session, even when a recovery object exists. Apply [owner-loss choices](01-jobs-and-memory.md#j1--launch), preserve independently supervised work when safe and settle or revoke old authority. Session records and unsaved work can be lost. Only after safe cleanup can a replacement serve a new session with fresh grants and a protected interpreter. If cleanup cannot be established, recover through boot. The Executive supervisor never takes over the old jobs or reconstructs the session.
- **Executive supervisor.** Failure of this process, including unexpected loss of either essential thread, ends ordinary execution. The kernel and HAL contain hardware independently. Keep armed diagnostics where safe, then recover through boot. Never elect another supervisor from the remaining processes. Follow boot policy for an unaccepted trial. A later crash cannot undo acceptance.

**Opaque recovery objects (Q207).** A service may register bounded RAM with a lifetime independent of its process in the Executive job under [J2–J3](01-jobs-and-memory.md#j3--shared-memory). Reserve and charge the retained and preparing versions, all reachable backing, mappings and retirement together. Protect the last complete version against writers. The service constructs another privately. Seal it and atomically replace the protected reference under live authority, ordered against withdrawal and death. An incomplete publication leaves the previous reference intact. Retain older backing through its last lawful use.

The supervisor needs only the registration's owner, extent, charge, lifetime and authority to retain and remap it. It need not read or interpret the bytes. Give only the authorized replacement for that service a fresh mapping after teardown. Test at a different address. Validate contents, version and ownership in the service. No old pointers, grant numbers, locks, sessions or device rights revive. Reject unusable data and follow the service's own recovery rules. An object can help retain a [RAM tree](11-datasets.md#publication-and-service-restart). It supplies neither a durable save receipt nor independent proof of paging slots. Reset loses it.

**Serialized replacement (Q209).** Reserve the peak of mutually exclusive temporary workspaces. For 48, 80 and 128 KiB, one at a time costs 128 KiB. If the last two must overlap, reserve 208 KiB. Serialize starts only when safe. Contain simultaneous faults immediately. Keep old reachable pages charged and reserve retained images, concurrent dependencies, outstanding transfers, cancellation and verification separately. Never borrow kernel emergency backing. Refuse before spending restart authority if any required resource falls short.

### Interrupted saves

Suppose the storage driver or file service dies during a save. The surviving editor must retain its own working copy while publication is uncertain. Track the save ID and the edit it covered separately from the live draft and open. Report only what the evidence establishes.

| Evidence | What the editor or a command-line tool can report |
| --- | --- |
| Publication request cancelled before delivery | The service never received this request. Preserve the edit. |
| Delivered, outcome unknown | “Save unconfirmed. Your changes are still in the editor.” Keep the edit marked unsaved. An open or private draft may already be gone. |
| Confirmed [RAM publication](11-datasets.md#publication-and-service-restart) | Report the revision as available in RAM. Warn that it will be lost on reset. |
| Durable acknowledgment or matching [save receipt](08-disk-and-recovery.md#save-receipts) | Report which revision was saved. Preserve edits made since that request. The name may now lead elsewhere. |

**Reconcile without replay.** The application may automatically query the original save ID with current authority. For `PENDING`, wait or check again. For `ABORTED`, report that the save did not occur. For `UNKNOWN`, keep the result unconfirmed. A service restart, a test read or matching file contents cannot establish the outcome. A successful close ends the transaction. A continuing commit may have left the transaction open, but all handles to a failed service instance are stale.

After uncertainty, require an explicit application decision to publish again. For example, the editor can offer to compare the current revision or save the retained edit as a new file. Recheck the target and authority under D12. Never treat another close as a status check. An editor’s in-memory copy alone offers no recovery after a machine reset.

If an update instead failed during startup, report the failed attempt and the selected fallback on the next usable boot under [05 B5](05-boot-policy.md#b5--fallback).

## A later test for a personal system

The [full-screen and windowed application experiment](../future-goals.md#graphics-and-audio) belongs to the future desktop. Test the text workstation independently with graphics and audio absent.

## Acceptance cases

Run `python3 -B scripts/model-executive-startup.py` for the [host examples](../../scripts/model-executive-startup.py). They check ordering, synthetic charges and selected failure boundaries. The simulated device results and checkpoint choices supply no timing, hardware, guest or persistence proof. Use the following cases on the proposed system as well.

| Case | Exercise | Required observation |
| --- | --- | --- |
| 10-A · E1–E2 | Boot with loader I/O retired and optional file services absent. Attempt to use a sibling service’s device binding. | The independent read succeeds. The unauthorized operation fails. The protected interpreter launches the test program without a user session. |
| 10-B · E2 | Break the optional shell, then the protected launcher on separate trials. Try confirmation from the interpreter. | The first trial can pass using the built-in shell. The second stays unconfirmed. Only the health service can request confirmation. Report rollback on the next usable boot. |
| 10-C · E1, E3 | Stall a build at its approved maximum. Deny all optional grants of memory. Return to the prompt, inspect the build and cancel it. | The prompt remains usable. Record input latency, physical charges and any delayed reclamation. The editor retains its unsaved text. |
| 10-D · E3 | Attempt cancellation with inspection rights alone. Later reuse a display number for a different build and repeat a stale request. | Both requests fail. The inspector gains no authority and the replacement continues running. |
| 10-E · E4 | Launch with three file grants. Try to read an unrelated source by name. Cancel a larger launch after staging and revoke one grant before a separate launch completes. | Only the authorized inputs work. No partial child runs. Release tentative handles, memory and temporary state on each failure. |
| 10-F · E4–E5 | Stop the interpreter. Have the editor open a file using its own grant. Then return a server-local handle number as ordinary bytes. Restart the service safely and try an old client handle. | The editor works independently. Neither the copied number nor the old handle grants access to the replacement. A freshly authorized request can succeed. |
| 10-G · E5 | Interrupt the save before delivery and again after delivery. Restore safe reads without establishing the second save’s outcome. | Report the two outcomes distinctly. Preserve the unsaved edit. Issue no duplicate write. |
| 10-H · E1, E3 | End the shell’s entire job during a build. Keep one test grant derived from that job and give the build its own independent input grant. Start another shell. | The derived grant expires. The build can still read its input. The editor keeps its unsaved text. The new shell can inspect the build only with a fresh grant. |
| 10-I · E2, E4 | Start the first file service with an empty namespace. Disable all optional providers. Inspect the prompt’s bindings and run a command. | The first block read requires no name lookup. The shell can open files and launch the command. Listing bindings starts no optional service. |
| 10-J · E3–E4 | Give two builds different `SRC:` roots containing distinct copies of `COPY.C`. Change the shell’s default before the first build starts its next tool. Revoke that build’s directory grant. | Later tools use each job’s captured binding. After revocation the first lookup fails without falling through to another project. The second build is unaffected. |
| 10-K · E2, E4 | Use an optional provider, then repeat with insufficient memory and with a circular dependency. | Measure activation and retirement costs. Both failed starts leave ordinary file I/O, the console and job cancellation available. |
| 10-L · E4 | Give two jobs access to directories A and B. Both start with `WORK:` bound to A. Only one shares the live table. Open a file in each, rebind to B and open again. | Both original opens still refer to A. Only the live participant’s new open uses B. Revoking its B grant prevents another open through that name. |
| 10-M · E4 | Give a tool a view rooted at one project. Try a parent traversal, an alias into a sibling project and the sibling’s full Executive path. | Each attempt outside its grants fails. The tool can still open its own input. |
| 10-N · E1, E3–E4 | Give an inspector and a supervisor different grants to one job through two names. Read its memory use, try cancellation as the inspector, then close the inspector’s handle. | The authorized queries describe the same job. Cancellation is refused. The job continues and the supervisor retains its own access. |
| 10-O · E1, E4 | Use the same Enumerable interface to list a stored directory and a ZIP view. Replace the archive while a member is open. | Listing requires no extraction to disk. The original member still names the old contents or reports a stale view under 08 D5. |
| 10-P · E1, E4 | Run the two-open example across processes. Race two 2-byte reads on a fresh A, then try a short read of 9 bytes. | Sequential results match the table. The racing calls obtain `AB` and `CD` in either order. The last call returns 6 bytes and the shared cursor reaches 10. B is unchanged by work on A. |
| 10-Q · E1, E4 | Use the same C caller with C23 and Objective-C23 implementations of Readable. Discover the interface, attempt an unauthorized seek, revoke read access and try another read. | Both implementations return the same authorized bytes. Discovery and refused operations leave the cursor unchanged. No client needs the service’s runtime. |
| 10-R · E1–E3 | Run `info BUILD:` with broad, narrow and denied inspection grants in a consumer release. Inspect a file with optional providers stopped and a job that no longer responds. | Job control can report without the job’s cooperation. Only authorized facts appear. No rights are transferred. The file report starts no optional provider. |
| 10-S · E1, E4 | Inspect an unnamed delegated open, a live enumerator, an atomic draft and a ZIP view by handle. Force several report pages. Revoke one grant and separately rebind a name to a new target between pages. | No cursor, draft or lock changes. Denied fields and their counts stay hidden. Revocation interrupts the report. Rebinding never changes the target of an existing handle. |
| 10-T · E1, E5 | [Future Swift inspection and enumeration test](../future-goals.md#experiments-to-resume) | Keep DOS inspection available without Swift. |
| 10-U · E1 | Traverse a dense byte buffer and a page of variable-length records. Advance one copy of a saved index, revisit the original through a slice and repeat the traversal. Try foreign, expired, interior and end positions through the checked record step. | Valid positions preserve traversal order without per-step object allocation. Invalid steps leave output unchanged. The end follows every valid element index. No operation moves a service cursor. |
| 10-V · E1 | Save an element index and the end of `AB`. Replace `B` with `X`, preserve a snapshot, then prepend `Z`. Try an unrelated view with identical contents, reuse its storage and force generation exhaustion. | Replacement preserves the position. Both old indices fail on the structurally edited view. The saved element works on the snapshot. Unrelated views reject it. Exhaustion leaves data and valid indices intact. |
| 10-W · E1–E3 | Start the pager after the independent read. Inspect a job with the E3 grant while its usage grows from 2 MiB to 6 MiB, all initially resident. Evict 1 MiB, then request cancellation under pressure. | Initially all 2 MiB stay resident. After eviction, report 5 MiB resident out of 6 MiB allocated. The 4 MiB floor and 7 MiB commitment remain unchanged until cancellation. The prompt stays usable. |
| 10-X · E1 | Assign an Objective-C reference, branch its collection and edit each in turn. The [Swift comparison](../future-goals.md#experiments-to-resume) is separate. | Reference aliases observe each other’s changes. The branch isolates its edits. Same-position edits preserve valid indices. |
| 10-Y · E1 | In a fallible batch, edit two shared blocks. Fail the second allocation after preparing the first change. Retry with sufficient memory. | Failure leaves both values and their indices unchanged and releases temporary storage. Success publishes both edits together. The other copy retains its original contents. |
| 10-Z · E1 | Request a job report through a shared C header from an Objective-C service. Vary the grant and output capacity. Inspect the linked dependencies. | With Foundation absent, the service returns only authorized fields and reports refusal or inadequate space without partial output. The client needs no Objective-C declarations. |
| 10-AA · E1 | Give a local proxy a read-only grant. Query its actual class and protocols, then have it advertise write support and attempt a write. Revoke its grant and retry a read through the same instance. | Local metadata still identifies the proxy. The service refuses the write and the later read. Neither request changes the open’s cursor or contents. |
| 10-AB · E1 | Generate C and Objective-C clients from one declaration. Have each read through a shared open, losing the first reply after delivery. Submit a malformed length directly to the dispatcher. | The first caller learns that the outcome is uncertain. A trace shows one request for that read. The second read starts at the advanced cursor. The malformed call never reaches the implementation. |
| 10-AC · E1 | With networking absent, fetch a local report. When the network binding is available, export inspection alone and try the same request with equivalent and then narrower rights. Attempt a consuming read by guessing its route. | The local client needs no HTTP library. Equivalent grants expose the same fields for the same revision. The narrow response omits hidden facts. The unexported read leaves the cursor unchanged. |
| 10-AD · E1, E4 | Request `Readable & Seekable` first from a pipe, then from an open on `ABCDE`. Seek to offset 2. Delegate read alone to a helper, have it read a byte and attempt a seek, then read through the original grant. | The pipe yields no partial result. The helper gets `C`. Its seek fails without moving the cursor. The original holder gets `D`. Revoking the parent grant stops further calls through both grants. |
| 10-AE · E1 | Deliver references of the same type with seek support visible and allowed, visible and denied, or hidden. Trace the first and repeated local queries. Revoke the first grant before use. | Discovery makes no extra calls. The first two advertise seeking. The third reveals no difference between hidden and absent support. Neither the revoked nor the denied grant permits a seek. |
| 10-AF · E1 | Deliver a handle advertising Readable v1 without seeking. Finish buffering, then deliver a second handle to the same stream advertising Readable v2 and Seekable v1. Inspect both, fail a seek and revoke the second grant independently. | The first handle keeps its original interfaces and versions throughout. The failed seek leaves the second advertisement intact. Revocation stops use of the second handle and leaves the first usable. |
| 10-AG · E1, E4 | Open a file for atomic editing, share its read handle and release the owner’s wrapper without explicit close. Repeat with an explicit close and with the helper exiting first. | The file library uses two grants for the owner. Only explicit owner close can save in these runs. Owner cleanup preserves an authorized reader of published bytes. Helper cleanup leaves the draft and cursor intact. |
| 10-AH · E1 | Bypass the proxy. Guess a hidden seek with and without the seek right, copy a broader mask, try a hidden version, an unknown number, a private method and an absent interface. Repeat with malformed operation arguments in valid envelopes. | Each gives the same unsupported result, no grants, no operation details and no cursor movement. Visible seeking without permission gives denied. Only a valid, visible and authorized seek moves the shared cursor. |
| 10-AI · E1 | Start a paged `info` through A. Resume through B, then through a third grant identical in view and rights to A. Retry with A before and after revocation and after service restart. | Only the original live grant can resume. No hidden names, fields, counts or extra pages escape. Each independent live grant can still start its own report. |
| 10-AJ · E1, E4 | Remove optional seeking during delegation without reducing read rights. Launch the recipient, check both views locally and try to use the narrowed handle where `Readable & Seekable` is required. | Neither first query needs an exchange. The parent still sees seeking. The child cannot discover or invoke it and the required composition fails before use. |
| 10-AK · E5 | Lose the reply to a save of edit A, continue typing B, restart the file service and replace the path. Query with fresh authority before and after receipt eviction in separate runs. | The editor can confirm A only with evidence for A. B stays unsaved in both runs. No claim that the draft survives, no automatic publication and no replacement of the new target. |
| 10-AL · E3, E5 | Let an idle worker exit normally. In a second run fault one of two workers midway through cleanup while the other waits on the endpoint. Restart with the same local target ID. | Orderly exit keeps the service available. Unexpected loss stops both workers in the second run. The editor and unrelated services survive a contained failure. Old handles fail and no old notice reaches the replacement. |
| 10-AM · E1, E4 | Generate a caller for a reply containing bytes and four grants. Offer a reply one byte over capacity and correct it while the call is live. Then reuse the storage for another call. | Both ranges fit in one page. The oversized reply exposes nothing. Only the corrected reply publishes, and the next call receives its own result. |
| 10-AN · E1–E3 | Stall a build, exhaust ordinary pins and call slots, deny extra memory and fill the working volume with live data. Return to the prompt. Inspect the build and request cancellation first without permission, then with it. Try saving the editor’s changes to the full volume, then to another writable volume with space. | The authorized report works. Only authorized cancellation takes effect. Report pending cleanup separately. A full-volume refusal leaves the edits available for the successful second save. No step depends on a reply from the build. |
| 10-AO · E2–E3 | Exhaust ordinary capacity. Start a user-directed copy to another volume and stall the transfer. Request another file operation, inspect and cancel a job and trigger an unrelated process fault. | The second file operation can wait. Job control and fault reporting still work. After the transfer finishes or is safely cancelled, the next authorized operation can proceed. |
| 10-AP · E1–E2 | Repeat the [ZIP trial](#a-read-only-zip-directory) against both providers. Interleave two enumerators, fail a third during construction and replace the archive during a member read. | Verify independent positions, identical authorized results and cleanup of the failed acquisition. No old handle follows the replacement. Retain both cost reports. |
| 10-AQ · E2, E5 | Deny activation for lack of memory. In a separate run stop the ZIP service with a member open. Copy the archive as bytes after each failure. | The original bytes remain available. Old handles to the stopped provider fail. Account for released resources and any outstanding charges. The prompt and job control remain usable. |
| 10-AR · E4–E5 | Stage the fifth grant. Repeat an append, interrupt submission, lose the launcher after commit and query through the build after compiler exit. | Observe counts and exactly one decision. Release only the caller’s status interest on exit. Old numbers never start work, even after the last reader releases the record. |
| 10-AS · E4 | Deny each preparation pool and the final stack separately. Compare both worked peaks, closed source handles, last-grant revocation and cancellation after staging. | Protect the previous state on refusal before admission. End invalidated attempts without a partial child. Keep only required outcome and cleanup charges. |
| 10-AT · E4 | Run 04-Y, a failed optional log, an unsettled writer, owner loss and a lost save reply. Try publication through a writer alias and a status grant. | Keep the full exit, transfer states and save outcome separate. Only the authorized owner can publish the checked draft. Never retry to resolve uncertainty. |
| 10-AU · E3–E4 | Deny one unit from each job and system pool. Repeat at exact fit. Fill the pipe, then fail the assembler’s last grant or lose its launch reply. | A known shortage starts nothing. A refusal after startup stops the compiler. Resolve an uncertain attempt once. No spare reader, repeated child or published draft. |
| 10-AV · E3–E5 | Lose the coordinator during staging, after commit and after save acceptance. Race supervisor cleanup with cancellation. Try a stale job, an unrelated draft and a second save. | Preserve the actual child and transaction decisions. Only authorized interests can read them. Restore safe charges once and retain every unsafe charge. The editor survives. |
| 10-AW · E4 | Run the same tools with a pipe and with a named intermediate. Let the reader succeed before the producer reports 04-Y. Repeat with a lost optional log, then require the log. | Keep the old executable for a failed producer or a missing required log. Report optional loss separately. Only the owner can publish a successful result. |
| 10-AX · E1, E4 | Try paths of 224 and 225 bytes, missing traversal, a case change, an escaped root and listing with lookup alone. Open the header twice and delegate one open without seek. | Only authorized exact paths resolve. The delegate advances the shared position by the actual read count. The second cursor stays independent. Denied or out-of-range seeks move neither. |
| 10-AY · E4 | Close a directory handle, then revoke its chain with a derived open live. Repeat during writable open delivery. Try to publish a product through a scratch grant. | Close preserves the open. Revocation ends only dependent access. Interrupted delivery leaves no half pair or provisional lock. A tool can publish its own temporary file and cannot publish the build product. |
| 10-AZ · E2, E4 | Run the [two boots](#the-protected-prompt-without-login) with a project outside `USER:`. Delegate `SRC:` to the build. Try the same permitted machine setting directly at the trusted prompt, from a script and from pasted input. Approve just the script’s specific request and try a second change. | The build can read the source. The launch service gains no such access. The protected command and service set survive substitution. Only the direct request and the separately approved change succeed. The project remains usable without personal storage. No personal write reaches another volume. |
| 10-BA · E2 | Run [Core #96](https://github.com/Mega-DOS/Core/issues/96) on one CPU with empty names. Cancel the console launch before commit. Repeat with both nested calls live and fault each peer in turn. | No tentative child survives cancellation. Check each worker, output, transport and remaining use against K2. Reject stale tokens and handles. Preserve independent control. |
| 10-BB · E2 | Remove serial, local input, graphics, paging, login, personal state, optional device management and pipes separately. Try no interactive path and a visible prompt with a failed child. | With one authorized console and no mandatory login, reach DOS in RAM. Lose only the removed functionality. No pipeline starts without pipe service. With no console or failed test withhold readiness. |
| 10-BC · E3 | Switch away from a blocked raw editor. Stall the launcher and a file operation. Inspect the build and cancel under pressure. Lose the shell, then job control in separate runs. | Restore protected input. Keep the unsaved edit through shell loss under independent grants. Job control loss ends the session. Measure latency and reserves under [#16](https://github.com/Mega-DOS/Design/issues/16). |
| 10-BD · E3, E5 | Perform the directory and save walk. Interrupt before acceptance and after publication, replace the file-command client and repeat after reset. | Preserve the prior destination on refusal. Report only confirmed revisions with fresh inspection rights. No replay or silent retargeting. Keep the full command transcripts for [#17](https://github.com/Mega-DOS/Design/issues/17). |
| 10-BE · E5 | Fail replacement preparation, then verification. Repeat with overlapping workspaces and one page short. Interrupt recovery object publication on each side of the switch. | Spend authority only at replacement commit. Count every overlapping charge. Restore only a complete version in the same boot. Supervisor loss requires boot recovery. |
