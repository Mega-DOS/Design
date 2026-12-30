# Keep reply tokens separate from grant handles

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**Decision for [Design #14](https://github.com/Mega-DOS/Design/issues/14).** A service can receive millions of calls while holding the same few grants. At an illustrative 10,000 deliveries per second a fresh 32-bit number per reply would exhaust all 4,294,967,295 nonzero values in about 4.97 days. Reusing one value per worker would let a late reply answer the next call.

Keep [A5 grant handles and A6 reply tokens](../specs/04-execution-abi.md#numbering-grants-and-replies) in disjoint increasing ranges. A single-use token belongs to one worker and delivery. This preserves compact launch and attachment records while moving the cost of routine replies to the receive and reply operations. Grant transfers still consume finite handle numbers. Reserve capacity before admission, spend numbers on exposure and [drain before losing control](../specs/07-microkernel-and-hal.md#draining-a-service). Only a separately authorized fresh process can begin new sequences.

A retired number needs no history for lookup. A delegated open can still depend on the limits of an exited sender. Keep and [charge those links](../specs/01-jobs-and-memory.md#revocation-ancestry) separately until the last dependent use ends. This costs space even with few live handles, but keeps cancellation effective across process exit.
