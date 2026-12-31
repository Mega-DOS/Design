# Give each live pipeline its own job

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #33](https://github.com/Mega-DOS/Design/issues/33).** A compiler can fill its pipe before the assembler even starts. Keep the [one-child commit](0018-launch-delivery.md) and [reserve the whole pipeline](../specs/10-executive-and-dos.md#starting-a-pipeline) before starting the first child. Put the stages in one job. Keep the coordinator, its backup supervisor and the publication owner outside that job.

A single commit for all stages would require a new launch operation and still leave failures after startup. Sharing the editor’s job would make whole-job cancellation too broad. A dedicated job costs admission space and a retained result, but lets us stop exactly this work even when a launch reply or the coordinator disappears. Closing a pipe alone cannot do that.

Reserve [a way to drain or fill each pipe](../specs/07-microkernel-and-hal.md#progress-on-a-live-pipe) even at saturation. Preserve [independent results](0010-streams-and-presentation.md). EOF can precede a failed producer’s exit. Only the publication owner can accept a checked draft.
