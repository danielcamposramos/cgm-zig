---
name: cgm-zig-release-upgrade
description: Port the cgm-zig patch set to a newer stable Zig release. Verify the base, keep prior evidence and qualify each target separately.
---

# cgm-zig stable upgrades

Read `PROVENANCE.md`, `CONTRIBUTING-AI.md` and the current build and release
records under `docs/crown`. The first stable upgrade was 0.16.0 to 0.17.1.
The historical 0.17 preview failed during parsing, before any patch could be
tested. Always measure the new stable version.

## Resolve the current baseline

Run this in a complete checkout. Compare the source version with published
stable versions. Network or parse failures leave the upstream state unknown.

```sh
set -eo pipefail
curl --fail --silent --show-error https://ziglang.org/download/index.json |
python3 -c '
import json, re, sys
from pathlib import Path
s = Path("build.zig").read_text()
m = re.search(r"const zig_version: std\.SemanticVersion = \.\{ \.major = (\d+), \.minor = (\d+), \.patch = (\d+) \};", s)
if not m:
    sys.exit("Cannot identify the version in build.zig")
current = tuple(map(int, m.groups()))
index = json.load(sys.stdin)
def stable(k):
    return re.fullmatch(r"\d+\.\d+\.\d+", k) and index[k].get("src", {}).get("tarball", "").endswith("zig-" + k + ".tar.xz")
versions = sorted(tuple(map(int, k.split("."))) for k in index if stable(k))
if current not in versions:
    sys.exit("Current stable base absent from index. Review source and upstream records")
print("Current stable base", ".".join(map(str, current)))
newer = [v for v in versions if v > current]
if not newer:
    sys.exit("No newer stable source published")
print("Newer stable sources", *[".".join(map(str, v)) for v in newer])
'
```

When there is no newer stable release, keep the existing base. Check
sizes, SHA-256 and upstream signatures for source, bootstrap and drivers
before use. Check the archive contents against the import, including modes
and the renamed upstream README. Use `Upstream-Status: upstream-release`
only on the dedicated upstream import. The ledger discovers this marker.

## Measure and port

1. Record the installed version, actual executable and library, compiler
   changes and branch tips. Use `partner_tools/fork_status.py` and
   `partner_tools/patches_ledger.py`. Save the ledger before the new import.
2. Measure language churn with the new upstream compiler on the patched
   sources. Separate deliberate negative fixtures from defects. Classify
   consumer issues independently, within the permissions for each project.
3. For each patch, run the old reproduction against the new upstream. If
   the upstream owner now satisfies it, retire the patch and preserve its
   regression test. Port each remaining behavior into its current owner.
   Measure before and after and force each check to fail on damaged input.
   Check test discovery by name. A filter can run unrelated tests and
   still return success.
4. Check newly removed interfaces with the human maintainer when a consumer
   needs a design decision. Zig 0.17 removed `@cImport`. Keep application
   binding policy outside this compiler patch set.
5. Keep the original source comment tree. Build both machine line modes
   and verify syntax, mappings and diagnostics independently. Freeze
   compiler inputs for the release and compare the embedded source id,
   installed library and package with the same commit.

## Qualify and publish

Use the same stored arguments on the prior fork, native upstream and the
new fork. The generated graph fixture supports `--stock`. Check the output,
one changed shared leaf, restoration and a broken edge. Record differences
by name, including elapsed time and peak memory with host conditions. Do
not infer a speedup from incomparable builds. Separate bootstrap, archive
and native checks. Run the release on each advertised host.

Document exact binaries, library and compiler identities, migration risks,
untested branches, resolved merge conflicts and contributor credits. Publish
only verified artifacts and only when authorized. Check the remote release,
all advertised checksums and installation after moving to its final path.
