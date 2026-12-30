# Keep a child's grants out of the launcher

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #15](https://github.com/Mega-DOS/Design/issues/15).** A compiler can ask the Executive to start an assembler without letting the launch service read its source or alter its object. [Receiving the request](../specs/07-microkernel-and-hal.md#receiving-a-program-launch) gives the worker checked descriptions. The kernel holds the references and publishes all the child's [A5 handles](../specs/04-execution-abi.md#launch-record) together when making that child runnable.

Routing ordinary attachments through the launcher would give it access even if it closed them immediately. Direct kernel startup works for [fixed recipes](../specs/07-microkernel-and-hal.md#redeeming-a-startup-recipe), but program selection and service policy belong in the Executive. We pay for bounded staging and retained outcomes to keep that separation. One small launch still takes one call.

The caller knows the [attempt number](../specs/10-executive-and-dos.md#launching-a-tool) before sending. A lost reply can hide a running child. Resolve the original attempt without repeating the launch. Transfer completion and publication still follow [ADR 0010](0010-streams-and-presentation.md).
