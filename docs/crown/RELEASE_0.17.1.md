# cgm-zig 0.17.1+cgm.9d2a2eb5e9

**Build on x86-64 Linux or an Intel Mac and inspect which modules contributed to the result.**
Both archives contain the same installed Zig library.
The compiler is built for the host that runs it.
Use [the downloads](../../README.md#get-the-toolchain) and [the build guide](BUILDING_0.17.1.md) to verify an archive or reproduce the work.

## Release identity

| Input | Identity |
| --- | --- |
| Upstream | [Zig 0.17.1](https://github.com/danielcamposramos/cgm-zig/commit/9867625457c36c916f0414c04d0c4758eecb1e04) |
| Integrated port | [c4d301be79](https://github.com/danielcamposramos/cgm-zig/commit/c4d301be79) |
| Compiler inputs | [9d2a2eb5e909f28c2500b14b901efb7ce46f71c5](https://github.com/danielcamposramos/cgm-zig/commit/9d2a2eb5e909f28c2500b14b901efb7ce46f71c5) |
| Source with release records | [0.17.1+cgm.9d2a2eb5e9](https://github.com/danielcamposramos/cgm-zig/tree/0.17.1%2Bcgm.9d2a2eb5e9) |
| Build settings | x86-64 baseline, safe optimization, static LLVM, logging and debug extensions enabled, stripped compiler executable |
| Linux host | Sparky Stereo OS 9 based on Debian 14, Ryzen 5 5600G, 6 physical cores and 12 logical CPUs |
| Intel Mac host | macOS 26.7.4 (25G429), Intel Core i5-1038NG7, 4 physical cores and 8 logical CPUs, SDK 26.5 |

The first ten characters of the compiler commit identify the toolchain.
The tag adds a cancellation check and the final qualification records.
The [release metadata](https://github.com/danielcamposramos/cgm-zig/releases/download/0.17.1%2Bcgm.9d2a2eb5e9/release.json) gives the exact source commit and the archive hashes.
Each host compared all 21,684 compiler inputs with the named commit before building.
The Linux compiler is a static musl executable.
The Intel Mac executable links to Apple libSystem and is unsigned and unnotarized.
Apple silicon is outside the tested host set.

| Host | Archive bytes | Archive SHA-256 | Executable SHA-256 |
| --- | ---: | --- | --- |
| x86_64-linux-musl | 61626992 | `e458ecc14359729d71f1bd52a73dcf1a590a375124fb0af473e68752898c76a9` | `dd3c3be44f8e79db63149843288cb04204c8842fa993fb45c4ae0a99b81639b2` |
| x86_64-macos | 64057876 | `9345f9e7685cd542d62beec03e127f8dbe9fdf42948e62bf8f66f686776bf1e5` | `7c94b5a2c4477110faa5e0b3506ddbabc4c5196c44795fbadf763e5ede0f8e03` |

Each archive holds 19,531 files including its own manifest.
The package check read all 19,530 listed files.
A separate source comparison checked all 19,517 installed library files against the upstream install filters.
The sorted library manifest SHA-256 on both hosts is `918073dfa3d4b92e974118a3a133960b9a3ee0cff1561b7791bca2cf791418e0`.
The standalone builds used Zig’s matching 0.17.1 native drivers and the static dependency prefixes described in the guide.
Before the final scheduler correction, we also rebuilt the earlier compiler `0.17.1+cgm.a58c906106` with CMake, Ninja and Debian’s LLVM 22.1.8, keeping debug symbols. The incremental rebuild took 39 min 33 s and peaked at 11,506,520 KiB by GNU time on a busy host. That build passed the same library check, 111 selected Zig tests, 42 renderer controls, 11 source-location checks, all 26 ID checks and the declaration and debug lookups. Those measurements belong to that diagnostic build. The Linux download uses the standalone build above.

## What came from upstream

We verified the source, bootstrap archive and two drivers against the [Zig release index](https://ziglang.org/download/index.json) and upstream signatures.
The source archive and import agreed on 21,962 regular files including paths, modes and bytes, with the upstream front page stored as `README.upstream.md`.
The port reconciled 20 merge conflicts.
Against that import, the compiler and build inputs changed in 63 files, with 9,425 added and 1,103 removed lines.
This is the net source difference including fixtures.
The [patch ledger](../../partner_tools/patches_ledger.py) derives 20 integrated changes to upstream code, including the port.
The measures have different denominators.

| Question | Resolution in the port |
| --- | --- |
| Which fixes could be retired? | Upstream already reports the file owned by two modules and shrinks the AstGen allocation before transferring ownership. We kept the regression tests and removed the overlapping repairs. |
| Where did the build controls go? | Upstream moved the build runner into Maker. The controls now live in [Maker](../../lib/compiler/Maker.zig), its graph, scanned configuration and compile step. The [compiler test runner](../../test/src/Runner.zig) also rejects an empty terminal error bundle when a required output check never ran. |
| Did upstream adopt the scheduler? | Worker budgets, independent partition selection and the optional ranked analysis index remain fork changes. Independent choice of workers and partitions is useful even with a single worker. |
| Did upstream solve the host issues? | The stock Intel Mac compiler linked the graph, but the loader rejected its segment order. Debian’s forwarding headers still hid the target include directory on our host. The fork handles both cases. |
| What happened to the earlier branches? | The module ledger, renderer and graph work entered the integrated line. Two earlier checker implementations overlapped the reviewed C9 work. The [first](https://github.com/danielcamposramos/cgm-zig/commit/81be220b88) and [second](https://github.com/danielcamposramos/cgm-zig/commit/49e1a4a406) history merges preserve them for inspection. The active checker follows [the reviewed packet](C9_P2_PACKET_2026-09-12.md). |

The [migration notes](https://ziglang.org/download/0.17.0/release-notes.html) and [language reference](https://ziglang.org/documentation/0.17.1/) apply to projects using the fork.
Review build APIs, package requirements and translation of C headers.
A project that compiled under 0.16 can need source changes.
The historical [0.16 record](https://github.com/danielcamposramos/cgm-zig/blob/dc0724f71267e07b8b59e88496d2896cad7d7d87/README.md) keeps its original scope.

## Worker limits and compact identifiers

A worker runs tasks.
A partition owns some interned values.
The number of values the busiest partition can hold should stay stable as a user adds workers.
The [thread plan](../../src/ThreadPlan.zig) keeps the budgets separate and reports their origin.
The [three-worker example](BUILDING_0.17.1.md#isolating-the-worker-reservation) shows how the two hosts choose different partition counts. It also identifies a transition comment that still describes the earlier equal-count design.
Nested compilations give the coordinator and linker IDs inside the pool that will actually consume them.
This resolved a cold runtime build that stalled under a restricted partition count on the Intel Mac.

Two 32-bit fields can occupy a 64-bit word.
Each field still needs an owner for its bit budget.
The AIR representation reserves one of its bits to distinguish a value from an instruction.
A compile-time unit ID has all 32 bits.
With eight partitions the respective maximum local indices are 268,435,455 and 536,870,911.
The old reader silently decoded the second type’s valid local index 268,435,456 as zero.
Each reader now uses the width of its own encoding.

The [boundary checks](../../partner_tools/index_boundary.py) exercise the actual encoder, decoder, capture, tag, sentinel and packed pair without allocating hundreds of millions of entries.
The 10 interned-index cases and 16 compile-time ID cases all produced the expected results across both versions.
The upstream checks confirmed the old truncation. The fork checks confirmed a round trip at the valid boundary and a diagnostic at the first out-of-range index.
This preserves compact internal representations.
It makes no promise about a future on-disk format or a 64-bit index ABI.

### Counting a reserved worker once

With `-j3`, the threaded driver has one coordinator and two pool slots.
It reserves one slot for concurrent work such as linking. A timing anomaly on the Intel Mac led us to test which thread actually did the work.

In the [earlier build](https://github.com/danielcamposramos/cgm-zig/commit/a58c906106610590fd047aa3dca1cb363b300fee) a running concurrent job consumed one slot and left the full reservation in force.
The four combinations of future and group dispatch all ran a second, ordinary job on the caller with a worker still free.
In the corrected library all four used the free worker. Reversing the order still left room for a late concurrent job.

The pool counts admitted concurrent jobs under the same lock as all admitted work.
The remaining reservation is `max(0, reserve − concurrent jobs)`.
A dispatch function returns its admission class when the job finishes.
Completion can update the count even if the job has already freed its own storage.
Each pool gains one counter. Each queue node keeps its previous size and alignment.

The [two-worker fixture](../../partner_tools/fixtures/threaded_reserve.zig) covers 24 admission cases with a held job and thread identities.
Four additional cases fill both slots, reject an extra submission of each kind, shrink the limit and cancel both jobs.
Each package passed all 28 cases in 16 runs in Debug and 16 in Safe.
The earlier build failed both the claim test and the two-worker precondition for cancellation. It passed the reverse order and the zero and saturation checks. A separate test in [Io.Threaded](../../lib/std/Io/Threaded.zig) checks 4,455 limit, reservation and occupancy combinations, a maximum-size reservation and the node layout.
These checks establish which work the pool admits. Elapsed time also depends on the rest of the compiler and the host.

## One response file on both hosts

[Graph replay](../../partner_tools/graph_replay.py) generates a tree with fanout six and depth four.
Its 1,555 nodes include 1,296 leaves.
One shared module brings the total to 1,556.
All leaves read the shared input.
The sum changes by `1296 × (19 − 3) = 20736`.
A missing edge must fail at the correct leaf, and a valid import name pointing to the wrong module must fail graph validation.
Both release compilers checked 1,556/1,556 fixture modules and 2,850/2,850 edges.

The common `tree.args` SHA-256 was `dd762195dfec4797409058b0c608fb2df68732dde8a1c1fabb542cfb3ce41f21`.
The test uses three jobs and the self-hosted x86-64 backend.
All successful replays produced `1213678`, a named failure after cutting an edge, `1234414` after changing the value and `1213678` after restoration.

These preliminary observations include the fork at `0.17.1+cgm.a58c906106`, before the worker fix. The final packages repeated the correctness checks. The separate Mac comparison below measures the corrected compiler.

| Host and compiler | First compile | Full replay | Peak RSS reported by time | Outcome |
| --- | ---: | ---: | ---: | --- |
| Linux, earlier 0.16.0+cgm.0399d2b19b | 2.40 s | 8.67 s | 204,136 KiB | Passed |
| Linux, upstream 0.17.1 | 1.11 s | 4.49 s | 179,068 KiB | Passed the shared checks |
| Linux, earlier fork | 7.97 s | 21.61 s | 197,600 KiB | Passed |
| Intel Mac, upstream 0.17.1 | 13.19 s | Incomplete after 15.45 s | 286,494,720 bytes | Link succeeded. The loader rejected the order of `__CONST_ZIG` before the program ran. |
| Intel Mac, earlier fork | 5.11 s | 16.67 s | 164,585,472 bytes | Passed |

These are qualification runs on working machines under different loads.
The earlier Linux fork replay ran alongside a compiler bootstrap, other checks and a separate large link.
The upstream driver used `--stock`.
The fork’s final invocation also requested layered analysis and a module graph and the harness checked every edge.
GNU time reports KiB and the Mac utility reports bytes.
The elapsed values cover the whole Python replay including setup and the deliberately broken build.
No speedup or memory advantage follows from this comparison.

### Earlier Linux replays under load

Before the scheduler correction we repeated the comparison with `--stock` on all three compilers to omit the optional reports and the explicit ordering request.
We pinned each process to the same three distinct physical cores.
After one warm-up per compiler, we used every permutation of the three compilers once.
Each compiler ran first, second and third twice each.
Every trial used a fresh graph directory and shared cache locations.
All 18 measured replays verified the response digest, three results and the missing-edge failure.

| Linux compiler | Median wall s | Wall range s | Median CPU s | Median peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Earlier fork on 0.16.0 | 5.440 | 4.27–10.85 | 7.625 | 203,374 |
| Official Zig 0.17.1 download | 3.080 | 2.25–3.81 | 4.810 | 159,816 |
| Earlier fork `0.17.1+cgm.a58c906106` | 5.045 | 4.35–7.46 | 6.745 | 188,722 |

The one-minute load average just before each measured replay ranged from 23.18 to 30.95 across 12 logical CPUs.
The machine was busy, and pinning did not reserve those cores.
The figures describe a four-invocation replay under contention. We draw no performance ranking from them.
The [release data](https://github.com/danielcamposramos/cgm-zig/releases/download/0.17.1%2Bcgm.9d2a2eb5e9/release.json) include the individual observations.

### Intel Mac measurements

We also built the unmodified 0.17.1 compiler with the same native driver, x86-64 baseline, static LLVM prefix, safe optimization, stripping, logging and debug extensions as the fork.
All 21,667 source and build inputs of that control matched the upstream import.
The separate version string `0.17.1+control.safe` identifies this local comparison build.
It is outside the release packages.

For the first table we ran the [comparison tool](../../partner_tools/graph_compare.py) with the same graph and three jobs.
The first two sets compare three compilers.
Each compiler ran once for warm-up and six times for measurement, twice in each position.
Each round uses a new value for the shared input.
The timer covers one compiler invocation. It excludes program execution, input generation and a preliminary missing-edge test.
The executable modes still require the program to run successfully and print the expected integer.
The self-hosted row in this table has a single entry because the Intel Mac loader rejected the output of the official compiler.
The Mac ran on AC power with no competing compiler build. Background system services were active.

| Operation | Compiler | Median wall s | Wall range s | Median CPU s | Median peak MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| Compile without output | Official 0.17.1 | 1.071 | 0.893–1.231 | 1.110 | 87.7 |
| Compile without output | Upstream, matched settings | 1.294 | 1.123–1.418 | 1.335 | 107.9 |
| Compile without output | This release | 1.601 | 1.334–1.808 | 1.365 | 108.3 |
| LLVM executable | Official 0.17.1 | 3.695 | 3.558–3.905 | 3.595 | 216.6 |
| LLVM executable | Upstream, matched settings | 3.977 | 3.958–4.027 | 3.970 | 236.4 |
| LLVM executable | This release | 4.123 | 4.025–4.348 | 3.985 | 239.2 |
| Self-hosted executable | This release | 3.235 | 3.116–4.616 | 3.585 | 154.5 |

In this first comparison the official distribution used the least time and memory for the two operations that all three compilers completed.
With matched build settings the gap in CPU time on the LLVM executable was 0.015 seconds. Elapsed time differed by 0.146 seconds.
These are differences between medians. We did not time individual compiler phases here.

### Worker comparison on the Intel Mac

We also compared the earlier `0.17.1+cgm.a58c906106` build with this release directly. Both used the same native build settings and the same workload. The only change to compiler inputs between these revisions was in `lib/std/Io/Threaded.zig`. Each pair compiled an identical input and took turns going first. The table excludes the first warm-up. Each time is the median of six measurements. The last column counts paired inputs where the corrected build finished first by elapsed time.

| Work | Jobs | Earlier s | Corrected s | Earlier CPU s | Corrected CPU s | Lower elapsed time with fix |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Compile without output | 1 | 1.129 | 1.132 | 0.940 | 0.930 | 3/6 |
| Compile without output | 2 | 1.358 | 1.469 | 1.025 | 1.035 | 0/6 |
| Compile without output | 3 | 1.154 | 0.991 | 0.990 | 1.055 | 6/6 |
| Compile without output | 4 | 1.002 | 1.076 | 1.080 | 1.165 | 0/6 |
| LLVM executable | 3 | 3.973 | 4.002 | 3.845 | 3.835 | 2/6 |
| Self-hosted executable | 3 | 3.547 | 3.278 | 3.480 | 3.600 | 6/6 |

With three jobs the corrected compiler built the self-hosted executable in less time on all six inputs. Its median elapsed time fell from 3.547 to 3.278 seconds while median CPU time rose from 3.480 to 3.600 seconds.
The LLVM result was mixed. Even the two-job comparison, where the driver has only one pool slot, shows a difference in elapsed time.
Only the worker admission tests directly establish what the reservation change does.

### Same-round comparison at three worker settings

The size of the difference changed between the first two sets. We therefore repeated both operations with all four compilers in every round. We used three workers, four to match the physical core count and eight to match the logical CPU count. Each row covers 12 measured inputs per compiler after a warm-up. Each compiler ran in each position three times, and every ordered pair of compilers occurred three times in adjacent positions.

The times are medians in seconds. The final column counts rounds in which the corrected fork took less time than the previous fork on the same input.

| Work | Jobs | Official | Matched upstream | Previous fork | This release | Lower than previous |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Compile without output | 3 | 0.808 | 1.140 | 1.596 | 0.993 | 12/12 |
| Compile without output | 4 | 0.728 | 1.268 | 1.250 | 0.929 | 12/12 |
| Compile without output | 8 | 0.650 | 0.911 | 0.951 | 0.852 | 12/12 |
| LLVM executable | 3 | 3.656 | 4.174 | 4.265 | 4.078 | 8/12 |
| LLVM executable | 4 | 3.562 | 4.131 | 4.231 | 3.990 | 8/12 |
| LLVM executable | 8 | 3.477 | 3.929 | 3.959 | 3.891 | 9/12 |

Of the 72 measured rounds, this release finished sooner than the earlier fork in 61, the matched upstream build in 60 and the official download in 2.
The official binary had the lowest median elapsed time in all six rows.
The fork’s best median for each operation here was at eight jobs. The three-worker LLVM case took 4.078 seconds with 3.920 CPU seconds. The eight-worker case took 3.891 seconds with 4.175 CPU seconds.
A lower elapsed time can require more processor time.

At four jobs the earlier paired comparison favored the previous fork on all six compilations without output. The second comparison favored the corrected version on all twelve.
The relative order against matched upstream also changed between comparisons at three jobs.
During the four-compiler measurements the one-minute load average before each invocation ranged from 6.41 to 13.74 on eight logical CPUs. Seven power-management readings at the boundaries reported a CPU speed limit of 100 percent. These readings cannot exclude interference between samples.
The comparisons apply to this graph and these settings. They do not establish a general compiler speedup.

Compilation without output used `-fno-llvm -fno-emit-bin`. Each executable row includes code generation and linking. Timings from the single-compilation tables and the four-invocation replays have different scopes.
[Reproduction steps](BUILDING_0.17.1.md#compare-the-compilers) and [per-trial results](https://github.com/danielcamposramos/cgm-zig/releases/download/0.17.1%2Bcgm.9d2a2eb5e9/release.json) include the balancing procedure, binary identities, run order and load observations.

### Cross compilation and execution

| Compiler ran on | Executable ran on | Output | Executable SHA-256 |
| --- | --- | ---: | --- |
| Linux | Intel Mac | 1213678 | `6797d2d5bf3a0676ec71085dbb89e27d0fe4d900c4000cd182f4dce606b5813c` |
| Intel Mac | Linux | 1213678 | `680cc0e3334d2e5e328c28d70170aa75f19c43f79176d7c9a5a76dea8213ae3e` |

The cross builds used the restored fixture with `-mcpu baseline` and `-target x86_64-macos-none` or `-target x86_64-linux-musl`.
The receiving host verified the file digest before running the transferred program.
The native and cross-built ELF executables passed LLVM 22 verification of 1,560 debug units each.
The native and cross-built Mach-O bundles passed verification of 1,559 debug units each, with the UUID matching the executable in both cases.
Debug units include compiler inputs beyond the fixture’s module graph.
A separate mixed-declaration executable built on the Mac also ran on Linux, produced 28 and passed all three source lookups.

## What the tests cover

| Test | x86-64 Linux | Intel Mac |
| --- | --- | --- |
| Native Zig executable | Both backends, first and repeated run, printed 42 | Both backends, first and repeated run, printed 42 |
| Native C and C++ programs | Both printed 42 | Both printed 42 |
| [Report controls](../../partner_tools/report_controls.py) | 16/16 refusals, 3,550 analyses in four modules | 16/16 refusals, 3,155 analyses in four modules |
| [Maker scheduling](../../partner_tools/maker_controls.py) | 4/4 policies and 2/2 refusals | 4/4 policies and 2/2 refusals |
| [Nested runtime](../../partner_tools/nested_runtime.py) | 4/4 cold and warm pairs | 4/4 cold and warm pairs |
| [Declaration and import controls](../../partner_tools/c9_p2_controls.py) | 53/53 | 53/53 |
| [Constant signature comparisons](../../partner_tools/const_signature_oracle.py) | 5/5 | 5/5 |
| Selected runner, allocation, ready index, line map, intern and library tests | 1 + 2 + 7 + 6 + 15 + 81 = 112/112 | 1 + 2 + 7 + 6 + 15 + 80 = 111/111 |
| Named tests added under `src`, `lib`, `test` and `tools` | All 31 appeared in the test logs | All 30 applicable tests appeared. One header search check requires Linux. |
| [Worker admission](../../partner_tools/fixtures/threaded_reserve.zig) | 28 cases × 16 runs per mode | 28 cases × 16 runs per mode |
| [Renderer controls](../../partner_tools/machine_tree_controls.py) | 42/42 | 42/42 |
| Syntax check of the authored source, build inputs and two line modes | Each passed 1,079/1,079 | Each passed 1,079/1,079 |

On Linux, all 139 Python tests ran, including the two opt-in process observation controls. The verification harness passed 23/23 of its own checks. The ledger, oracle helpers and compiler-status tool passed 4/4, 4/4 and 2/2 respectively.
Both hosts repeated the full graph replay after installation. The two command names resolved the expected executable and the library under its installed prefix.

The two commands also ran the [Maker cache check](BUILDING_0.17.1.md#checking-the-build-runner-cache) from different directories on each host, with cache overrides unset.
On each host the second command used the same Maker file. The file’s inode, size, modification time and SHA-256 were unchanged. Both commands reported the same header locations.
This checks reuse of the build runner. An application’s compilation has its own inputs and cache decisions.

The rows overlap and should not be summed.
A declaration count depends on the target.
Each host’s timing report and module ledger agreed on its own count, and removing a dependency from a recorded graph was detected.
The scheduling checks distinguish an explicit setting from a derived default.
The Intel Mac chose four child workers under the exercised sharing policy and the Linux host chose six.
A diagnostic on the duplicate-file fixture identified `dupe.zig` and both import sites.
A deliberately reversed allocation transfer triggered leak diagnostics, and restoring the verified source cleared them.
The negative control ran on scratch inputs.

### Authored and generated source

The [renderer](../../tools/machine_tree.zig) compared 11,641,688 tokens without a mismatch on each host.
The two generated forms of the 66,102,536-byte Zig input set occupied 61,570,284 bytes with lines kept and 61,052,431 in compact form.
The compact check compared 1,251,654 line mappings with zero mismatches.
The check also covered 18,760 other input files.
An unchanged repeat rewrote zero files.
The [source-location checks](../../partner_tools/source_locations.py) passed 11/11 on Linux.
A changed mapping kind had silently moved a diagnostic from line 6, column 21 to line 2.
The compiler now reports the damaged map.
These are measurements of source inputs, independent of executable size or build duration.

## What a successful exit used to miss

### Apple loader and code generation

One failure masked the next.
Ordering the Mach-O segments allowed the loader to start.
An allocator then appeared 80 bytes off its required 128-byte alignment.
A thread-local descriptor lookup also overwrote a live destination in the x86-64 calling convention.
The allocator and both emission paths now read the same register declaration.
The native [order](../../partner_tools/fixtures/macho_order.zig), [alignment](../../partner_tools/fixtures/macho_data_alignment.zig) and [thread-local](../../partner_tools/fixtures/macho_tlv.zig) fixtures passed in Debug and Safe.

### Debug information in live executables

The earlier Intel-to-Linux graph returned the right number despite 135 incompatible abstract origins.
The [smaller fixture](../../partner_tools/fixtures/dwarf_declarations.zig) produced 156 such errors.
A captured source declaration may become a type in one use and a runtime variable in another.
The compiler now shares the declaration by its identity and debug tag.
It uses `DW_AT_specification` for the declaration relationship and retains `DW_AT_abstract_origin` for actual inlining.
See [DWARF 5, section 2.13](https://dwarfstd.org/doc/DWARF5.pdf#page=67).

The Mach-O debug bundle writer used to walk an empty relocation list.
It now works from the debug sections and references declared by the producer after layout.
The address range table is packed before the terminator.
In the [declaration test](../../partner_tools/dwarf_declarations.py), each host exercised Debug and Safe with section collection both enabled and disabled.
Every case produced 28 with 27 instances, 10 declarations and three correct source lookups.
Every deliberately redirected reference was detected.
The separate lookup matters because a structure check can succeed on a bundle with unusable source addresses.

The ELF linker also preserves frame relocations without keeping otherwise unreachable code alive.
A self-unwinding program reported `live` and `main` and printed `trace returned 42`.
GDB found both source lines.
The TLS checks cover adjacent words after 32-bit and 64-bit relocations.

### Discarded addresses and ELF input width

Zero can be a real code address.
Both ELF writers now use the all-ones marker in the sections that hold discarded code addresses, following the convention described in [DWARF issue 200609.1](https://dwarfstd.org/issues/200609.1.html).
Legacy range selectors keep their own meanings.
The original linker can check the target section’s executable flag.
Bundled LLD applies this policy by input section for `.debug_info` and `.debug_addr`.
Stripped and uncollected LLD links omit the extra options.

The [address test](../../partner_tools/dwarf_address.py) uses Clang 22 to produce DWARF 4 and 5 objects.
It checks live symbols, discarded symbols, individual function addresses and the full verifier output.
Forcing a zero marker reproduced overlapping ranges in all ten negative cases.

| ELF link path | Scope | Images verified with collection on and off |
| --- | --- | ---: |
| Bundled LLD | x86-64, i386, AArch64, ARM and RISC-V 64 | 20/20 |
| Original ELF linker | x86-64, AArch64 and RISC-V 64 | 12/12 |

The RISC-V input used `-mno-relax`.
The matrix verifies the selected ELF images without executing foreign binaries.
Architecture selection now comes from one mapping for the original linker’s relocation handlers.
An i386 object once succeeded with its exported function missing, because the reader assumed a 64-bit header.
The reader now respects the ELF class and byte order, widens symbol fields by name and preserves a single object when no relocation handler can combine inputs.
An independent C caller linked against each 32-bit x86 and ARM object and archive.
An unsupported merge, final executable or shared library on that path reports an error.
The ordinary LLD path still handles the final links.

### AArch64 experiments

A two-word integer argument can cross a field boundary or miss the last available register.
The experimental generator now derives register coverage from byte intervals, places a spilled pair together, and distinguishes field offsets from stack displacements.
A separate test exposed a conditional branch emitted in the wrong direction.
Packed aggregates reuse the shared lowering rules.
See the [Arm procedure call standard](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst#parameter-passing).

The [cross-language test](../../partner_tools/aarch64_abi.py) exercises C callers and callees with Zig `-fno-llvm` under QEMU on Linux.
Debug, Safe, Small and Fast passed, and each wrong expectation exited 45.
One check assembled `0x8000002a7fffffff` and replaced only the low word.
A larger AArch64 macOS fixture linked on the default backend and its debug units verified with section collection on and off.
We did not run it on Apple silicon.
Forcing the experimental backend on that larger program still reports unsupported operations including atomics.
The default backend remains unchanged.

## Limits of the evidence

- The tests cover the listed programs, controls and hosts. We did not run the entire upstream suite.
- Shared debug declarations are scoped to a compilation. Cross-process sharing of debug bodies, separate debug-object emission and reusable compiled module caches are outside this release.
- On the Linux LLVM debug fixture the identity trace included all 89 emitted source paths.
  Under Safe it included 85 inputs for 84 emitted paths.
  The extra input was `heavy.zig`, absent from the optimized line and declaration tables.
  Removing the known emitted `root.zig` from either trace tripped the detector.
  This checks input coverage, with one known excess input in Safe.
- The source checker does not implement full semantic analysis. File counts and generated source sizes provide no prediction of peak memory for another project.
- Use a checkout for the [reproduction commands](BUILDING_0.17.1.md#verify-the-result) and [history-based ledger](../../partner_tools/patches_ledger.py).
  The source archive has no Git history.
  The [provenance record](../../PROVENANCE.md) names the contributors and the [partner tools](../../partner_tools/README.md) describe the individual checks.
