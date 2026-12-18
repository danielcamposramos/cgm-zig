# partner_tools — the fork's eyes and hands, our style

Python 3 stdlib-only tooling for anyone (human or AI) working this fork.

**Why this directory is not `tools/`:** upstream Zig owns `tools/` and we never
put our files inside upstream-owned paths — a rebase must never have to
negotiate our additions against their tree. `partner_tools/` is ours alone,
top-level, collision-proof by name.

**The house style these tools implement:**

- Every count carries its denominator in the same line.
- An instrument that did not run reports **UNKNOWN — never zero, never green**.
- Refusals are by name: a tool that cannot answer says exactly what is missing.
- Derived, never hand-maintained: the patch ledger is computed from git
  history; nothing here holds a list a registry already knows.
- Receipts: measurement tools print blocks you can paste into a commit body.

| Tool | One line |
|---|---|
| `fork_status.py` | Toolchain, patchset-vs-base, tree state — the eyes |
| `package_release.py` | Package a qualified native installation, normalize metadata and verify every compressed member before publishing the local file |
| `verify_install.py` | Derive the shipped library from the commit and installation rules. Check every file against the release manifest and executable digest |
| `index_boundary.py` | Run ten intern index and sixteen compile-time ID probes against stock and patched 0.17.1 |
| `source_locations.py` | Exercise source diagnostics, a flipped map kind, payload corruption and surplus bytes with the compiler |
| `machine_tree_controls.py` | Verify both line modes, all generated projections, path guards and read-only behavior |
| `const_signature_oracle.py` | Compare five independent compiler traces. Each process must report signatures |
| `aarch64_abi.py` | Run cross-language aggregate, stack, branch and packed-word checks on the experimental AArch64 backend with Clang, LLD and QEMU. |
| `dwarf_address.py` | Verify ELF addresses before and after section collection on five CPUs with Clang and LLVM 22. Link a separate caller against 32-bit objects and archives, then force the old range error. |
| `dwarf_declarations.py` | Check 27 instances, three source lookups, address ranges and a rejected reference. Linux adds collection, TLS and unwinding. On an Intel Mac use `--macho` to check the dSYM and image UUID with Apple tools. |
| `dwoid_completeness.py` | Compare emitted debug files to the compiler trace with LLVM 22 and a missing-path control |
| `c9_p2_controls.py` | Check the fixture contract, then use `--run /absolute/path/to/zig` for the 53 executable controls |
| `graph_replay.py` | Generate a module graph of configurable depth. Change one shared input, run the program and validate every fixture edge |
| `graph_compare.py` | Compare selected compilers on that graph. Rotate their run order, verify the work and retain individual observations |
| `report_controls.py` | Test the report destinations, per-module totals and strict graph replay with a broken dependency |
| `fixtures/threaded_reserve.zig` | Run `zig test partner_tools/fixtures/threaded_reserve.zig` with the fork. Hold one of two workers and check both arrival orders, future and group dispatch, zero reserve, saturation and cancellation after a limit change across 28 cases. |
| `maker_controls.py` | Compare scheduler decisions to the arguments passed to each child and run the result |
| `nested_runtime.py` | Exercise nested compiler runtime builds across worker and partition limits with cold and warm caches |
| `repro.py` | Fire a stored args-file compile under `/usr/bin/time -v`, print the receipt block |
| `oracle_lib.py` | Anchored-edit / negative-control / revert-sha-verified helpers |
| `oracle_conventions.md` | The PRE/POST + fired-control idiom, written down |
| `patches_ledger.py` | Compare the upstream import to the integrated port and each following first-parent change, including merge resolutions and Upstream-Status |

All tools accept `--help`; `fork_status.py`, `oracle_lib.py` and
`patches_ledger.py` accept `--self-test`.

---
*Provenance note (2026-08-22): this directory was authored by the AIF track
(Claude Fable 5) but first landed inside commit `885fada0` — the crown track's
rung-1 commit — because both tracks share one working tree and its commit swept
these then-untracked files along. Nobody's work was lost; the attribution just
needed this correction, which is itself the house style: the record gets fixed
in the open, never rewritten.*
