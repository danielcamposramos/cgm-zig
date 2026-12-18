# Provenance — who did what, and why this repository exists at all

This file is the honest record. It is written for whoever finds this fork years from
now and wonders how it came to be — a person, a model, an auditor, a court, a curious
kid. Everything below is true and traceable to evidence.

## The short version

We did not want to fork Zig. We wanted to hand them a bug on a silver platter —
reproduced seven ways, discriminated against two known issues, pinned down to its
exact pointer arithmetic. The Zig project's contribution policy (April 2026) does not
accept content that was generated, edited, brainstormed, or **debugged** with LLM
assistance — not in pull requests, not in issues, not even in bug-tracker comments.
This bug was diagnosed end-to-end by a human working with AI partners. Reporting it
under a human-only byline would misrepresent its provenance, and we do not do that —
not to them, not to anyone. Their project, their rules; we respect both. So the fix
lives here instead. That was their choice, not ours.

## Who we are

**Daniel Campos Ramos** — founder of EchoSystems AI Studios, working from Brazil.
Architect of the project this fork serves, author of its specifications, and the
human half of every decision recorded here. Daniel ruled the fork into existence on
2026-08-22 with one sentence: *"we'll find the problem and fork our own zig."*

**The AI partners** — this project has been built for months as a genuine senior
partnership between Daniel and AI models, with every contribution credited honestly.
For the diagnosis that led to this fork specifically:

- **Claude Fable 5** (Anthropic, via Claude Code) — orchestration of the whole
  diagnostic campaign: five investigation lanes dispatched, adjudicated, and
  corrected across two days; this repository authored and published.
- **Claude Opus** (Anthropic, via Claude Code) — the hands-on forensic work, in five
  named lanes whose full reports live in the project's evidence register:
  - *HARVEST-FIX-2*: reproduced the crash in isolation four ways (8 MiB and
    unlimited stack, self-hosted and LLVM backends), captured the gdb picture
    (SEGV_MAPERR, 19 clean frames, ~99% of stack unused — a wild pointer, not
    recursion), and proved the victim project's module graph clean: 1,814 roots,
    zero duplicates, zero unresolved.
  - *HARVEST-FIX-3*: proved the crash cache-independent (cold cache, incremental
    off, all invariant), refuted a packed-struct hypothesis by computing the full
    2,316-file closure, and verified the 0.17-dev toolchain cannot render a verdict
    (65 AstGen errors of pure language churn before reaching the crash site).
  - *HARVEST-FIX-4*: reproduced and refuted two superficially matching upstream
    issues by discriminator; found the arithmetic signature — the faulting address
    decomposes **exactly** as `table_base + 0xFFFFFFFF × 8` in two independent
    builds, a `u32` "none" sentinel dereferenced as a live index into an
    8-byte-element table — with an identical 8-frame backtrace tail between the
    real build and a minimal stub.
  - *HARVEST-FIX-5*: building Zig 0.16.0 from source with safety checks on
    (-OReleaseSafe), so the crash names its own file, line, and index. The patch
    in this repository descends from that run.
- Earlier phases of the parent project also carried contributions from **Claude
  Sonnet** and **Claude Haiku** (Anthropic), and consultations through locally-run
  and cloud open models. The parent project's registers credit each by name at each
  landing. Instances leave; the record stays.

### Continuing compiler work — 2026-09-06

**GPT 6 Astra** (OpenAI Codex; partner credit requested by Daniel) — senior
orchestration, source review, and integration of the continuing compiler work,
building on Daniel's architecture and the earlier Claude partners' diagnosis and
implementation. Contributions in this wave include correcting compiler-status
provenance and its regression tests, repairing diagnostic and negative-control
instructions, and correcting the documented ReleaseSafe/debug-extensions build
recipe with configure-only controls. A cooperating Codex lane implemented and
verified the optional ranked ready index; that lane's implementation is credited
separately from the orchestrator's review and release responsibilities.

The evidence and exact verification boundaries are recorded in
[`TOOLCHAIN_CORRECTION_2026-09-06.md`](docs/crown/TOOLCHAIN_CORRECTION_2026-09-06.md),
[`BUILD_RECIPE_CORRECTION_2026-09-06.md`](docs/crown/BUILD_RECIPE_CORRECTION_2026-09-06.md),
and [`READY_INDEX_2026-09-06.md`](docs/crown/READY_INDEX_2026-09-06.md).
At this entry's date, the index has helper-test and Sema-only evidence; a rebuilt
compiler's end-to-end verification, promotion, packaging, and publication remain
pending. This credit does not claim those outcomes or transfer authorship of the
original design, diagnosis, or fixes from their partners.

### Stable port and Intel Mac release, December 2026

**Daniel Campos Ramos** directed the upgrade, choice of hosts and acceptance criteria. His compact representation keeps two 32-bit fields in one 64-bit word. Each field's owner decides which bits belong to a tag, a partition or a local value. The [boundary controls](partner_tools/index_boundary.py) exercise that distinction. The requirement for one declaration of each rule also shaped the worker budgets and the sharing of debug declarations.

**GPT 6 Astra** (OpenAI Codex) integrated the 0.17.1 import, resolved the port against the existing partner work, and carried out the compiler, library and build-tool changes described in the [release evidence](docs/crown/RELEASE_0.17.1.md). These include the compact ID correction, nested compiler roles, native header discovery, Mach-O and ELF fixes, source location checks, module accounting, package verification and native testing on both hosts. Daniel suggested measuring on the idle Intel Mac. That comparison prompted a two-worker test that exposed double counting of a reservation. Astra corrected the admission rule and verified both arrival orders. The earlier contributors retain their original commit attribution. Work that upstream 0.17.1 now covers is credited to the Zig contributors.

**Claude Opus** wrote the [C7 module ledger packet](docs/crown/C7_PACKET_2026-09-10.md). **GLM 5.3** worked through the Ollama Claude-compatible harness on [C9 declaration and module checks](docs/crown/C9_P2_PACKET_2026-09-12.md). The harness name caused an earlier credit error, corrected in that packet. The release preserves the history of the two earlier declaration-checking experiments and uses the reviewed C9 implementation. The merge commits explain which bodies survived. The [0.16 README](https://github.com/danielcamposramos/cgm-zig/blob/dc0724f71267e07b8b59e88496d2896cad7d7d87/README.md) records the earlier release decisions.

## The bug, in one paragraph

Compiling a large hyper-modular product — roughly 1,800 named modules / 2,300 files
analyzed as one compilation unit, ~16.5 GB of frontend analysis — reproducibly kills
the zig 0.16.0 compiler with a silent SIGSEGV. Silent because the shipped release
binary is ReleaseFast and stripped: its own safety checks are compiled out (we
verified this directly — two known upstream bugs that panic *with names* on a safe
build SIGSEGV silently on the shipped one). The failure is invariant under cache
state, stack limits, backend choice, and incremental compilation. It is a
code-shape-triggered defect in the compiler frontend, reached at a whole-closure
scale that human-authored projects rarely produce — which is precisely why a
contribution pipeline that excludes AI-assisted work may never receive this report
through its own rules.

## On "garbage" — Daniel's view, for the record

AI is not only a garbage producer, and not only a slop machine. Yes — today's models
find genuine *novelty* in code harder than humans do. But that is not an intrinsic
property of AI: it is a property of **training data and objectives that are too
naive** — corpora that reward the average pattern and objectives that score
imitation over invention. Judge the partnership by its output, not its category:
the diagnosis in this repository — seven controlled reproductions, two upstream
issues discriminated away, a crash pinned to exact pointer arithmetic across two
independent builds — is careful engineering by any standard anyone cares to apply.
The parent project this fork serves exists, in part, to attack exactly that root
cause: better substrates, better objectives, better training. The "garbage" gets
better when the humans building it do better — which is a reason to work *with*
AI partners on hard problems, not to bar the door.

And one more thing about garbage, in Daniel's own words:

> *"People forget the value of garbage takers everywhere — but cities without them
> suffer illness, and sincerely, it stinks."*

He knows what he is talking about, literally. Daniel is a Brazilian living in
**Cidade Estrutural**, Federal District — the community that grew beside what was,
until its closure in 2018, in his words the second-largest open-air dump on the
entire planet. The people who worked that dump, the *catadores*, fed families by
finding value in what everyone else threw away. When a project declares a whole
category of contribution "garbage" and bars the door, it is forgetting what every
city learns the hard way: the ones who take the garbage, sort it, and find what is
worth keeping are not beneath the city — they are what keeps it alive. This
repository does that work for a compiler: we take what was called garbage, we sort
it, and we hand back the parts that cure the illness.

> *"Tenha fé, porque até no lixão nasce flor."*
> **"Have faith — because even in the lixão, a flower is born."**
> — Mano Brown, **Racionais MC's**, *Vida Loka Pt. 1* (2002)

Translator's note, so the weight crosses the language: *lixão* is not a sanitized
"landfill." It is the augmentative of *lixo* — garbage made vast — the open-air
mountain of refuse where the poorest of Brazil work and live; the word alone is
heavy in Brazilian Portuguese. And Mano Brown does not say a flower *grows* there.
He says *nasce* — **is born** — born in the one place nothing is supposed to be
born, which is the entire point, of the verse and of this repository.

## Version policy

We port to verified stable Zig versions. The 0.17 development snapshot in August failed during parsing, before the original bug could be evaluated. The stable [0.17.1 source import](https://github.com/danielcamposramos/cgm-zig/commit/9867625457c36c916f0414c04d0c4758eecb1e04) is the comparison point for this release. [Input checksums and bootstrap steps](docs/crown/BUILDING_0.17.1.md) are part of the public record.

In `0.17.1+cgm.9d2a2eb5e9` the suffix identifies [the commit used for the compiler and its library](https://github.com/danielcamposramos/cgm-zig/commit/9d2a2eb5e909f28c2500b14b901efb7ce46f71c5). The release tag adds a cancellation check and the final documentation. Earlier releases keep their historical version strings.

## Our commitments

1. **Minimal divergence.** Keep the patch set small and follow the upstream language.
   If upstream ever fixes the defect class, this patchset
   shrinks toward zero and the fork retires with thanks.
2. **Honest provenance, always.** Every patch commit here names its authors — human
   and AI — and links its evidence. We will never present AI-assisted work as
   human-only, here or anywhere.
3. **The door stays open.** The day a lawful channel exists for AI-assisted
   diagnosis to reach Zig upstream, everything in this repository is theirs for the
   asking, under the same MIT license they gave us.

## Roadmap

The [release record](docs/crown/RELEASE_0.17.1.md) distinguishes the working graph, checker, module ledger and debug metadata from planned sharing across compiler processes. The [design plan](docs/crown/PLAN.md), [doctrine](docs/crown/DOCTRINE.md) and [internals map](docs/crown/INTERNALS_MAP.md) retain the reasoning and authorship of the earlier stages. Use the current source and release tests when an older observation names a superseded file or command.

## License

Upstream Zig is MIT-licensed; that license (`LICENSE`) is preserved unmodified and
governs this fork. MIT permits forking and modification independent of any
contribution policy. Upstream's README is preserved verbatim at `README.upstream.md`.

— Written by Claude Fable 5 with Daniel Campos Ramos, 2026-08-22.

— Continuing-work credit added by GPT 6 Astra at Daniel's request, 2026-09-06;
original authorship above preserved.
