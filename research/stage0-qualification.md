# Stage 0 qualification for the workstation preview

*Co-authored by Mega-DOS contributors and OpenAI Codex.*

30 December 2026. This is the QEMU 10 control for the [first workstation](../docs/first-run-review.md#from-tools-to-a-workstation).
It covers the protected AMD64 monitor, the AArch64 boot checkpoint and two
separate compiler experiments. The monitor still loses its buffers at reset.

## Reproduce the runs

Use clean sibling checkouts. Keep the code that writes the seed images
separate from the code that observes the running guest.

| Directory | Revision | Job |
| --- | --- | --- |
| `Core-cc65` | `ac82d547e7a8ab3bd1ab0c38ef29e6761cb0c3ab` | Write the seed images. |
| `Buildchain-reviewed` | `9ab82c03c4db6270562156b416c1a30329f31939` | Supply the reviewed Stage 0 tools and original sources. |
| `Core` | `bd36c4f64fa2a5ed50a195310de21cde2b74a8d6` | Build, boot and observe the guests. |
| `Buildchain` | `e3ce393c7bc361852617293f89b634a76236a5fe` | Check host capacity and build the new compiler in the guest. |

Start with the [Core host setup](https://github.com/Mega-DOS/Core/blob/691bbfd99ca44ede63d65708ba92540a13c988c6/docs/test/toolchain.md#run-the-qualification).
We used arm64 macOS, Apple Clang 21.0.0, Zig 0.14.1 with LLD 19.1.7
and UTM 5.0.9 with QEMU 10.0.12. Put Zig on PATH. From the parent
directory, run each command to completion and keep each evidence directory.

```sh
make -C Buildchain-reviewed stream-compiler assembler linker MD_CORE=../Core-cc65
make -C Buildchain test-host MD_CORE=../Core-cc65
make -C Core test-apic
make -C Core regression
make -C Core regression REGRESSION_ARGS="--arm-first --utm-first"
make -C Core toolchain BUILDCHAIN=../Buildchain-reviewed
make -C Core toolchain-capacity BUILDCHAIN=../Buildchain-reviewed
make -C Buildchain compiler-q35 CORE=../Core STAGE0=../Buildchain-reviewed
```

The two regression commands test Core alone. Keep the two complete runs
together. If one fails, save the first failure, investigate it and start
a new pair. Compare the revision, emulator, firmware, EFI and disk hashes
in the reports. The reference OVMF uses raw variables and the UTM pair
uses qcow2 variables. Both launch the same Q35 image.

## Boot and handoff

On the starting Core revision `691bbfd`, `moved-3-4` reached the raw
jump after driver teardown and disk reads. Instead of the scratch program's
`!` character, COM1 started with a carriage return and recorded
`STOP  GO pending interrupt`. That image did not report the vector.

The candidate integrates the [Core #64 diagnostics](https://github.com/Mega-DOS/Core/issues/64#issuecomment-8196319318).
After masking inputs and disarming the timer, the HAL checks delivery at
the I/O APIC before reading the local in-service and pending bits. An
unresolved delivery or vector still stops the machine. The host still
requires the exact first payload bytes and a halt at the expected address.

Both full runs passed from start to finish on the same clean candidate.
The host checks ran at the beginning of each pass.

| Guest order | Reference Q35 | UTM Q35 | ArmVirt |
| --- | --- | --- | --- |
| Reference, UTM, Arm | 54/54 | 54/54 | Two checkpoints and one refusal |
| Arm, UTM, reference | 54/54 | 54/54 | Two checkpoints and one refusal |

The corresponding image and firmware hashes matched across orders. Each
Q35 suite checked serial and VGA operation, protected execution, BREAK
and resume, independent reads and retirement of the driver and device
mappings. Changing the disk GUID or partition entry checksum caused a
refusal with no writes or discards. Keep these disks read-only when a
separate writable workspace arrives. ArmVirt reached its post-UEFI marker
twice per run and rejected the invalid handoff. Protected execution on
AArch64 remains ahead.

We also ran each of the four moved NVMe and VGA layouts five times per
firmware pair, including BREAK, driver retirement, four reads and `go`.
All 40 passed. Standalone `go` and `billy-auto` each passed ten times
per pair, another 40 handoffs. The host APIC tests injected busy and idle
controller states. None of the 80 boots reproduced the stop.
**Keep [Core #64](https://github.com/Mega-DOS/Core/issues/64) open.**
The next stop needs its complete delivery, ISR, IRR, route and timer
record. There is no basis yet to attribute it to a particular interrupt.

Q35 used one Nehalem CPU, TCG and 128 MiB of RAM on `pc-q35-10.0`.
The candidate EFI SHA-256 was
`5bade0210810f5afc20067a0a98447d04a13d9039eb3b58f790c72bade0f9b40`.
The primary disk SHA-256 was
`fdff32a76a0e3b61ec791cd71e68242bbf2f5e3803b439f94c1a75c32329c0a3`.

## Capacity and replacement

[Common checks](https://github.com/Mega-DOS/.github/blob/670218ec62664e08bc2e80e16cd52c7988dcc6ff/tools/check.rb)
inspect repository files. The separate Host tools workflow invokes
`make test-host`. The target passed 96 tests on macOS and again on
x86-64 Linux with Clang and LLD 23.1.8. Each invocation ran the 12
capacity tests once. The hosted Ubuntu job with Clang and LLD 18 still
needs its first run.

For [Design #45](https://github.com/Mega-DOS/Design/issues/45#issuecomment-8208652611),
compare the two experiments below with the stock compiler. Each row
charges the source and the resulting assembly against 507,904 bytes.
The replacement must leave at least 24,576 bytes free.

| CC input | Source bytes | Assembly bytes | Free bytes | Margin over reserve |
| --- | ---: | ---: | ---: | ---: |
| Stock | 64,925 | 407,357 | 35,622 | 11,046 |
| Leading spaces on Q35 | 73,728 | 407,357 | 26,819 | 2,243 |
| 69 extra assignments on the host | 65,515 | 417,896 | 24,493 | −83 |

The dense variant translates. The host reserve check rejects it.
`experiments/ccstream/test_capacity.py` also checks equal-length padding,
the last fitting byte and the first refusal for each workspace and output,
and both sides of the measured table limits. The bootstrap language is
unchanged.

`toolchain-capacity` validates the original sources before padding CC,
AS and LD in memory to 73,728, 32,769 and 16,385 bytes. Both stock and
padded trials used three fresh boots. Each ran ten independent probes
with the replacements and repeated 39 identical products on boots 2 and
3. Comparing the two trials byte for byte gave **147 matching files**.
Boot 1 contributed 23 builds and each later boot contributed 13, with
assembly, object and executable for each build. Seed probes run only
on boot 1. The host still carries the complete replacements across reset.

| Guest observation | Boot 1 | Boots 2 and 3, each | New compiler trial |
| --- | ---: | ---: | ---: |
| Peak owned pool frames | 247 | 203 | 247 |
| Peak monitor buffer allocation in bytes | 888,832 | 925,696 | 671,744 |
| Highest sampled Stage 0 CC stack use in bytes | 1,176 | Unmeasured | 1,064 |

These runs reserve 16 KiB stacks for the replacement executables.
Zero samples give no dynamic bound. The new compiler trial's sample
comes from the seed that built it. The new compiler's own dynamic stack
use remains unknown. All three trials restored the initial free frame
count, zero owned frames and zero stack charge after each recorded
command and abort. They ended with the original empty buffer inventory.
The monitor refused to save or reuse incomplete Stage 0 products.
Retrying from the preserved input produced the expected bytes.

## What remains in Buildchain #21

Keep [the first compiler issue](https://github.com/Mega-DOS/Buildchain/issues/21)
open. Stage 0 built the new compiler in Q35 from 18,169 source bytes.
The build used 129,579 bytes of the Stage 0 CC arena and produced a
22,528-byte executable.

We removed Stage 0 CC before the new compiler translated 83 programs.
The seed AS and LD assembled and linked them. The host checked the
independent type table against Clang. The guest executed all 81 ordered
type pairs, the high-bit and narrowing test returning 511,255 and the
wider result returning 4,294,967,297.

| Acceptance area | Evidence and remaining work |
| --- | --- |
| Input and diagnostics | Tests check the first physical byte offset for malformed input, long identifiers, overflow, nesting and failed reads. Broader token and type capacity tests remain open. |
| Types and expressions | Nine integer types participate in the addition matrix. Object pointers, shifts, division and remainder, comparisons, bitwise and logical operations and assignment remain open. |
| Lowering | The compiler reuses bounded IR per function and records frame sizes, calls, helpers and ABI classes. The current function body consists of one return statement. General statements and wider call signatures remain open. |
| Failure and recovery | The host checks IR and assembly exhaustion. The guest interrupts a compilation, omits the diagnostic grant, shortens output and diagnostics, checks AS refusal and retries. Keep the same checks as the language grows. |

New language work belongs in `Buildchain/compiler`. Keep Stage 0 changes
to demonstrated bootstrap needs and corrections. The next platform
comparison can use these results as its QEMU 10 control.
