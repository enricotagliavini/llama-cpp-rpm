# AGENTS.md — llama-cpp RPM fork

This file documents this repository so contributors (including future sessions of
the assistant) understand what it is, how it is laid out, and the goals guiding
the work. It is a living document — update it as the modularity and CUDA work
progresses.

## What this repository is

A **personal fork of the Fedora `llama-cpp` RPM package** (a Fedora dist-git
repository). It packages Facebook's `llama.cpp` (the ggml-based C/C++ inference
engine) as RPMs for Fedora, with a few local modifications on top of Fedora.

- **Fedora source (pristine, pinned):** Fedora dist-git `llama-cpp` at
  `https://src.fedoraproject.org/rpms/llama-cpp`, checked out as a **git
  submodule** at `fedora-src/`. It is pristine — we never edit its files
  directly; we only move the submodule pointer to a new commit.
- **Our changes:** stored as patch files in `patches/`; the **root working
  tree** = `fedora-src/` + `patches/` applied, and that is what is committed.
- **Personal / home repo:** GitHub `enricotagliavini/llama-cpp-rpm` (git remote
  `origin`).
- **Current Fedora version carried:** reflected in the `Version:` field of the
  spec (mirrors the submodule's pinned commit); `Release:` uses `%autorelease`.

## North-star objective

Carry **Fedora changes over as easily as possible** while adding the local
work. Two concrete local goals:

1. **Modularity** — package the optional GPU backend libraries (`libggml-hip`,
   `libggml-vulkan`, `libggml-cuda`) as **separate top-level RPM packages**
   instead of bundling all backends into a single `llama-cpp` package.
2. **CUDA support** — add the CUDA GPU backend. (Partially present today; still
   being made modular.)

Fedora changes should be pulled in and our local changes re-applied without
friction — our diffs should stay isolated and reviewable against current
Fedora.

## Repository layout (fmf dist-git, `.fmf/version = 1`)

- `fedora-src/` — the **pristine Fedora source git submodule** (pinned to a
  commit). We never edit its files directly. Moving this submodule pointer is
  how we "carry over" a new version.
- `patches/` — our own patch files. **The canonical, reproducible record of
  "our changes";** the root working tree is derived from `fedora-src/` +
  `patches/`.
- `llama-cpp.spec` — the package spec. Currently a **single package** that
  bundles the CPU code plus all optional backends, gated with `%if` /
  `%bcond_with`. This is the starting point for the modularity refactor.
- `sources` — **not tracked in this repo** (removed as unused). Upstream Fedora
  still tracks it (the SHA512 of the source tarball), so `sync.sh` re-materializes
  it into the root on every run; `.gitignore` keeps it out of the tree and
  `sync.sh`'s `DISTGIT_FILES` deliberately omits it. The spec's `Source0` fetches
  the tarball from the upstream URL at build time.
- `.fmf/` — fmf (Fedora Metadata) files: currently just `version`.
- `plans/` — tmt plans (e.g. `plans/full.fmf`, which runs the Fedora test
  suite). The **build/test automation** is separate from the
  **change-carry-over workflow** described below.
- `README.md` — short package description.

## Remotes (push/fetch rules)

This repo keeps `main` as its working branch. There is only **one** git remote:

- `origin` — **push to this repo** (your home repo, `enricotagliavini/llama-cpp-rpm`); this is where commits land.

The Fedora source is **not** a remote — it is the pristine `fedora-src/` submodule (see "Repository layout"), whose remote URL is fetch-only. The submodule tracks its own `rawhide` branch (Fedora's main development line); **bumping the version means running `./tools/sync.sh`** (which fetches `rawhide` and advances the pointer), never by moving the pointer by hand or by pushing to a Fedora remote.

- **The submodule pointer is a commit.** `./tools/sync.sh` advances it; commit the pointer change together with any regenerated patches — do not leave it uncommitted (fedpkg's dirty-check would fail; see "fedpkg / git interaction").

## Build backends (current, single-package state)

All backends are folded into one package, switched on/off via spec macros:

- **ROCm / HIP** — `%bcond_with rocm`, enabled only on non-x86_64 (AMD GPUs);
  sets `GGML_HIP`, a restricted `rocm_gpu_list` (excludes `gfx1250`).
- **Vulkan** — `%bcond_without vulkan` (OFF by default; enable with `--with
  vulkan`); sets `GGML_VULKAN`.
- **CUDA** — `%bcond_without cuda` (OFF by default; enable with `--with cuda`);
  sets `GGML_CUDA`, `cuda-toolkit` BuildRequires,
  `CMAKE_CUDA_COMPILER=/usr/local/cuda-13.5/bin/nvcc`.

These `%if` gates and the `%files` backend sections are the reference points for
the modularity refactor.

## Modularity plan (decision: separate top-level packages)

Target architecture — each backend becomes its own top-level RPM. The base
package installs the CPU-only artifacts; backend packages depend on the base.

| Package | Contents |
| --- | --- |
| `llama-cpp` | Base: CPU library (`libggml`/`libggml-base`/`libggml-cpu`), `libllama*`, CLI tools. |
| `llama-cpp-hip` | ROCm/HIP backend (`libggml-hip`) + its BuildRequires + runtime deps. |
| `llama-cpp-vulkan` | Vulkan backend (`libggml-vulkan`) + deps. |
| `llama-cpp-cuda` | CUDA backend (`libggml-cuda`) + deps. |

Each backend package requires the base package so its library is usable.

## Change-carry-over workflow (chosen: patch-based / layered repo)

### TL;DR — do this
- **Bump / carry over changes:** `./tools/sync.sh` (optionally `./tools/sync.sh "msg"`).
  - Happy path: fetch `rawhide` → advance the submodule → **re-materialize the root** → re-apply `patches/` → commit. It never pushes; it prints a reminder.
  - Stale patch: it **stops without committing** and writes `tools/.sync-failure.json`. Go to "Regenerate a stale patch".
- **Regenerate a stale patch:**
  1. Edit the working tree to the new intent (at this point `fedora-src` is already at the new commit and the stale patch was **not** applied, so your edits sit on pristine upstream + the surviving earlier patches).
  2. `./tools/regen-patch.sh patches/0001-llama-cpp.spec.diff` (rewrites that patch in place; `--to /tmp/p` stages the result elsewhere for inspection).
  3. `./tools/sync.sh` — confirm the regenerated patch(es) apply cleanly, then commit + push.
- **Always commit the submodule pointer + regenerated patches together**, and push manually (`sync.sh` never pushes). See "fedpkg / git interaction".
- **After every sync/carry-over, review the resulting patches** (see "Review patches after a carry-over" below) before committing.

### Review patches after a carry-over
`sync.sh` only proves the patches still *apply* — it does not judge whether they
are still *needed* or *minimal*. After updating and carrying over upstream
changes, always review and check the applied patches:

- **Minimize patch content:** re-read each patch against the new upstream and
  strip anything no longer required — hunks upstream now does natively,
  workarounds for bugs fixed upstream, or leftovers from older Fedora versions.
  If a patch's intent is fully covered by upstream, drop it.
- **Stay faithful to upstream's process and methods:** prefer upstream's own
  mechanisms (spec macros, `%bcond`/`%if` gates, CMake options, packaging
  conventions) over local reinventions; if upstream changed how something is
  done, adapt our patches to the new upstream way instead of keeping the old
  approach working through a parallel local path.
- **Check, don't assume:** after trimming, re-run `./tools/sync.sh` (or at
  least the quick sanity checks, e.g. `fedpkg srpm`) to confirm the reduced
  patch set still applies and builds.

Objective: keep `patches/` as small and upstream-aligned as possible, so every
carry-over is frictionless and our local changes stay isolated and reviewable.

### Mental model — why it's laid out this way
**Layered repo:** `fedora-src/` is a **pristine Fedora source git submodule** (never edited directly). `patches/` is the **canonical, reproducible record of "our changes."** The root working tree = *copies* of `fedora-src/`'s tracked files + `patches/` applied on top — and that is what we commit. `patches/` is the source of truth; the committed tree is derived from it.

- The Fedora version is tracked by the **submodule pointer**, not by repo commits — so our history stays isolated and reviewable against the submodule's own branch: `git -C fedora-src diff <base>..<branch>`.
- `tools/sync.sh`'s **re-materialize** step refreshes the unmodified copies on every sync, so unmodified files stay fresh only if you sync through the loop — **not** by moving the submodule pointer by hand.

**Don't:** edit `fedora-src/` files directly · move the submodule pointer by hand · commit a root-tree snapshot that wasn't produced by `tools/sync.sh` (a bare `git submodule update --remote fedora-src` moves the pointer but leaves the root's unmodified files stale).

**Why patch-based:** it converts stale-patch recovery into "regenerate a diff" rather than resolving a conflict, which keeps the loop automatable. The only thing it can't automate is the *semantic* call on what a stale patch should say when Fedora genuinely changed something — the structured failure report (below) makes that edit as trivial as possible.

### Tools
| Script | Role |
| --- | --- |
| `tools/sync.sh` | **Forward sync + fail-fast reporter.** Fetch `rawhide` → advance submodule → re-materialize root → re-apply `patches/` (sorted) → stage the explicit delta (submodule pointer + dist-git root files + `patches/`) → commit. Never pushes. On a stale patch it writes `tools/.sync-failure.json` and stops without committing. Internals: its header comment. |
| `tools/regen-patch.sh` | **Regenerate a stale patch** from the edited working tree; self-verifies before you commit. Internals: its header comment. |

Run `sync.sh` to sync, `regen-patch.sh` to fix what it flags. Don't hand-edit `patches/` to carry a bump — regenerate so the patch stays a clean diff against the new upstream.

### Gotchas
- **Commit the pointer + patches together, push manually.** `fedpkg build` refuses a dirty or unpushed tree and builds from the pushed commit hash, not the working tree — see "fedpkg / git interaction".
- **Keep stray files out of the committed tree** (`.bak`/`.orig`/`.withcuda` spec copies, `cuda.patch`, etc.) — untracked files make `fedpkg build` fail — see "Work-tree helpers".
- **Patch hygiene to minimize staleness:** keep patches small and focused, version-guarded, free of hard line-number dependencies.
- **Editing the scripts only:** `git -C <dir> apply <patch>` resolves the *patch path* relative to `<dir>` (its own cwd), not the process cwd — so pass an absolute path to find the file (the patch's internal `a//b/` paths still apply correctly against `<dir>`'s tree). Both tool scripts must do this; `sync.sh` runs `git apply` **without** `-C`, so its `patches/…` paths resolve against the repo root.

### Deep dive (optional)
- **`sync.sh` internals:** 4 phases — (1) fetch + advance the submodule to the tip of `rawhide`, (2) re-materialize the root from pristine tracked files, (3) re-apply `patches/` in sorted order (`git apply`): a patch that applies forward is applied, one that only applies in reverse is skipped as already-applied, one that does neither is stale → the loop stops and writes the report, (4) stage via an **explicit** `git add` path list (never `git add -A`, so `deleteme/` is never staged) or report "up to date". The failure report records the patch, its target file, the new upstream commit, the `git apply` error, and `our_intent` (the patch itself), with steps to regenerate it.
- **`regen-patch.sh` internals:** reconstructs the **pre-patch baseline** in a temp dir (pristine upstream + every patch that sorts *before* the target, applied in order — deliberately **not** `HEAD`, which would double-apply the stale hunk), diffs it against your edited working tree **per tracked file** (one patch per differing file; files matching the baseline are skipped, so the common single-file case rewrites just one patch), then **self-verifies** by applying every generated patch to a fresh baseline copy and confirming the tree matches. Numbering is `<N>-<tracked-filename>.diff`; a file in a subdirectory is flattened into the name (`plans/full.fmf` → `0004-plans-full.fmf.diff`) but the real path is preserved in the patch's `a//b/` headers. `--to <dir>` writes elsewhere for inspection; without it each file rewrites its own patch in place (old patch still recoverable from git history).
- **Not chosen (for reference):** a golden-pair / diff-on-demand variant ("our changes" = `git diff fedora-src.golden ours.golden`, never stale) was considered but rejected — it needs a kept-updated golden pair and is less standard than the patch-based approach.

### fedpkg / git interaction (build tooling)

`fedpkg` (fedora's `rpkg` wrapper) interacts with git in ways that shape how we
commit. Verified against `rpkg` 1.70 / `fedpkg` 1.48:

- **`fedpkg build`** (submits a build): runs
  `check_repo(is_dirty=True, all_pushed=True)`. It **refuses** to run unless
  (a) the tree is clean — *including untracked files* (`git status
  --porcelain` shows nothing) — and (b) there are no unpushed commits. The
  failure is `… has uncommitted changes. Use git status to see details` /
  `There are unpushed changes in your repo`, and it suggests `--srpm` for
  local changes. **Critically, it never builds from the working tree** — it
  builds from the commit hash appended to `anongiturl`
  (`{anongiturl}#{commit_hash}`), which Koji clones. So a clean + **pushed**
  commit is mandatory.
- **`fedpkg srpm`** (local SRPM): runs `rpmbuild -bs` on the local spec +
  `sources/` and does **not** check the repo. This is the command to build from
  local / uncommitted changes.
- **`fedpkg test` / tmt** (`plans/full.fmf`, via `dist-git-source: true`): a
  separate build/test path that operates on the checked-out tree; it does not
  run fedpkg's dirty/push checks.

**Consequence for our model:** committing the working tree is harmless and,
for `fedpkg build`, required. When you bump the submodule and regenerate
patches, commit them *together* with the new submodule pointer. Keep stray
helper files out of the committed tree (commit, ignore, or delete them) —
untracked files make `fedpkg build` fail.

### Quick sanity checks (fast — no full compile)

Before a full build, use these quick checks to validate a spec or patch change.
They don't compile the sources, so they finish in seconds to a few minutes and
catch most mistakes — spec parse errors, `sources/` digest mismatches, stale
patches, and broken `%bcond`/`%if %{with}` gating — without waiting for a
compile.

- **`fedpkg srpm` — the go-to quick sanity check.** Runs `rpmbuild -bs` on the
  local spec + `sources/`. It does not check the repo and does not compile, but
  it *does* run `%prep`, so it also verifies that `patches/` apply cleanly and
  the `%prep` edits (the `sed` lines) run. Run it first for any spec or patch
  change: it catches spec-parse errors, `sources/` digest mismatches, and stale
  patches in one shot. (This is also the command to build a local SRPM of
  uncommitted changes — `fedpkg build` refuses to run on a dirty or unpushed
  tree; see "fedpkg / git interaction".)
- **`rpmbuild -bp` BuildRequires resolution** — rpmbuild resolves `BuildRequires`
  *before* `%prep`, so a dependency-check failure reveals whether `%bcond` /
  `%if %{with}` gating evaluates correctly (e.g. enabling a backend pulls its
  BuildRequires into the required list).

### Additional quick checks (optional)

For finer-grained validation without a full compile:

- **Per-backend gating** — override a `%bcond` from the CLI (no spec edit) and
  watch which `BuildRequires` appear: `rpmbuild -bp --with vulkan`,
  `rpmbuild -bp --with check`, `rpmbuild -bp --with cuda`. A missing or
  unexpected dependency proves the gate mis-evaluates.
- **Arch gating** — `rpmbuild -bp --target aarch64` exercises the `%ifarch x86_64`
  ROCm gate (ROCm flips ON off-x86_64) and `ExclusiveArch`; catches arch-gating
  bugs that x86_64 builds hide.
- **Dependency inspection** — after `fedpkg srpm`, `rpm -qpR <srpm>` lists the
  SRPM's resolved Requires/BuildRequires in seconds (and `rpm -qpi <srpm>`
  checks emitted metadata).
- **Fastest path** — `rpmbuild -bp --nodeps` skips dependency resolution and
  validates only `%prep` + patch application when deps aren't the question.

### Full build for testing (expensive — confirm first)

A **full build + test** (e.g. `fedpkg test` / tmt `plans/full.fmf`, or a real
`rpmbuild`/mock run that actually compiles the backends) takes a **very long
time** — it compiles the entire `llama.cpp` tree, including every optional GPU
backend (`libggml-cuda`, `-hip`, `-vulkan`) with their CUDA/HIP/ROCm
toolchains.

**Rule:** never attempt a full build for testing on your own initiative. Always
get explicit user confirmation first. Use the quick sanity checks above instead
when you only need to validate a spec or patch change.

A full compile is only justified when you need to exercise `%cmake` / `%files`
gating or actually run the tests.

### Work-tree helpers

Helper spec copies (`llama-cpp.spec.bak`, `llama-cpp.spec.orig`,
`llama-cpp.spec.withcuda`) and untracked files (e.g. `cuda.patch`) exist for
transient work. They are **not** part of the patch set: keep them out of the
committed tree (commit, ignore, or delete) so `fedpkg build`'s dirty-check
passes and they don't muddy the canonical `patches/`.

## Conventions

- **Indentation in `tools/`: 4 spaces** (tabs also acceptable, but stay
  consistent — 4 spaces is the default). Every shell script under `tools/`
  (`sync.sh`, `regen-patch.sh`) is indented with 4 spaces; keep it that way and
  do not fall back to 2-space. 4 spaces keep `git diff` readable and avoid
  tab-width drift between editors.
- Keep our local changes **isolated and reviewable** against current Fedora —
  diff inside the submodule against its own branch, e.g. `git -C fedora-src diff
  <base>..<branch>`.
- Do not push to the Fedora source (the `fedora-src/` submodule); push only to
  `origin`.
- Bumping the Fedora version means running `./tools/sync.sh`, which advances the
  submodule (and with it the spec's `Version:`) to the latest rawhide commit.
  The `sources` digest file is no longer tracked here (see layout above), so
  there is no digest to update by hand.
- See `AGENTS.md` here first for repo context; the spec itself for build details.
