# llama-cpp

## A word of thanks

This fork exists because of the **[Fedora](https://fedoraproject.org/)** community — thank you for building and maintaining the day-to-day desktop and server OS this package runs on. Without your work, none of this would exist.

## What this is

A personal fork of the Fedora `llama-cpp` RPM package. It packages Facebook's [`llama.cpp`](https://github.com/ggml-org/llama.cpp), the ggml-based inference engine, as RPMs for Fedora, with local modifications layered on top of upstream Fedora.

Two things drive these changes:

1. **CUDA support** — enabling the CUDA GPU backend (`libggml-cuda`) so you can run inference on NVIDIA GPUs.
2. **Modular GPU backends** — instead of bundling every optional backend into one monolithic package, each GPU backend ships as its own top-level RPM.

For build details see [`llama-cpp.spec`](./llama-cpp.spec). This page focuses on how to keep the fork in sync with upstream.

## Pre-built RPMs

Pre-built RPMs from the package are available at some point in time (not every Fedora release): <https://enricotagliavini.github.io/repositories/ai-custom-infra/>.

If you don't need a specific version or want to build locally, follow the change carry-over workflow below.

## Split packages for each ggml backend

| Package | Contents |
| --- | --- |
| `llama-cpp` | Meta-package: pulls in the base runtime only |
| `llama-cpp-base` | CPU runtime libraries + CLI tools |
| `llama-cpp-rocm` | ROCm (AMD) backend — `libggml-hip` |
| `llama-cpp-vulkan` | Vulkan backend — `libggml-vulkan` |
| `llama-cpp-cuda` | CUDA (NVIDIA) backend — `libggml-cuda` |

The GPU backends are **optional add-ons**: unlike upstream Fedora (where the meta package force-installs every backend), `llama-cpp` here requires only `llama-cpp-base`, so installing it never drags in GPU backends you don't have. Install the backends you need explicitly.

Each backend is toggled at build time by a `%bcond` at the top of the spec (new `%bcond <name> <default>` syntax): `vulkan` and `rocm` (x86_64 only) default **on**, `cuda` defaults **off** (no `cuda-toolkit` in Fedora 45 yet), `dl_backend` (the dynamic backend dispatch the split relies on) defaults **on**. Override with e.g. `--with cuda` or `--without vulkan`.

## Change carry-over workflow

Upstream Fedora keeps moving, so our patches eventually drift out of date. To stay in sync without hand-resolving merge conflicts, we use a **layered repo**:

- `fedora-src/` is a **pristine** copy of the Fedora source, pinned as a git submodule. Never edit its files directly — bumping the version means advancing this pointer, which you do through `sync.sh`.
- `patches/` holds **our** changes as patch files. This is the single source of truth for "what we changed."
- The working tree you see is those two things combined: `fedora-src/` + `patches/` applied on top.

### Happy path — syncing with upstream

To fetch the latest Fedora and re-apply our patches:

```bash
./tools/sync.sh
```

In a clean state this runs automatically end to end:

1. Fetches the Fedora source `rawhide` branch and moves the submodule pointer to the new tip.
2. Re-materializes the working tree from Fedora's tracked files.
3. Re-applies every patch in `patches/`.
4. Commits the delta (submodule pointer + regenerated patches) and prints a reminder to push — pushing is **not** automatic.

When nothing upstream touched any file our patches rely on, that's the whole story.

### When `sync.sh` fails

If one of our patches no longer applies after an upstream change, `sync.sh` stops immediately **without committing**, so the submodule advance is discarded. It writes a structured failure report to `tools/.sync-failure.json`, which tells you exactly which patch failed on which hunk, what the new upstream context looks like around it, and how to fix it. Then regenerate just that patch against the updated upstream:

```bash
./tools/regen-patch.sh patches/0001-example.diff
```

This rebuilds the pre-patch baseline from current Fedora plus your surviving patches, diffs it against your edited working tree, and rewrites only the stale patch — leaving everything else untouched. Adjust the generated patch to match what you actually intended, then re-run `sync.sh`. Only the failing patch changes; surviving patches are never touched, so other drift stays isolated and reviewable.

### Creating a patch that didn't exist before

Some changes have no upstream equivalent — CUDA tooling, splitting a backend, etc. For those, edit the working tree as usual, then generate the patch so it stays isolated:

```bash
./tools/regen-patch.sh patches/0001-example.diff --to /tmp/p   # inspect the output in /tmp/p first
mv /tmp/p/0001-example.diff patches/                            # move it into place once satisfied
```

`regen-patch.sh` diffs current Fedora + your surviving patches against your edited working tree and writes one patch per file that differs. It numbers patches stably (e.g. `0001-llama-cpp.spec.diff`) across runs and never clobbers your in-progress edits. Commit the new patch together with any bumped submodule pointer in one go — and remember that `fedpkg build` refuses to run unless the tree is clean and everything is pushed, so commit **and** push after `sync.sh`.