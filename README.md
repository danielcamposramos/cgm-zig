# cgm-zig

[Download 0.17.1+cgm.9d2a2eb5e9](https://github.com/danielcamposramos/cgm-zig/releases/tag/0.17.1%2Bcgm.9d2a2eb5e9) · [Release evidence](docs/crown/RELEASE_0.17.1.md) · [Build from source](docs/crown/BUILDING_0.17.1.md) · [Website](https://danielcamposramos.github.io/cgm-zig/)

**See which parts of a large Zig project depend on one another and where the compiler spends its time.** The EchoSystems patch set for Zig 0.17.1 can show you how much analysis each module receives, point to a missing import and report the largest local index each partition can represent.

The fork follows the Zig language and adds compiler checks, build controls, diagnostics and reports. Its library includes `std.Thread.Topology`. It also fixes problems found while running real executables on x86-64 Linux and Intel macOS. See the [patch disposition and limits](docs/crown/RELEASE_0.17.1.md). The release makes no general compile-time or memory-saving claim.

## Get the toolchain

| Host | Archive | Runtime |
| --- | --- | --- |
| x86-64 Linux | [Linux download](https://repo.sparkyos.org/builds/cgm-zig/0.17.1%2Bcgm.9d2a2eb5e9/cgm-zig-0.17.1%2Bcgm.9d2a2eb5e9-x86_64-linux-musl.tar.xz) | Static musl and LLVM. System development packages can still be required by programs you compile. |
| Intel Mac | [macOS download](https://repo.sparkyos.org/builds/cgm-zig/0.17.1%2Bcgm.9d2a2eb5e9/cgm-zig-0.17.1%2Bcgm.9d2a2eb5e9-x86_64-macos.tar.xz) | Native x86-64 with Apple libSystem. Unsigned, without notarization. Tested on an Intel Mac with Command Line Tools. |
| Source | [Release tree](https://repo.sparkyos.org/builds/cgm-zig/0.17.1%2Bcgm.9d2a2eb5e9/cgm-zig-0.17.1%2Bcgm.9d2a2eb5e9-source.tar.xz) | Includes the fork, build recipe, checks and provenance. |

Compare the archive hash with [SHA256SUMS](https://github.com/danielcamposramos/cgm-zig/releases/download/0.17.1%2Bcgm.9d2a2eb5e9/SHA256SUMS) before extraction. The [release record](https://github.com/danielcamposramos/cgm-zig/releases/download/0.17.1%2Bcgm.9d2a2eb5e9/release.json) identifies the executable and library separately. Use a fresh directory. Keep `bin/zig` and `lib/zig` together. An inherited `ZIG_LIB_DIR` can silently select a different library.

From the extracted directory, check the contents and the selected library.

```sh
shasum -a 256 -c MANIFEST.sha256
unset ZIG_LIB_DIR ZIG_LIBC
./bin/zig version
./bin/zig env
```

Expect `0.17.1+cgm.9d2a2eb5e9` and a `lib_dir` inside that directory. Use the full executable path or add its `bin` directory to `PATH`. Put `ZIG_GLOBAL_CACHE_DIR` and `ZIG_LOCAL_CACHE_DIR` on persistent fast storage and reuse the same paths between runs.

Upgrading a project from 0.16 requires a source review. Start with the [Zig migration notes](https://ziglang.org/download/0.17.0/release-notes.html) and [0.17.1 language reference](https://ziglang.org/documentation/0.17.1/). Check C imports, package manifests and build logic before attributing a failure to the fork.

## Try it on a module graph

From a source checkout, set `z` to the absolute path of this release's executable. Run the following with Python 3.10 or newer.

```sh
python3 -B partner_tools/graph_replay.py --zig "$z"
```

The default fixture builds **1,556 modules** from one response file. Every leaf reads one shared value. The program initially prints `1213678`. A missing dependency must fail at its owner. Changing that value from 3 to 19 changes the answer by `1296 × 16` to `1234414`. Restoring it recovers the original answer. The check also rejects a graph whose import name is correct but whose target points to the wrong module. Change `--fanout` or `--depth` to vary the graph.

To [compare compilers](docs/crown/BUILDING_0.17.1.md#compare-the-compilers), use the same graph with a rotating run order. The comparison separates compilation without binary output from building a program that must run successfully.

For a smaller example, use the two-module fixture to inspect the reports without linking an executable.

```sh
out="$PWD/build-reports"
mkdir -p "$out"
(
  cd partner_tools/fixtures/module_ledger || exit 1
  "$z" build-exe -j2 -fno-emit-bin --analysis-order=layered \
    --time-report-json "$out/time.json" --module-ledger "$out/ledger.json" \
    -femit-module-graph="$out/graph.json" \
    --dep heavy -Mroot=root.zig -Mheavy=heavy.zig
)
```

The graph identifies the files and import relationships. The ledger attributes analysis work to those modules. The timing report gives a separate total. [Report controls](partner_tools/report_controls.py) reconcile the counts and pass the emitted graph back into the checker. A declaration analyzed once in one invocation is only a candidate for reuse. Reuse across contexts requires a separate proof.

## Which layer owns which choice?

| Need | Interface | What changes |
| --- | --- | --- |
| Check many files while editing | `zig ast-check --json file1.zig file2.zig` | Per-file outcomes and accounting for requested, checked, failed and skipped inputs. |
| Validate imports against the selected build | `--module-graph=path`, `--as-module=index` and `--check-decls` on `ast-check` | Checks supported imports, visibility and direct call arity. Type checking and comptime execution still belong to the compiler. |
| Choose among ready analysis units | `--analysis-order=insertion` or `layered` | Insertion is the compiler default. Layered ranks units by module relationships. |
| Budget compilation workers | `-jN` | Limits concurrent work. A separate `--intern-partitions=N` or `logical` controls the partition count. The default derives it from physical cores where available. |
| Budget child compilers during `zig build` | `--child-jobs=keep`, `share` or a count | The default is `keep`. Maker also offers `--step-order=layered`, `random` or `declared`. Layered is the build-step default. |
| Build with generated compiler inputs | `-Dmachine-tree=...` and `-Dmachine-lines=keep` or `compact` | Derives the build inputs from the commented sources, verifies tokens and checks line mappings. See the [recipe](docs/crown/BUILDING_0.17.1.md). |

### When a reserved worker becomes available

At `-j3` the threaded compiler has one coordinating thread and two pool slots. It reserves one slot for concurrent work such as linking. If a concurrent job already occupies that slot, an ordinary analysis job can use the other. If analysis starts first, it leaves space for a concurrent job. The [two-worker test](partner_tools/fixtures/threaded_reserve.zig) checks both orders with futures and groups.

### Why a wider host used to hit a smaller limit

The original crash happened when the compiler divided its index space among workers. Adding workers could reduce the range available to the busiest partition. The fork separates worker count from partition count, reports the chosen limits and refuses an overflowing index by name.

One 32-bit AIR reference needs a tag. A separate compile-time identifier has a different bit budget. With eight partitions, local index `268435456` is the first value outside the interned reference range and a valid compile-time ID. The [boundary test](partner_tools/index_boundary.py) exercises both interpretations and the packed pair. Retaining two compact values in 64 bits does not make their encodings interchangeable.

## Source and credit

Compiler revision [`9d2a2eb5e9`](https://github.com/danielcamposramos/cgm-zig/commit/9d2a2eb5e909f28c2500b14b901efb7ce46f71c5) comes from the verified [Zig 0.17.1 import](https://github.com/danielcamposramos/cgm-zig/commit/9867625457c36c916f0414c04d0c4758eecb1e04). The release tag adds a cancellation check and the final documentation. The [upstream README](README.upstream.md) and [MIT license](LICENSE) are preserved. Additional component notices ship in the archives.

> “This repository exists to deposit AI garbage that actually makes Zig better and works with hyper-modular code.”
>
> Daniel Campos Ramos, EchoSystems AI Studios, 22 August 2026

[Provenance](PROVENANCE.md) credits the Zig contributors, Daniel and the contributing AI partners. [Contributing](CONTRIBUTING-AI.md), [design principles](docs/crown/DOCTRINE.md) and [partner tools](partner_tools/README.md) explain how to add a change and demonstrate it with positive and negative controls. Keep contributions to this fork within this repository.

For the historical 0.16 work, see the [previous README](https://github.com/danielcamposramos/cgm-zig/blob/dc0724f71267e07b8b59e88496d2896cad7d7d87/README.md) and [October 2026 archive](https://doi.org/10.5281/zenodo.23309001).
