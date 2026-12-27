# Infer and verify the effects of software

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted through Q115.** Check what an execution path may do. An interrupt handler can legitimately use a formatter under [ADR 0015](0015-architecture-aware-development.md). If the formatter starts allocating on its error path, an allocation-free handler has a problem even when every signature, import and role is unchanged.

## Decision

Define standard effects and let projects define additional ones. Identify the primitive operations and external contracts explicitly. Infer effects through possible calls wherever the tools have evidence. Let a build impose assertions on routines, entry points, named interfaces, components and whole program units. A narrow operation may have stronger obligations than its surrounding service.

Include synchronous callbacks and possible re-entry. A notification covers the work of delivering it. An independently scheduled worker has its own obligations. A verified terminal transfer can enter a separately checked failure path. An unknown target or a routine that might return cannot claim that exception.

An unknown effect stays unknown. Fail a required assertion when the tools cannot establish it. Show the developer either the path to a forbidden operation or the first gap in the evidence. [Spec 14](../specs/14-architecture-and-effects.md#checking-effects) sets out the vocabulary and tests.

## Consequences

The checker needs information beyond C types and symbol names. A pool reservation can consume capacity without calling a heap allocator. A device poll can keep a CPU busy without suspending a thread. Distinguish those behaviors and keep progress, stack bounds and hardware protection independently testable.

Share this analysis with the editor. It can warn a developer about distant callers while an edit is still a draft. The final build must establish the required assertions for the actual selected inputs. Missing editor services cannot weaken a required check.
