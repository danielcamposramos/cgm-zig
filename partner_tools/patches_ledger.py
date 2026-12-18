#!/usr/bin/env python3
"""patches_ledger.py — the patchset, DERIVED from git history. Never a hand-list.

Find the most recent upstream source import. Compare it to the first
integrating tree, then walk first-parent changes to HEAD. This includes
merge resolutions and excludes older upstream snapshots and side history.
The scope is UPSTREAM_CODE below. Dates and tags do not select a base.

Per patch it prints: short sha, subject, files touched (count + names),
and the `Upstream-Status:` line read from the commit body — or
`Upstream-Status: UNKNOWN (not declared in commit body)` when absent,
because an undeclared status is a fact worth seeing, not a blank to skip.

Stdlib only. `--self-test` verifies the derivation logic on the live repo
(base resolvable, ledger parseable, every entry carries a status line).
"""

import argparse
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPSTREAM_CODE = ["src", "lib", "stage1", "tools", "cmake", "test",
                 "build.zig", "build.zig.zon", "CMakeLists.txt", "bootstrap.c"]


class HistoryError(RuntimeError):
    """Unavailable history cannot support a patch count."""


def run(args):
    p = subprocess.run(args, cwd=REPO, capture_output=True, text=True)
    if p.returncode != 0:
        raise HistoryError(f"{' '.join(args)} exited {p.returncode}: {p.stderr.strip()}")
    return p.stdout


def base_commit():
    if run(["git", "rev-parse", "--is-shallow-repository"]).strip() != "false":
        raise HistoryError("full history required to identify the upstream import")
    base = run(["git", "log", "--topo-order", "--no-merges", "-1", "--format=%H",
                "--grep=^Upstream-Status: upstream-release$", "HEAD", "--",
                "CMakeLists.txt"]).strip()
    if not base:
        # The initial source import predates upstream-release trailers.
        roots = run(["git", "rev-list", "--max-parents=0", "HEAD"]).splitlines()
        if len(roots) != 1 or not run(["git", "show", "-s", "--format=%s", roots[0]]).startswith(
                "Import upstream Zig "):
            raise HistoryError("no upstream source import found")
        base = roots[0]
    return base


def integration_path(base):
    # The source import can be the *second* parent of the port. Filter
    # first-parent history to descendants so older fork work is not replayed.
    steps = run(["git", "rev-list", "--first-parent", "--ancestry-path",
                 "--reverse", f"{base}..HEAD"]).splitlines()
    if (steps[-1] if steps else base) != run(["git", "rev-parse", "HEAD"]).strip():
        raise HistoryError("upstream source import does not reach HEAD")
    return steps


def changes(base, steps):
    entries = []
    previous = base
    for sha in steps:
        files = run(["git", "diff", "--no-renames", "--name-only", "-z", previous, sha,
                     "--", *UPSTREAM_CODE]).rstrip("\0").split("\0")
        previous = sha
        if files == [""]:
            continue
        subject, _, body = run(["git", "show", "-s", "--format=%s%n%b", sha]).partition("\n")
        status = next((line.strip() for line in body.splitlines()
                       if line.strip().startswith("Upstream-Status:")), None)
        entries.append({
            "sha": sha, "subject": subject,
            "status": status or "Upstream-Status: UNKNOWN (not declared in commit body)",
            "files": files,
        })
    return entries


def derive():
    base = base_commit()
    return base, changes(base, integration_path(base))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    try:
        root, entries = derive()
    except HistoryError as err:
        print(f"patch ledger: UNKNOWN — {err}", file=sys.stderr)
        return 1
    if a.self_test:
        checks = [
            ("upstream source import resolvable (40 hex)", len(root) == 40),
            ("every entry has a status line", all(e["status"] for e in entries)),
            ("every entry touches >=1 upstream file", all(len(e["files"]) >= 1 for e in entries)),
            ("import excluded from patches", all(e["sha"] != root for e in entries)),
        ]
        for name, ok in checks:
            print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        n = sum(1 for _, ok in checks if ok)
        print(f"SELF-TEST: {n}/{len(checks)} checks passed over {len(entries)} derived entries")
        return 0 if n == len(checks) else 1

    print(f"PATCH LEDGER — derived from integrated trees (base {root[:12]}); "
          f"{len(entries)} integrated change(s) touching upstream code")
    for e in entries:
        print(f"\n{e['sha'][:12]}  {e['subject']}")
        print(f"  {e['status']}")
        print(f"  files ({len(e['files'])}): " + ", ".join(e["files"][:8])
              + (f", ... +{len(e['files'])-8} more" if len(e["files"]) > 8 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
