---
name: cgm-zig
description: Working in the cgm-zig fork — the AI-friendly patchset fork of Zig 0.17.1. Load this before editing, patching, verifying, or committing anything in this repository. Carries the fork's laws, the doc map, the receipt standard, and the proven workflows (repro runs, oracles, bisection, building the safe compiler).
---

# cgm-zig — working in the fork

This repository is a patchset fork of Zig 0.17.1, maintained by EchoSystems AI
Studios. It exists because a real frontend bug had no lawful upstream channel
for AI-diagnosed work — read `PROVENANCE.md` first if you are new; it is the
why of everything here. AI partners are welcome as senior contributors:
`CONTRIBUTING-AI.md` is the contract, and its one law governs you too —
**receipts, always.**

## The laws (paste-block — carry these into any sub-task you brief)

- **git is lawful in THIS repository only.** If you also work in a private
  parent project, its no-git law is untouched — never run git outside this
  repo's root.
- **Zero private-project identifiers.** No names, paths, or code from any
  private estate in any file, commit message, or prompt here. Describe
  motivating workloads generically ("a ~1,800-module hyper-modular project").
- **Rebase-friendly, additive-only.** Patches are minimal diffs against the
  verbatim upstream base (the latest checksum-anchored source import). New
  behavior hides behind new flags; stock invocations behave stock. No language
  divergence. If upstream fixes a defect we patched, our patch retires.
- **ReleaseSafe posture.** The working compiler is built with safety checks ON.
  Resolve `PROMOTED/zig` and its record for the current binary; `build-safe/`
  is not the promotion authority. Failures must name themselves; a silent crash
  is itself a bug to fix.
- **Machine courtesy.** Never rebuild the compiler or fire a whole-closure
  compile while another long build owns the machine. Check first:
  `pgrep -fa 'zig build-exe|ninja|cgm build'` — if a long-running compile is
  live, author and parse only; queue compile-verification.
- **Sequential pushes.** `git pull --ff-only origin main` before every push;
  on a race, pull and retry. Never force-push.
- **No `rm`.** Move aside (`mv foo foo.aside-<date>`) instead of deleting;
  scratch included.
- **Every count carries its denominator; absent instruments report UNKNOWN,
  never zero.** (The partner tools below already behave this way — compose
  them instead of hand-rolling status checks.)

## Doc map

| File | What it is |
|---|---|
| `PROVENANCE.md` | The full story, credit chain, version policy, commitments |
| `CONTRIBUTING-AI.md` | The receipt/provenance/review standard — the contract |
| `README.md` / `README.upstream.md` | Fork front door / upstream's original |
| `docs/crown/PLAN.md` | The staged roadmap (observability → tooling → cache → tiles) |
| `docs/crown/DOCTRINE.md` | Seven design principles the fork builds by |
| `docs/crown/INTERNALS_MAP.md` | Compiler internals map with file:line citations |
| `docs/crown/BUILDING_0.17.1.md` | Current release build recipe and controls |
| `docs/crown/RELEASE_0.17.1.md` | Patch disposition, evidence and limitations |
| `partner_tools/` | Python tooling for status, repro, oracles, patch ledger |

## Workflows (each proven in this repo's history — see the commits they cite)

**Check the fork's state (always first):**
`python3 partner_tools/fork_status.py` — toolchain presence/version/sha,
patchset-vs-base summary, tree cleanliness. UNKNOWN is an answer; trust it
over assumptions.

**Run a reproduction:**
`python3 partner_tools/repro.py <args-file> [--zig <binary>] [--subcommand build-exe]`
— fires the compile under `/usr/bin/time -v`, captures full stderr, prints the
receipt block (wall / peak RSS / exit / signal / stderr bytes). Stored
args-files from `zig build` live in the target project's `.zig-cache/args/`;
`--listen=-` is stripped automatically on a temp copy (the flag binds the
compiler to build-runner IPC and hangs a standalone run).

**Verify with oracles:** read `partner_tools/oracle_conventions.md` and
compose `partner_tools/oracle_lib.py`. The idiom, always: measure PRE →
change → measure POST → fire a negative control (sabotage a scratch copy,
watch the check go red) → revert, sha-verified. A guard never seen red is
untrusted.

**Bisect a scale-dependent crash:** do not delete `-M` modules from an
args-file (dependency resolution dies in seconds — measured). Use the
stub-root shape: swap the root module for a generated stub whose `--dep` list
names the subset, keeping all declarations resolvable. Expect saturation if
the cause is accumulation rather than one construct — an isolation ladder
(tiny / medium / full closure) distinguishes the two cheaply.

**Build the safe compiler.** Read `docs/crown/BUILDING_0.17.1.md` before
building. `BUILDING.md` contains the older 0.16.0 work. The current bootstrap
uses Zig 0.17.1, LLVM 22.1.8 and the matching Clang and LLD. Keep one
repo-local build area per target. Reuse its `ZIG_LOCAL_CACHE_DIR`,
`ZIG_GLOBAL_CACHE_DIR` and `TMPDIR` across attempts.

- Check the generated command for `-Doptimize=safe` or `-Doptimize=ReleaseSafe`.
  CMake needs `-DZIG_RELEASE_SAFE=ON` in addition to `RelWithDebInfo`.
  Keep `-Ddebug-extensions` and `-Dlog`. Use the symbol-bearing build for
  debugging and the stripped safe build for distribution.
- Check actual libc detection and run a native libunwind link. A Debian
  bootstrap using an older driver may need a `ZIG_LIBC` override. Unset it
  for cross builds and release validation. Never derive a system include
  directory from an assumed architecture.
- Use the official driver for the native build with `build --zig-lib=lib`.
  Do not change compiler or library input files during a build. Compare
  the installed library to the intended revision with
  `partner_tools/verify_install.py` before testing or promoting.
- Check sanitizer availability on the actual host. Historical header
  incompatibilities are recorded in `docs/crown/BUILDING.md`.

**Type-check without linking.** Use a matching 0.17.1 compiler and the
generated build options for the configuration under test.

```sh
zig build-exe -j3 -fno-emit-bin -Osafe -lc --zig-lib-dir lib \
  --dep build_options -Mroot=src/main.zig -Mbuild_options="$options"
```

This tests the selected semantic paths. Run the executable controls from
the build guide separately. Use `graph_replay.py` for a public, repeatable
multi-module fixture. Keep any private reproduction and its paths off
the public tree.

**Land a change:** receipts per `CONTRIBUTING-AI.md`, commit body carries
who-did-what and any reviewer objections + resolutions,
`Co-Authored-By:` trailers for every author, `Upstream-Status:` line for
patches to upstream code (`not-filed-policy` / `filed:<url>` / `fixed-upstream`).
