# Check and explain software architecture at build time

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** Make architectural checks a general facility of the development tools. Require them for the system builds that rely on these boundaries. Let other projects adopt them one component at a time. The project describes its components, interfaces and permitted dependencies in ordinary build files. Keep the language sources usable by a standard compiler under [06 C2](../specs/06-base-languages.md#c2--c23-by-default).

## Why check more than the include path?

The Stage 0 microkernel can append a byte to a stream the Monitor has reserved. It cannot discard the underlying buffer. A hand-written `extern` can make the forbidden operation visible to C. Conversely, an inline operation can disappear before a linker sees a symbol. [MD-Core’s link test](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/test/host/test_linkage.py#L74-L85) exercises the first case. We need evidence from more than one stage.

## What belongs in the project?

Name the interface a consumer may use. Leave the provider free to move implementations between files. Keep other names private by default and support narrower permissions. Check source dependencies, emitted operations and actual link inputs. A project can also forbid reaching a behavior through any permitted chain of calls under [ADR 0016](0016-effect-system.md).

Record why an exception exists and what will retire it. Have one analysis component explain both successful and rejected dependencies, including the applicable declaration, source locations and build identity. Use the same checks in standalone tools, builds and the editor. [Spec 14](../specs/14-architecture-and-effects.md) gives a worked example.

## Consequences

Developers maintain declarations alongside the code and pay for collecting evidence. The tools can use that evidence to generate current documentation, spot unused permissions and compare configurations. Keep the basic checker and text reports independently usable under [ADR 0012](0012-progressive-extension.md). An editor, diagram renderer or tracing service can be absent during a self-build.

**Test.** Move the implementation of the two stream operations to another file without changing their declared interface. The client still builds. Have the same client name a private operation directly and through a macro. Both attempts fail with a path to the offending use. A build declaration gives the running program no additional grants.
