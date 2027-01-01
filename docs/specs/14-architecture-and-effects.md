# 14 · Architecture and effects

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Draft for review · Q90–Q115.** Applies [ADR 0015](../adr/0015-architecture-aware-development.md) and [ADR 0016](../adr/0016-effect-system.md) to [06 Base languages](06-base-languages.md) and [09 Native tools](09-native-tools.md). The commands, declaration spelling and diagnostics below illustrate a proposed interface.

A developer wants to replace the temporary stream adapter. Would that remove the microkernel’s dependency on the Monitor? The answer for the Q35 build at [Core d3f615d](https://github.com/Mega-DOS/Core/tree/d3f615db45204d9ce532de24ea6b294a55e331d7) is **no**. Startup still calls the Monitor even if Process no longer needs its streams.

```text
> why microkernel depends monitor
Q35  x86-64  Stage 0  d3f615d

Process uses the Stage 0 stream interface
  microkernel/process.c   104   stage0_stream_append
                          122   stage0_stream_read
  permitted by tools/build/linkage.py line 89

Startup enters the Monitor
  microkernel/start.c      40   monitor
  permitted by tools/build/linkage.py line 94
```

Compare the [two Process calls](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/microkernel/process.c#L104-L122), [startup call](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/microkernel/start.c#L40) and [permitted references](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/tools/build/linkage.py#L84-L94). The example reconstructs a report from source. A link map and a trace would establish different facts.

## Describing a project

Use plain text build files. Any project can adopt the checks incrementally. Require the applicable checks in system builds, including both offline generations. Apply the same declarations to C, Objective-C, assembly and generated code. Require no project-specific C syntax. A build driver selects the components, target and [binary roles](04-execution-abi.md#identifying-a-native-binary) before translation.

```text
component Microkernel.Process
    role kernel
    import HAL.Execution
    import Monitor.Stage0Streams
        reason "Transfer bytes through buffers reserved by the Monitor"
        until  "The native stream service takes over"
    export Process.Control
end

interface Monitor.Stage0Streams
    stage0_stream_append
    stage0_stream_read
end
```

This fragment shows two imports, a proposed explanation and a retirement condition. A complete build would also name the other interfaces Process uses. Encourage rationale on ordinary dependencies. Require a reason and a retirement condition for each temporary exception. Keep the human explanation distinct from the observed path.

- **Ownership.** Associate source files, headers and generated inputs with their components. Publish named build interfaces. Keep implementation details private by default. Permit narrower controls on individual consumers and names. A published build interface need not be a [service protocol](10-executive-and-dos.md#interface-definition-language) or a permanent ABI.
- **Direct use.** Check the actual headers, types, constants, macros, inline functions, instructions and external references each component uses. Carry origins through preprocessing and optimization. Check handwritten declarations and assembly references against the real providers. Moving a forbidden operation into an inline function must still produce a diagnostic.
- **Machine boundaries.** Distinguish the common microkernel, CPU, board, firmware adapter and Monitor even when they share one privileged image. Under [13](13-kernel-and-ports.md#what-a-port-owns) common code can call an approved execution interface. Only its selected implementation may depend on the relevant machine details. A generic checker uses the project’s rules for instruction families and dependencies.
- **Reachable behavior.** A direct dependency rule can allow the preceding call while forbidding common code to name the CPU implementation. A transitive assertion such as `never allocates` reaches through every permitted synchronous call. Check it even when every individual dependency is allowed.
- **Cycles.** Prohibit circular component dependencies by default. Declare necessary reciprocal interfaces deliberately. Prefer separating a shared contract and identifying callbacks explicitly. Two components may call each other at different times without a recursive execution path. No declaration waives the [C6 prohibition on cycles](06-base-languages.md#c6--recursion-and-assembly) in a restricted build.

For example, the [Q35 controller code](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/board/q35/dma/vtd.c#L31-L58) calls both an inline `cpu_pause` and an external `cpu_flush_lines`. A link-only report can miss the first. Access to a [header containing both pause and interrupt control](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/include/private/cpu/x86_64/cpu.h#L47-L54) must not automatically authorize every operation it declares.

## Checking effects

An assertion can apply to one routine, an entry point, a named interface, a component or a whole program unit. Check the scope the author named. For example, a filesystem service can allocate while preparing a transaction and require the final commit routine to work entirely with resources already secured.

```text
assert Monitor.Panic never allocates
assert Interrupt.Handlers never blocks
assert Filesystem.Transaction.Commit never pageable
```

### Initial vocabulary

| Effect | What the analysis tracks |
| --- | --- |
| `ALLOCATES` | Acquiring fresh storage, including a pool slot or a range from an arena. Using previously owned capacity is allowed under `never allocates`. Ordinary automatic storage has a separate stack proof. |
| `BLOCKS` | A possible suspension of the caller awaiting progress, including a synchronous wait. Preemption alone does not count. |
| `POLLS` | Repeatedly checking an external condition while executing. Even a bounded poll can consume considerable processor time. |
| `PAGEABLE` | Access that can require a page to be brought into memory to complete the operation. |
| `IPC` | Communication with another process. |
| `DEVICE_IO` | Hardware I/O. |
| `FIRMWARE` | Invocation of a firmware service. |
| `TERMINATES` | Possible termination of the current execution context. A possible termination by itself cannot establish a guaranteed nonreturning transfer. |

Define primitive operations and externally supplied contracts explicitly. Let projects add effects with defined meanings and identify the operations that introduce them. Infer what the tools can from source, generated code, assembly and selected dependencies. Propagate possible effects through the applicable calls. Retain enough information to explain a violation or identify what the checker could not establish.

**Unknown stays unknown.** A required assertion must fail when the checker lacks sufficient evidence. Distinguish a path to a forbidden effect from an unresolved path. For example, adding a log message could cause this editor diagnostic.

```text
Interrupt handler may allocate memory
  keyboard_interrupt → log_event → format_message → allocate_string → malloc
  Required by Interrupt.Handlers never allocates
  Declaration in HAL.BUILD, line 38
```

An unknown indirect target in `format_message` would instead explain a missing proof. Neither case permits publication of an image requiring that guarantee.

### Where an obligation ends

Include every possible synchronous callback and re-entry. A notification covers the work of preparing and delivering it. A driver scheduled independently after the wakeup begins its own analysis. A callback executed inline before the notifier returns still belongs to the notifier’s path.

A declared, verified terminal transfer can lead to panic, halt, reset or the monitor’s [destructive `go`](07-microkernel-and-hal.md#placing-and-starting-a-replacement). Check the outgoing path through the transfer itself. Check an in-system destination against its own requirements. The operator owns raw code after `go`. A returning failure handler or an unknown jump cannot end the caller’s obligations. Continue to account for any overlapping live stack frames under [09 N3](09-native-tools.md#required-stack-bounds).

For [restricted builds](06-base-languages.md#c6--recursion-and-assembly), include all synchronous re-entry in the recursion check. A separately triggered hardware interrupt can run the same helper again under a verified [nesting bound](09-native-tools.md#interrupts-and-stack-switches). This distinction concerns control flow and live stacks. It grants no exception to an effect assertion.

**Two useful distinctions.** Reserving a slot and pages in [`buffer_create`](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/monitor/buffers/buffers.c#L107-L137) counts as allocation even though the pool already exists. [`buffer_append`](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/monitor/buffers/buffers.c#L253-L263) uses capacity the writer owns. A requirement to recover even if allocation fails is weaker than a ban on attempting allocation.

On Q35, [interrupt route verification](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/board/q35/interrupt/apic.c#L86-L115) can enter [`stop`](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/board/q35/console/serial.c#L41-L60) on failure. Its [UART output](https://github.com/Mega-DOS/Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/hal/include/private/q35/uart_io.h#L97-L118) can poll up to a million times **per byte**. Proving that a path never suspends establishes neither a limit on polling nor a bound on total latency. Keep timing and progress claims separate. These examples identify source paths. The current build has no general effect checker.

## Explaining a build

Use a shared analysis component callable independently and by the compiler, assembler, linker, build driver and editor. Support plain text explanations with bounded workspace. Offer machine-readable evidence separately from the executable as a standard build product. Keep the essential checks reproducible in the base tools when the editor, tracing service and graphical documentation tools are absent.

| Question | Evidence to show |
| --- | --- |
| What may this component use and why? | The applicable declaration, exceptions, author’s rationale and retirement condition when present. |
| What did the source use? | References with locations, including headers, macros, types, constants and inline operations. |
| What did the tools generate? | Emitted instructions, helpers, symbol references and object records. |
| What shipped? | Selected objects, archive members and providers in the link map for the precise output revision. |
| What could execute? | Possible calls and effects with the supporting path or first gap in coverage. |
| What executed? | Runtime observations for the identified run, when available from the optional Monitor job. |

Keep these answers distinct. A permission unused in one build might be needed on another port. An observed run can miss an error path. Produce dependency diagrams, interface inventories, unused-permission reports, portability reports and explanations of violations from the evidence.

Bind each report to its exact input revisions, configuration, target, tools and output revision when one exists. Preserve historical inspection. Identify stale or unavailable evidence explicitly. Follow [09 N3](09-native-tools.md#source-checks-and-publication) when a saved input changes during a build. A report on an unsaved edit cannot describe the running kernel.

**Progressive extensions.** An editor may continuously check drafts, reuse still-valid facts and invalidate affected conclusions as dependencies change. Show the path from a distant caller to the edited operation and the declaration that would fail. The final build remains authoritative. A hypothetical configuration change can report affected components, missing providers, violated constraints and required rebuilds without committing the change. Rich diagrams, comparisons, runtime overlays and browsing reports through [filesystem access methods](08-disk-and-recovery.md#d5--virtual-streams-and-directory-views) can arrive independently.

## Acceptance cases

| Case | Exercise | Required observation |
| --- | --- | --- |
| 14-A | Move the stream provider. Call `buffer_drop` through a hand-written declaration, then hide the use in a macro. | Moving the provider preserves a valid client. Both unauthorized uses identify the consumer, provider and violated boundary. |
| 14-B | Declare a reciprocal HAL notification and kernel configuration interface. Add a recursive callback to a restricted image. | The declared relationship can pass. The execution cycle fails independently. |
| 14-C | Replace an append to a reserved buffer with a fresh arena reservation. Then supply an unresolved indirect target. | The first failure names the allocation path. The second reports incomplete evidence. |
| 14-D | Wake a worker that allocates. Repeat with synchronous execution of the same routine. | The worker has a separate obligation only in the first run. The second violates an allocation-free caller’s assertion. |
| 14-E | Reach a separately checked terminal diagnostic path, then substitute a returning handler. | The returning version cannot cut the analysis short. Polling, blocking and elapsed time remain distinct. |
| 14-F | Edit a provider while inspecting an older executable. Compare a hypothetical build without the Monitor adapter with the original build. | Identify each revision and remaining dependencies. Neither the edit nor the hypothetical build replaces the published result. |
| 14-G | Remove editor, viewer, trace service and optional analysis caches. Repeat a system build with a known violation. | The base tools still reject the build and explain the violation in text. |

The separate effects review, Q116–Q122, remains open. The later binary-profile decisions with the same numbers in [Design #23](https://github.com/Mega-DOS/Design/issues/23) do not settle it.
