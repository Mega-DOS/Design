# Keep privileged C small and admit Objective-C23 in the Executive

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

The HAL and microkernel use restricted C23 and the assembly required by the machine. Keep macros simple and prohibit recursion. Executive services may use full C23 and Objective-C23, our name for Objective-C with C23 as its base language. A service can express an [Executive interface](../specs/10-executive-and-dos.md#proposed-interface-contracts) as a local protocol while clients continue using ordinary grants and messages.

Use automatic reference counting (ARC) for local Objective-C instances in the Executive. The compiler handles strong ownership across replacement, returns and cleanup. This keeps error paths manageable without a tracing collector. Services must break ownership cycles and account for the work and storage of destruction. Releasing a local reference cannot authorize a save or revoke another holder’s grant.

## Consequences

This amends the Executive rules in [ADR 0003](0003-core-and-userland.md). Applying the kernel’s language restrictions to every service made the implementation language depend on membership in the Executive. Keep the requirement to prove stack bounds for privileged code and explicitly designated critical programs, including selected Executive services. A critical service must account for every possible method target and the runtime itself. Include implicit releases and destruction in the proof. Even an acyclic list can cause a recursive sequence of calls. [Experiments with ARC](../../research/objc-runtime.md#how-deep-can-destruction-go) illustrate two ways to keep that sequence iterative.

Software in the Executive remains part of the core. Keep dependencies small, control runtime changes to dispatch and charge the cost of every service to the workstation. Apply the [Stage 0 critical roster](../specs/06-base-languages.md#stage-0-critical-components) during bootstrap. The runtime implementation, system library, weak reference and autorelease support, and full Stage 1 service roster remain open.

[Stage 1](../specs/09-native-tools.md#when-a-service-needs-objective-c23) requires native Objective-C23 tools and runtime even if all required services use C23. Both offline generations must translate any required Objective-C23 service from its original source. A native translator to C23 is sufficient. The [read-only ZIP directory](../specs/10-executive-and-dos.md#a-read-only-zip-directory) lets us compare local ownership and dispatch against C23 before choosing a language for a resident service.
