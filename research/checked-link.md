# How much program fits in a 16 MiB proof workspace?

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

**One host link reached 86,016 routines and 688,128 direct calls.** Clang assembled 42 AMD64 COFF objects. LLD linked them into a 3,613,184-byte PE32+ image. The [C experiment](../scripts/measure-graph.c) read the linked instructions and filled a 16 MiB workspace exactly. The next edge would cost 16 bytes more.

This tests the [workstation budget](workstation-memory.md#inside-the-build-job) for **one restricted program unit**. The 16 MiB covers one graph, the traversal, stack and effect results, and buffered I/O. Host assembly, linking, fixture generation and the tool's own execution stack are outside it. The native linker, the other 32 MiB of its proposed build job and a complete [N3 proof](../docs/specs/09-native-tools.md#n3--what-must-pass-before-publication) remain unqualified.

## What determines capacity?

Count an edge for **each possible target of each synchronous call site**, including repeated calls to the same routine. Include callbacks, helpers, assembly and implicit cleanup. Count the source calls needed to reject erased cycles before optimization and the emitted calls needed for stack bounds separately. The model assumes the larger graph can use the whole arena in its own pass.

| Storage | Bytes | Contents |
| --- | ---: | --- |
| Fixed | 262,144 | Two 128 KiB stream buffers |
| Per routine | 56 | Own and cumulative stack bounds, local and propagated effect masks, edge range, traversal state, limiting edge, object and symbol IDs |
| Per routine | 8 | One explicit traversal slot, even on the deepest possible path |
| Per edge | 16 | Target, call site, object and origin indexes |

The two 64-bit masks allow 63 effect flags and an unknown bit. The probe uses small integer IDs. Source text, names, detailed mappings and build records must be available by reference if needed. For a violation the checker follows the limiting edge or rescans children carrying the forbidden effect. It prints the path as it goes.

For `N` routines and `E` edges, require `262144 + 64 × N + 16 × E ≤ 16777216`. At exactly eight edges per routine that is 192 bytes each after buffering. Holding two equally sized, independent graphs simultaneously with shared buffers would halve the capacity to 43,008 routines.

| Average edges per routine | Routines that fit | Edges | Bytes left |
| ---: | ---: | ---: | ---: |
| 1 | 206,438 | 206,438 | 32 |
| 2 | 172,032 | 344,064 | 0 |
| 4 | 129,024 | 516,096 | 0 |
| **8** | **86,016** | **688,128** | **0** |
| 16 | 51,609 | 825,744 | 192 |
| 32 | 28,672 | 917,504 | 0 |
| 64 | 15,179 | 971,456 | 320 |

The checker traversed every row as an acyclic synthetic graph and refused the next routine at the same density. Only the eight-edge row also went through the host linker. Executable size varies independently. For example, averaging 256 bytes of instructions per routine would give 21 MiB of text at the same eight-edge limit. Large constant tables can add bytes without adding calls.

**The first likely pressure point is indirect dispatch.** At 65,536 routines and eight direct calls each, the original estimate takes 12.25 MiB including buffers. Keep seven direct calls and make the eighth a dispatch on average. Four possible targets take 15.25 MiB. The checker found a forbidden effect through the fourth target. Five targets would take 16.25 MiB and the layout was refused. The exact limit at this routine count is 770,048 edges. Try storing repeated, verified target sets once if real programs approach it. Never truncate a target list to make the graph fit.

## Is sharing target sets worth doing now?

**Keep the 16 MiB allowance and defer the representation choice to tool construction.** The [fixed method bindings](../docs/specs/06-base-languages.md#dynamic-dispatch-and-method-replacement) make reuse plausible. A selector alone cannot establish that two sends have identical possible destinations. Preserve each send's location and obligations, and check every permitted destination.

For a sizing estimate, keep the 65,536 sends above. Leave the other records and buffers at 11.25 MiB. Suppose each send uses a 16-byte reference with its own diagnostic information. Count a 16-byte header and the original 16 bytes per target once per distinct verified set. If eight sends share each set, the 65,536 references cost 1 MiB and there are 8,192 lists.

| Targets per send | Expanded graph | Eight sends per set | Saving |
| ---: | ---: | ---: | ---: |
| 4 | 15.25 MiB | 12.875 MiB | 2.375 MiB |
| 5 | 16.25 MiB | 13 MiB | 3.25 MiB |
| 16 | 27.25 MiB | 14.375 MiB | 12.875 MiB |

These are hypothetical storage costs before any temporary index needed to find matches. With five targets and only two sends per set, savings fall to 1 MiB. Unique sets would cost an extra 2 MiB if forced through this representation. The host fixture establishes no reuse rate for Objective-C. When the first restricted service links, count sends, expanded edges, distinct verified sets and peak workspace per pass. Revisit sharing if repeated lists put the budget under pressure.

## What actually ran

**Linked fixture.** Each object supplies 2,048 routines. The first half of the routines save one register, call 16 later routines, restore the register and return. The other half return immediately. The checker decodes this exact instruction subset, compares every relative destination to the intended callee, and rejects a one-byte displacement change. No generated program is executed.

The longest path has 16 nested calls. Each adds eight saved bytes and eight return-address bytes. Starting at `f0` with the caller's entry cost excluded, the checker accepted 256 bytes and rejected 255. A synthetic `ALLOCATES` annotation on leaf `f86015` caused a separate failure with a path from the entry. The annotation is supplied to the checker. It does not describe an actual allocation in the fixture.

**Depth and failure.** A separate chain kept all 206,438 traversal slots active. Its calculated guest stack of 3,303,000 bytes exceeded a 16 KiB budget. Other runs rejected a cycle, missing target, unknown effect and arithmetic overflow. The model handles acyclic same-stack calls. It does not prove target-set completeness, cross-stack re-entry, interrupt nesting, terminal handoff, evidence provenance or propagation through legal recursive user programs. [06 C6](../docs/specs/06-base-languages.md#c6--recursion-and-assembly) and [14](../docs/specs/14-architecture-and-effects.md#checking-effects) define the wider requirements.

**Real source comparison.** Instrumenting the [MD-Core build at d3f615d](https://github.com/Mega-DOS/MD-Core/blob/d3f615db45204d9ce532de24ea6b294a55e331d7/tools/build/build.py#L73-L117) reproduced the Q35 EFI image from the [reference run](https://github.com/Mega-DOS/MD-Core/issues/57#issuecomment-8112508799). Count repeated direct sites before the existing checker merges caller–target pairs. Include its four manual EFI assembly edges. The driver is linked separately. The last column applies the proposed layout to the counts, without measuring the existing Python checker's memory.

| MD-Core graph | Routine names | Distinct pairs | Sites | Modeled bytes with buffers |
| --- | ---: | ---: | ---: | ---: |
| EFI before optimization | 379 | 816 | 1,475 | 310,000 |
| EFI final | 234 | 472 | 843 | 290,608 |
| NVMe before optimization | 18 | 25 | 46 | 264,032 |
| NVMe final | 9 | 13 | 22 | 263,072 |

These counts follow the existing name-based checker. Reconcile local symbols per object and measure retained source records, dispatch sets and the cost of replaying evidence on real restricted builds before fixing the layout.

## Reproduce

Run the [host probe](../scripts/probe-graph.py) with Python 3, a C23 host compiler, Clang and `lld-link` or Zig. The command uses a private temporary directory. The optional second run also needs a prepared sibling MD-Core checkout with its Q35 build directory. It suppresses publication of the rebuilt monitor.

```sh
python3 -B scripts/probe-graph.py
python3 -B scripts/probe-graph.py --core ../MD-Core
```

Measured with Apple Clang 21.0.0 and Zig 0.14.1's LLD. The synthetic image SHA-256 was `b637d549ad7f7896d94a2956398b8871a23957ad7dd010d8c0f7b317e96fd458`. The 82,432-byte monitor SHA-256 was `6c547b8dbbfcd08e3d429bcb0af6015d3e81e01dcd4746920b4314e1a2ab187d`.
