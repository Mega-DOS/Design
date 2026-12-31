# Prefer progressive extension

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Accepted.** A developer who installs a more capable compiler should still be able to rebuild DOS on the small machine. Prefer **progressive extension**. Keep a useful foundation that can be built and operated independently. Add capabilities through its interfaces and keep using the working implementation wherever practical.

## Start with a narrow policy

Prefer the simplest mechanism that serves the known uses. Express differences through the rights, data and limits it already checks. Avoid a special implementation for one program when the ordinary mechanism can do the work safely.

- The [workspace client](../specs/07-microkernel-and-hal.md#the-workspace-client) uses the same file operations and counted transfers for RAM and disk. Only the disk provider needs durable publication and recovery. A grant to save a file gives no power to select a toolset.
- The [optional Stage 0 pager](../specs/02-reference-machine.md#when-the-tools-exceed-ram) uses ordinary mapping properties and resident limits. Initially only private, unpinned working data is eligible. A later policy can admit more mappings without teaching the pager to recognize a compiler or building a second pager.

## The removal test

Name the task the foundation promises. Remove the extension, including its build tools, generated files, libraries and running services. Can the user still complete that task? Put the extension back and check the same task again. Identify who pays for the added work and which grants it needs.

- The [base compiler](../specs/09-native-tools.md#one-suite-two-builds) must still build itself and DOS. A single required table generator written in C++ would break that promise.
- The armed [machine monitor](../specs/07-microkernel-and-hal.md#the-monitor-job) must still diagnose failure to start the first process. A symbolic debugger can wait for scheduling.
- The [basic GUI](../future-goals.md#web-content-and-the-browser) must still open windows with the web engine removed. An application that needs web content can declare that dependency.

## Where to stop

Sharing an implementation costs something if the smaller build has to carry an unused abstraction, a larger working set or extra authority. Measure that cost. A different algorithm or a separate process can be the simpler choice. Preserve the agreed behavior at the boundary and explain which constraint warranted the split.

Add an extension point when there is a concrete second use. A function, a separately built tool or a service can each suffice. The component determines which is simplest.
