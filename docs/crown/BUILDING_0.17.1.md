# Building cgm-zig on Zig 0.17.1

The release builds use a common source revision, two native drivers and target-specific static libraries. The portable Linux compiler targets x86-64 musl. The Mac compiler runs natively on Intel and links to Apple system libraries. The separate Debian bootstrap exercises the distribution's LLVM 22 and keeps debug symbols for diagnosis.

## Which inputs to trust

Start with the [release tag](https://github.com/danielcamposramos/cgm-zig/releases/tag/0.17.1%2Bcgm.9d2a2eb5e9). The compiler inputs are fixed at `9d2a2eb5e909f28c2500b14b901efb7ce46f71c5`. The tag includes the final cancellation check and release records. In a clone, verify that both describe the same compiler with the following commands.

```sh
git merge-base --is-ancestor 9d2a2eb5e909f28c2500b14b901efb7ce46f71c5 HEAD
git diff --exit-code 9d2a2eb5e909f28c2500b14b901efb7ce46f71c5 -- \
  CMakeLists.txt cmake src stage1 tools lib test build.zig bootstrap.c build.zig.zon
```

The base import is `9867625457c36c916f0414c04d0c4758eecb1e04`. The four upstream inputs used in this release were checked against the [official download index](https://ziglang.org/download/index.json) and the signatures published on the [Zig downloads page](https://ziglang.org/download/).

| Input | SHA-256 |
|---|---|
| [Source](https://ziglang.org/download/0.17.1/zig-0.17.1.tar.xz) | `1e89bf06610b769a8c77676c6c8d54b093a0db60f4891f2f91014829012f0e24` |
| [Bootstrap](https://ziglang.org/download/0.17.1/zig-bootstrap-0.17.1.tar.xz) | `58c099060ad9237496c7e7f57235d9eb9e5a3713e7df5f90d8ccc06391a359dd` |
| [Linux driver](https://ziglang.org/download/0.17.1/zig-x86_64-linux-0.17.1.tar.xz) | `3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a` |
| [Intel Mac driver](https://ziglang.org/download/0.17.1/zig-x86_64-macos-0.17.1.tar.xz) | `9af07b20319fbd0c92ee46ad23e81d6a782b1aaea2cfb8dcbff35f1d2c7ddbb7` |

The public key on Zig's page authenticates the upstream inputs. For the EchoSystems packages use the separate checksums on the release.

## Local paths

Run the shell commands in a Bash session from the repository root. Use `set -euo pipefail` so a failed check stops the session. These paths keep reusable caches in one build directory. A compiler's own `lib`, the library it uses to build the fork and the library installed in the result have distinct roles. The native driver must be the unmodified 0.17.1 driver for the current host. Set `UP` to its absolute path.

```sh
B="$PWD/build-0171"
export ZIG_GLOBAL_CACHE_DIR="$B/global" ZIG_LOCAL_CACHE_DIR="$B/local" TMPDIR="$B/tmp"
mkdir -p "$ZIG_GLOBAL_CACHE_DIR" "$ZIG_LOCAL_CACHE_DIR" "$TMPDIR"
unset ZIG_LIBC ZIG_LIB_DIR
test "$("$UP" version)" = 0.17.1
```

## Static LLVM, Clang and LLD

We built the two dependency prefixes on Linux. The host had CMake, Ninja and native LLVM and Clang tools at **22.1.8**. The Zig bootstrap archive supplies the target sources including zlib and zstd. The adaptation below uses those installed host generators and the upstream Zig driver. It keeps the bootstrap's target library commands intact. It stops before the bootstrap builds its bundled compiler.

Extract `zig-bootstrap-0.17.1.tar.xz` under `$B` and run this once per target. The same prefix must reach the native build for that target. Avoid spaces in the Linux bootstrap working directory since the upstream script expands some paths without quoting.

```sh
export UP
BOOT="$B/zig-bootstrap-0.17.1"
test "$(llvm-config-22 --version)" = 22.1.8
test -x /usr/lib/llvm-22/bin/clang-tblgen
test -x /usr/lib/llvm-22/bin/llvm-tblgen
sed -e '/^# First build the libraries/,/^# Now we have Zig as a cross compiler/d' \
    -e '/^# Finally, we can cross compile Zig itself/,$d' \
    -e 's|^ZIG=.*|ZIG="$UP"|' \
    -e 's|$ROOTDIR/out/host/bin/|/usr/lib/llvm-22/bin/|g' \
    -e 's|$ROOTDIR/out/build-llvm-host/bin/|/usr/lib/llvm-22/bin/|g' \
    "$BOOT/build" > "$B/deps-only.sh"
grep -q 'LLVM_TABLEGEN="/usr/lib/llvm-22/bin/llvm-tblgen"' "$B/deps-only.sh"
grep -q 'CLANG_TABLEGEN="/usr/lib/llvm-22/bin/clang-tblgen"' "$B/deps-only.sh"
target=x86_64-linux-musl
# For the Intel Mac prefix use target=x86_64-macos-none instead.
(
    cd "$BOOT" || exit 1
    export CMAKE_GENERATOR=Ninja CMAKE_BUILD_PARALLEL_LEVEL=6 CMAKE_POLICY_VERSION_MINIMUM=3.5
    bash "$B/deps-only.sh" "$target" baseline
)
prefix="$BOOT/out/$target-baseline"
```

The job count is a host resource decision. We used six jobs for Linux and seven for the Mac libraries. The target headers and archives travel together. Our Mac transfer used a tar stream of the `x86_64-macos-none-baseline` directory, with SHA-256 checked before extraction.

## Compiler and library on the target host

Set `target` and `prefix` on each build host. Use `x86_64-linux-musl` on Linux or `x86_64-macos-none` on Intel macOS. A Mac with the command line tools installed can use `xcrun --show-sdk-path` to locate its SDK. We built from a directory with spaces on the Mac.

```sh
"$UP" build --zig-lib=lib --prefix "$B/standalone" --search-prefix "$prefix" -j3 \
  -Dtarget="$target" -Dcpu=baseline -Doptimize=safe -Dstrip \
  -Dversion-string=0.17.1+cgm.9d2a2eb5e9 \
  -Dlog -Ddebug-extensions -Dno-langref \
  -Dmachine-tree="$B/mtree" -Dmachine-lines=keep \
  -Duse-llvm=true -Dstatic-llvm --summary all
z="$B/standalone/bin/zig"
test "$("$z" version)" = '0.17.1+cgm.9d2a2eb5e9'
"$z" env
```

The version override identifies this exact source. For different code, omit it in a Git checkout so the build derives its identity. For an unpacked source tree without Git metadata the fallback suffix is `+cgm.source`.

`safe` keeps runtime safety checks. `-Dstrip` omits the distributed compiler's own debug symbols. `-Ddebug-extensions` enables diagnostic context and `-Dlog` makes opt-in debug scopes available. Applications still choose their own optimization and debug settings. `-Duse-llvm=true` selects the backend for compiling the compiler. `-Dstatic-llvm` brings the LLVM backend into the resulting executable. Check both roles separately.

The renderer reads the commented `src` and `lib`, verifies the token stream and writes generated material below the specified output. The original sources remain authoritative. `keep` preserves line numbers. `compact` records a source-line table. Both modes store the path needed for diagnostics. Never distribute a build machine's rendered tree in place of the installed library. The upstream installation step excludes several test data extensions and empties selected test files. Preserve its `bin/zig` and `lib/zig` layout.

## Native Debian bootstrap with system LLVM

This is a second build route for diagnosis. Install matching LLVM, Clang and LLD development files, including the C++ link libraries. We used `llvm-config-22`, `libclang-22-dev` and `liblld-22-dev`. When the initial driver mistakes a forwarding header in `/usr/include` for the owner of all target headers, inspect `"$UP" libc`. If the include roots are identical and a native link cannot find `asm/types.h`, replace only the system-specific include path for the bootstrap. The section below assumes a GCC target whose multiarch headers are present.

```sh
archdir="/usr/include/$(gcc -print-multiarch)"
test -f "$archdir/asm/types.h"
"$UP" libc | sed "s|^sys_include_dir=.*|sys_include_dir=$archdir|" > "$B/native-libc.txt"
export ZIG_LIBC="$B/native-libc.txt"
cmake -S . -B "$B/system" -G Ninja \
  -DZIG_VERSION=0.17.1+cgm.9d2a2eb5e9 \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DZIG_RELEASE_SAFE=ON \
  -DZIG_STATIC_LLVM=OFF -DLLVM_CONFIG_EXE=/usr/bin/llvm-config-22 \
  -DZIG_TARGET_MCPU=baseline \
  "-DZIG_EXTRA_BUILD_ARGS=-j3;-Ddebug-extensions;-Dlog;-Dmachine-tree=$B/system-tree;-Dmachine-lines=keep;-Dno-langref"
ninja -C "$B/system" -t commands | grep -- '-Doptimize=ReleaseSafe'
ninja -C "$B/system" -j3
unset ZIG_LIBC
"$B/system/stage3/bin/zig" version
"$B/system/stage3/bin/zig" libc
```

The CMake build type and Zig safety setting have separate owners. Check the generated stage-three command. A CMake build type named `ReleaseSafe` on its own can select Zig's fast mode. The diagnostic build retains symbols. Keep the Debian libc override away from cross compilation and release tests.

## Verify the result

Use the installed compiler from each unpacked archive and a matching checkout. Start with `unset ZIG_LIBC ZIG_LIB_DIR`. Python controls use the standard library. The ELF controls also need Clang and LLVM 22 tools on x86-64 Linux. The AArch64 ABI check uses `qemu-aarch64`. The native Mac checks use Apple Command Line Tools. The compiler is a Zig program.

```sh
python3 -B partner_tools/verify_install.py --revision 9d2a2eb5e909f28c2500b14b901efb7ce46f71c5 --prefix "$B/standalone"
python3 -B partner_tools/report_controls.py --zig "$z"
python3 -B partner_tools/maker_controls.py --zig "$z"
python3 -B partner_tools/nested_runtime.py --zig "$z"
"$z" test -j3 -Odebug partner_tools/fixtures/threaded_reserve.zig
"$z" test -j3 -Osafe partner_tools/fixtures/threaded_reserve.zig
python3 -B partner_tools/graph_replay.py --zig "$z"
python3 -B partner_tools/c9_p2_controls.py --run "$z"
python3 -B partner_tools/const_signature_oracle.py --zig "$z" --out "$B/signatures"
"$z" build-exe -j2 --dep LineMap -Mroot=tools/machine_tree.zig \
  -MLineMap=src/LineMap.zig -femit-bin="$B/renderer"
python3 -B partner_tools/machine_tree_controls.py --renderer "$B/renderer"
if test "$(uname -s)" = Linux; then
  python3 -B partner_tools/dwarf_declarations.py --zig "$z"
  python3 -B partner_tools/dwarf_address.py --zig "$z"
  python3 -B partner_tools/aarch64_abi.py --zig "$z"
  (ulimit -c 0; python3 -B partner_tools/source_locations.py --renderer "$B/renderer" --zig "$z")
elif test "$(uname -s)" = Darwin; then
  python3 -B partner_tools/dwarf_declarations.py --zig "$z" --macho
fi
"$B/renderer" --out "$B/mtree" --mode keep --check
```

For a downloaded package, replace the install prefix with its unpacked directory and pass the published executable hash to `verify_install.py` using `--compiler-sha256`. This checks the manifest, file set and installed library against the named commit, without executing the compiler. Verify the archive checksum before extraction. The library comparison needs a clone containing the compiler commit.

The final command checks a tree already rendered by the local build. Use `--verify` to create a fresh test output first when qualifying a downloaded compiler. The source-location controls intentionally exercise failures in child processes. We ran them on Linux. The C9 control for allocation failures reads `lib` relative to its fixtures. To check the archive independently of the checkout, run the C9 command with only `partner_tools/c9_p2_controls.py` and `partner_tools/fixtures/c9_p2` in a test directory and a symlink at `lib` pointing to the unpacked `lib/zig`. A missing line map on ordinary authored Zig source is normal. A present, damaged map must produce a diagnostic.

On Linux inspect `readelf -d` and `readelf -l` on the delivered executable. On the Mac inspect `otool -L` and run the Mach-O fixtures. Native execution matters because the loader can reject a successfully linked program. [Release evidence](RELEASE_0.17.1.md) describes the scope of the checks.

## Compare the compilers

[The graph comparison](../../partner_tools/graph_compare.py) uses the same generator as the replay. Use a quiet machine on AC power. Do not run another build alongside the measurement. Set `z` to the absolute path of this release’s executable and `UP` to the absolute path of the official driver. An installed package is enough to run a two-compiler comparison.

```sh
python3 -B partner_tools/graph_compare.py --mode check --cycles 3 \
  --zig "official=$UP" --zig "fork=$z"
```

For a closer comparison, build unmodified Zig with the same optimization mode, static dependency prefix and diagnostics. Set `S` to the absolute path of the unpacked, verified **Zig source**. Reuse the native `prefix` and `target` above. The following commands describe the Intel Mac control. The version suffix distinguishes the local control from a distribution.

```sh
(
  cd "$S"
  "$UP" build --zig-lib=lib --prefix "$B/upstream-comparison" \
    --search-prefix "$prefix" -j3 -Dtarget=x86_64-macos-none \
    -Dcpu=baseline -Doptimize=safe -Dstrip -Dversion-string=0.17.1+control.safe \
    -Dlog -Ddebug-extensions -Dno-langref -Duse-llvm=true -Dstatic-llvm --summary all
)
control="$B/upstream-comparison/bin/zig"
for mode in check llvm; do
  python3 -B partner_tools/graph_compare.py --mode "$mode" \
    --zig "official=$UP" --zig "rebuild=$control" --zig "fork=$z"
done
python3 -B partner_tools/graph_compare.py --mode self --cycles 6 --zig "fork=$z"
```

The Mac’s `/usr/bin/time -l` and GNU time on Linux report different units for peak memory. The script converts both to bytes. Wall time covers one compiler invocation including its timing wrapper. CPU time sums user and system time. Graph generation, a deliberately missing edge, program execution and file checks run outside that interval.

`check` selects `-fno-llvm -fno-emit-bin`. It requests compilation without binary output. `llvm` selects `-fllvm`. `self` selects `-fno-llvm` for x86-64. Each executable must run successfully and print the predicted integer. Every measured round changes one shared input for all the compilers. The driver rotates the order so that every compiler gets the same number of turns in each position. With three compilers one cycle contains six rounds. With one compiler each cycle gives one round.

The driver prints the receipt directory. Read `result.json` for identities, response hashes, trial order, individual values and the summary. Turn zero is the warm-up and is excluded from the summary. An interrupted or failed comparison can leave partial logs. Require the completed result and confirm the expected sample counts before quoting a comparison. A run on another project needs its own measurements.

### Isolating the worker reservation

The [worker plan](../../src/ThreadPlan.zig) chooses a worker budget and a partition count independently.
A transition comment above [setThreadLimit](../../src/main.zig#L6556) still describes the earlier equal-count design.
Use the plan and the printed values for this version.
For example, `-j3` requested three workers on both release hosts.
The Mac chose four partitions from four physical cores.
The Linux host chose eight from six physical cores.

To repeat the scheduler comparison, set `previous` to a native compiler built at [a58c906106](https://github.com/danielcamposramos/cgm-zig/commit/a58c906106610590fd047aa3dca1cb363b300fee) with the same options and its own version suffix.
Keep its installed library with it.
The new [fixture](../../partner_tools/fixtures/threaded_reserve.zig) in the release source exercises the old library too.
That older build should fail the claimed-slot and cancellation tests. The other two tests should pass.
This test checks the worker that took the task, independently of elapsed time.

Use the following commands to replay the paired and four-compiler runs. The job counts in the second loop cover the worker setting under investigation and this Mac's physical and logical counts. The script runs each program and refuses an incorrect result. Retain the complete receipt from each invocation.

```sh
for trial in check-3 check-1 check-4 check-2 llvm-3 self-3; do
  python3 -B partner_tools/graph_compare.py --mode "${trial%-*}" --jobs "${trial#*-}" --cycles 3 \
    --zig "previous=$previous" --zig "corrected=$z" || exit 1
done
for trial in check-3 llvm-8 check-4 llvm-3 check-8 llvm-4; do
  python3 -B partner_tools/graph_compare.py --mode "${trial%-*}" --jobs "${trial#*-}" --cycles 3 \
    --zig "official=$UP" --zig "rebuild=$control" \
    --zig "previous=$previous" --zig "corrected=$z" || exit 1
done
```

### Checking the build runner cache

Several commands, including `zig libc` and `zig build`, use [Maker](../../lib/compiler/Maker.zig). On first use the [driver](../../src/main.zig#L373) may have to compile this program. Keep a persistent global cache. Run `ZIG_VERBOSE_CMD=1 "$z" libc` twice from different working directories and examine the path ending in `/maker` in each command trace. Compare the file identity, modification time and digest as well as the discovered include directories. A cache hit for this tool says nothing about which application modules a later build will have to recompile.

## Packaging verified native installs

The packager runs on Linux with Python 3.10 or newer, Git, xz, binutils and `llvm-objdump-22`. It reads the executable as data. Record its SHA-256 on its native test host (`sha256sum` on Linux or `shasum -a 256` on macOS). Move the qualified installation, including `bin/zig` and `lib/zig`, to the packaging host and verify the transfer. Supply that independently recorded hash as `native_sha`. Set `install_prefix` to the installation directory and `platform` to `x86_64-linux-musl` or `x86_64-macos`. The latter is the archive label for the `x86_64-macos-none` build. Use the verified bootstrap source for notices.

```sh
mkdir -p "$B/packages"
python3 -B partner_tools/package_release.py \
  --revision 9d2a2eb5e909f28c2500b14b901efb7ce46f71c5 \
  --platform "$platform" --prefix "$install_prefix" \
  --compiler-sha256 "$native_sha" --bootstrap "$BOOT" \
  --out "$B/packages" > "$B/$platform.json"
cat "$B/$platform.json"
```

The command derives the stable version from the source, rejects unexpected library files, checks the target binary format and records the release identity in the package. Pass `--forbid-path` for each additional private path to reject in the executable. The archive uses the compiler commit timestamp, sorted names, numeric ownership and fixed modes. The command refuses an existing archive. A partial file is diagnostic material. Only a successful compression, full xz check and stream comparison yield the named archive. Repeat native checks on the unpacked result.

Run `python3 -B -m unittest discover -s partner_tools -p 'test_*release.py'` for the construction controls. Use `verify_install.py` separately after unpacking. Archive checks alone cannot establish whether an executable can load or whether the compiled programs behave correctly.
