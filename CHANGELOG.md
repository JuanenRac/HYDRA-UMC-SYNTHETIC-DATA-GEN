# Changelog

All notable changes to this project are documented here.

## [Unreleased]

### Fixed

- Rotation and perspective effects are refused together with `--servoing-config`, which kept the poses of the image before the effect; a part covered by a person no longer has a pose, and `verify` checks each pose against a labelled box.
- The class numbers are the same for every dataset of one catalogue, whichever parts a run draws, and every part of the Ultralytics COCO layout has the categories of the model.
- Finding what is visible no longer needs memory for every pair of components, and a TFRecord is written one image at a time; the size limit counts the second copy of the images.
- `verify` checks every delivered file against its checksum in the manifest and reads the TFRecord files.

## [0.2.0] - Tests of the label solver at its limits

### Added

- A screenshot of the command line in the README, in the eight languages, from a real run with made-up sample data.

### Tests

- The independent solver of the labels is tested at its exact limits: the inclusive overlap threshold, boxes that only touch a zone, a box of exactly 2 pixels and the half pixel that may overhang the image, a pose projected exactly onto the edge of the image, booleans and non-finite numbers in boxes, overlaps, poses and camera, JSON that is not an object, labels without a final newline, and a missing or broken manifest.

### Changed

- The README files in the eight languages state the current number of automated tests, 486.
- The lock of the shared tools records the current text of `tools/status_lights.py` and `tools/universal_readme_check.py`.
- The name and e-mail of the author are now in the file headers.

## [0.1.9] - Current shared tools and README, no scheduled workflows

- **The shared project tool is refreshed:** `doctor` counts a CHANGELOG note written right under the version heading, and the ecosystem release check reports a clear problem when `repositories` is not a list.
- **The README is regenerated from its source:** the iOS app is listed as SwiftUI in the related repositories, in the eight languages.

- **The shared tool lock no longer names the removed workflow:** `tools/shared_tools.lock.json` drops `dashboard-dispatch.yml`, which is not part of the repository any more.

- **No workflow runs on a timer any more:** the scheduled triggers (and the notice sent to the central dashboard, where there was one) are removed, so GitHub Actions only works on the software of this repository when it changes or when a person starts it.

## [0.1.8] - Hardening and fixes

- **A number too large for a float is refused instead of failing with an overflow:** every check of a finite number now goes through one helper, and a test keeps `math.isfinite` from being called anywhere else in the package.

- **The coverage floor of the tests follows the measured value:** it goes from 91 to 93 percent, so a drop in the coverage of the tests is caught by the CI.

- **The reading of the part catalogue is covered by tests of what it refuses:** the polygons and their holes, binary and ASCII STL files (no triangle, too many, a vertex that is not finite, a file whose size does not match), a part file outside the folder of the catalogue, and every setting of the catalogue.

## [0.1.7]

- **An independent solver for the labels of a scenario dataset, and the parity of the seeds:** `verify --oracle` solves every episode of `zones.json` and `poses.json` again with its own arithmetic (the overlap and action of each image from the boxes and zones, the quaternion of each pose from its roll, pitch and yaw, the part in front of the camera and inside the image) and fails on a label it cannot reproduce; a dataset the generator wrote agrees with it on every episode. `generate --seed-parity even|odd` keeps the seeds of a training run and an evaluation run apart (a `--seed` of the other parity is refused, a drawn one is moved to the parity). `generate --oracle-filter` (off by default) solves every servoing and safety episode again while generating and leaves out, image included, the ones the solver cannot reproduce (the names of the rest keep their numbers, so they can still be made again; the manifest records how many were left out). The oracle also reads the YOLO boxes of every scenario (class known, at least 2 x 2 pixels, inside the image, as many as the manifest says). `tests/test_oracle.py` has 25 tests.

- **A dataset made with scenario files can be made again and compared:** the manifest records the checksum of each file (never a path) and `verify --regenerate` takes `--classes-from`, `--catalog`, `--servoing-config` and `--safety-config`; a different or missing file is named. Tests added.
- **"Same seed, same bytes" can be checked:** the manifest records `generator_version`, `image_format` and `seed_source` (`given` or `drawn`), and `verify --regenerate` makes every image again from the seed and names the ones that differ (with a note when the generator version is another). A dataset made with scenario files cannot be made again from its manifest and says so. Tests added.
- **A band of ambiguity for the safety labels:** with `ambiguous_below` in the safety config (absent by default), an overlap between it and `min_overlap` that would mean a stricter action is labelled `expected_action: "ambiguous"`, and the manifest counts those images. Test added.
- **The safety record (`zones.json`) is read from the boxes of the image that is saved:** with a safety config and the realism effects together, the rotation and the perspective moved the boxes of the people but the record kept the boxes and the overlaps of the scene before them, so a person near the overlap threshold could be labelled with the opposite expected action. The record is now made again from the boxes after the effects (a person that left the image is no longer in it). A dataset without realism is unchanged. Test added that compares the record with the saved boxes.

## [0.1.6]

- **The SDK pin and the shared tools are up to date:** the SDK dependency names the newest release tag, and the shared tools are the canonical copies again.
- **A simulation bench for the dataset factory:** `tests/test_simulation_bench.py` runs the command line of the factory for several seeds and every way of writing a dataset and reads the output from the other side (labels against the manifest, splits as a partition, TFRecord against the labels, the same seed giving the same images across formats, layouts and processes), then damages the dataset in twelve seeded ways and requires `verify` to see each one. The workflow "Simulation bench" runs it on every change and `docs/SIMULATION.md` describes it. The manifest now declares the evidence level `simulator`.
- **The coverage of the tests is measured on every change:** the workflow "Coverage floor" runs the whole suite under line and branch coverage and fails when it falls under 91 %.
- **The files that shape a dataset are tested at their edges:** `tests/test_scenario_config_edges.py` checks that a registry that is too large, not JSON or not a list, an entry without classes or with a bad input shape, a scenario file with an unknown key, a wrong type, a number out of range, a minimum above its maximum or a zone that is malformed or repeated is refused with the name of the key.

- **README: the platform statement:** a note says that where the README speaks of the CM5 it means the pilot bench that runs today, and that the target platform of HYDRA-UMC, an NVIDIA Jetson Orin NX 16 GB, is a design that has not been built or tested.
- **TFRecord export, off unless `generate --tfrecord` asks for it, with no TensorFlow dependency.** `src/hydra_umc_synthetic_data_gen/tfrecord.py` writes the TFRecord framing (length, masked CRC-32C of the length, data, masked CRC-32C of the data) and the `tf.train.Example` protocol buffer with the standard library alone, using the keys of the TensorFlow Object Detection API: the encoded image and its format, the size, the file name, and the boxes normalised to [0, 1] with the class name and a class id that starts at 1. The file is `tfrecord/all.tfrecord`, or one file per part (`train`, `val`, `test`) with `--layout ultralytics`; the same seed gives the same bytes, and `read_tfrecord` reads a file back checking every CRC. `tests/test_tfrecord.py` (12 tests) checks the CRC-32C test vectors, the framing, the exact bytes of an Example, a round trip of the three kinds of list, corruption (length, data, truncation), the boxes and class ids against the YOLO labels of the same run, reproducibility and the per-part files; it was never loaded by TensorFlow itself.

- **Holes inside a catalogue part (`"holes": "keep"` next to `"silhouette": "concave"`).** With the option, the boundary loops of the painted part that turn the other way than the outer one, lie inside it and cover at least four cells of the 64 x 64 grid are kept as holes: they are painted with the background (the part no longer hides what is behind a hole), the COCO `segmentation` lists the outline first and then each hole as a ring, `area` counts only the pixels the part paints, and `verify` accepts the extra rings. Off by default (`"ignore"`): a catalogue without the option gives the same dataset as before. A separate piece inside a hole (an island) is not kept.

- Build version synchronized with `hydra-umc.project.json` and the repository-native version source.

## [0.1.5] - The build test of the repository compiles only on CI or when allowed: for the stacks that compile (rust, go, android, flutter, firmware-c), tools/buildtest.py prints BUILDTEST=SKIPPED with exit status 2 on a plain PC, never a... (and 2 more changes)

- **The build test of the repository compiles only on CI or when allowed:** for the stacks that compile (`rust`, `go`, `android`, `flutter`, `firmware-c`), `tools/build_test.py` prints `BUILD_TEST=SKIPPED` with exit status 2 on a plain PC, never a pass; `ALLOW_LOCAL_BUILD=1` allows it and a CI runner always may. The `python` and `node` stacks are not locked.

- **Assemblies of several URDF links (`"urdf_joints": "zero"` in the catalogue).** With the option each link of a URDF part is placed by the chain of joint origins from the root link, every joint at position zero, so an assembly is outlined as it stands at rest; a joint that names an unknown link, a link with two parents or a loop is refused. The default `"ignore"` keeps every link at the origin, so existing catalogues give the same outlines. 6 tests.

- **Concave outlines and COCO segmentation for catalogue parts.** A catalogue with `"silhouette": "concave"` keeps the triangles of its STL parts (up to `concave_max_triangles`, default 20000) and draws each part with its real outer outline seen from above, notches and arms included, instead of the convex outline (holes inside a part are still not kept, URDF parts stay convex). The COCO file now carries a `segmentation` polygon, clipped to the image, and the painted area for every object drawn with an outline; `verify` checks them. Without the option nothing changes. 8 tests.

## [0.1.4] - Classes taken from a model registry, scenes drawn from a catalogue of STL and URDF parts and datasets for visual servoing and for safety zones

- **The classes of a registered model (`generate --classes-from REGISTRY --model NAME [--model-version X.Y.Z]`).** The dataset gets exactly the classes of that entry of the registry of HYDRA-UMC-DETECTION-HEF, in its order (the class id is the position), and the size of its input unless `--width` or `--height` say otherwise; a model without a `defect` class draws no defect. Without the options nothing changes. The manifest records the model name, version, input size and classes, never a path.

- **Outlines of real parts (`generate --catalog FILE`).** A catalogue of STL (binary or ASCII) and URDF files (box, cylinder, sphere and mesh visuals) next to a JSON file gives each object the outline of its part seen from above, at a random turn and size, instead of a rectangle; the box is the box of the pixels really painted. The files must sit inside the folder of the catalogue, a URDF with a DOCTYPE or an entity is refused and the manifest keeps only the labels and the SHA-256 of the files.

- **A dataset for visual servoing (`generate --catalog FILE --servoing-config FILE`).** Catalogue parts are placed at sampled 6-DOF poses in front of a pinhole camera (field of view, depth range, tilt and number of parts from the file, `configs/servoing.json`) and `poses.json` records the intrinsics and, for each image, the translation in metres, the quaternion and the angles of every part. Off unless the file says `enabled: true`.

- **A dataset for the safety zones (`generate --safety-config FILE`).** Stylised people (an abstract pictogram) are added in and out of rectangular zones of kind `stop` or `slow` (`configs/safety_zones.json`) under the class `person`, and `zones.json` records the zones, the boxes, the overlap of each person with each zone and the action a safety system should take (`stop`, `slow` or `clear`). Off unless the file says `enabled: true`.

- `verify` checks that `poses.json` and `zones.json` describe exactly the images of the manifest. 20 tests.

## [0.1.3] - The Ultralytics layout, realism effects that are off unless a file enables them and a calibration set

- **The Ultralytics layout (`generate --layout ultralytics`):** with `--split` (and a val part) the images go to `images/train`, `images/val` and `images/test`, the YOLO labels to `labels/<part>`, the COCO annotations to `annotations/instances_<part>.json` and `data.yaml` names the three folders, which is the structure a YOLO trainer expects; there are no list files, the folders are the lists. The scenes are the same bytes as in the flat layout (the part of a scene depends only on the seed and its index, so it is known before anything is rendered); the manifest records the `layout` and the `split` of each scene, and `verify` reads both layouts (images in the wrong folder, strays outside the folders of the parts, a label that belongs to no scene of its part). The flat layout stays the default and its manifest is the one it always was.
- **Realism effects (`--realism-config FILE`, off unless the file says `enabled: true`):** the file holds, with the limits checked, a texture under everything (smooth value noise), uneven illumination in a random direction, a small rotation and a perspective change of the whole image (the boxes move with it, clipped, and one left less than `min_visibility` visible is dropped), a box blur of random radius and Gaussian sensor noise, all drawn from a generator seeded from the scene seed so the same seed still gives the same bytes. It works pixel by pixel in Python, so an image above `max_pixels` (a megapixel by default) is refused before anything is written; the settings go in the manifest. `configs/realism.json` is the reference file, off. A cheap approximation of a camera: how far it narrows the gap for a real model has not been measured.
- **A calibration set (`calibration --out DIR`):** `--count` PNG images (256 by default, up to 2000) at the size of the model input (`--width`, `--height`), without labels, optionally with the realism file, and a `calibration.json` with the seed, the settings and the SHA-256 of every image, for the quantization of a model; the same seed gives the same set.

## [0.1.2] - PNG images, a train, validation and test split, the real order of the build scripts and the universal README

- **PNG images (`generate --image-format png`).** The scenes can be written as 8-bit RGB PNG files (compressed, stdlib only) instead of BMP; the pixels are the ones the BMP holds, the validation checks the signature, the chunk checksums, the size and the pixel stream of each file, and `verify` reads such a dataset back like any other. The default stays BMP, so existing datasets and commands are unchanged.

- **`generate --split train=0.8,val=0.1,test=0.1`:** also writes `train.txt`, `val.txt` and `test.txt` (image paths relative to the dataset), a `data.yaml` for YOLO trainers (class names in the fixed order) and `splits.json`. The assignment depends only on the seed and the scene index, each scene is in exactly one part, and `verify` checks it. `images/` and `labels/` stay flat. Without `--split` nothing changes.

- **README in the universal layout:** the README and its seven translations follow the layout that the four families share (22 sections in a fixed order), with an architecture picture and a repository-structure picture drawn from `docs/architecture.json` and `docs/structure.json`; the CI validator checks both pictures and the file tree.

- **The layout of the README is checked in the CI:** the validator runs `tools/universal_readme_check.py` and lists, as a warning, what differs from the universal layout of the README.
- The README in the eight languages gives the real order of the build scripts (compile-check, then the test suite) and, in Portuguese, no longer says that the build raises the version.

## [0.1.1] - `verify --out DIR`, and `generate` runs it on its own output and the manifest records the class list and its hash

- **`verify --out DIR`, and `generate` runs it on its own output**: the folder is read back and checked against its manifest and against itself: every image against the sha256 of the manifest, the YOLO labels (five fields, a class id that exists, every value inside [0, 1], the box inside the image, as many lines as components), the COCO file (unique image, annotation and category ids, no dangling references, boxes inside the image, `area = width x height`, as many annotations as components), the labels per class, `classes.txt` against the class list of the manifest, and files that belong to no scene. A manifest from an older version is checked as far as it allows.
- **The manifest records the class list and its hash** (`classes`, `classes_sha256`, the sha256 of the text of `classes.txt`) so a model registered in DETECTION-HEF can be checked against the order it was trained with. The check on the DETECTION-HEF side is not written yet.
- **`--jobs N` (default 1, at most 32)** renders scenes in N processes; every scene has its own random generator seeded from the seed and its index, so the manifest, the labels and the images are the same whatever N is (tested).
- **The BMP renderer paints by slice** on flat rows of bytes instead of a list of lists of tuples with a loop per pixel (the old shape cost about 8 bytes of pointer per pixel): the bytes written are identical, checked against the old renderer on random scenes.
- The labels, `classes.txt`, the COCO file and the manifest are written with `\n` line ends on every platform, so a dataset made on Windows has the same bytes (and the same `classes_sha256`) as one made on Linux.
- 24 new tests (82 in all).
- Building no longer changes the version; raising it is the explicit `bump` command (`python tools/hydra_project_tool.py bump`). The build scripts only report the version they built, and CI fails if a build script runs a bump.
- The banner follows the animated style of the ecosystem banners, with the name, the kind and the technologies of the project.
- **The licence declared in the package metadata is GPL-3.0-or-later,** like the headers of the code and the rest of the ecosystem (it said GPL-3.0-only).
- Added `tools/hydra_project_tool.py`: the same `validate`, `test`, `version`, `status` and `bump` commands in every repository. The checks run with `HYDRA_UMC_CI=1` and fail if the version changes; only `bump` changes it.

## [0.1.0] - Stable class ids, labels that follow what is visible, no leakage between seeds

- **Class ids are stable:** the YOLO class index and the COCO category id came from the labels present in that particular dataset, sorted alphabetically, so a run without a "defect" (or with a missing class) shifted every id. They now follow a fixed order (`bolt`, `bracket`, `gear`, `connector`, `defect`), written to `classes.txt` and to the manifest, whatever the run contains.
- **Labels follow what is visible:** a component that later components cover (almost) completely is no longer labelled, and a scratch is boxed by the pixels it really paints (thickness included) instead of the whole area it was drawn in; a scratch shorter than four points becomes a rectangular defect.
- **No data leaking between splits:** the seed of each scene was `seed + index`, so `--seed 0` and `--seed 50` shared fifty scenes. It is now a hash of the seed and the index.
- **Old files never mix with new ones:** `generate` refuses an `--out` folder that already holds a dataset.
- **Always reproducible:** without `--seed` one is drawn and written to the manifest.
- **A useful distribution check:** the defect-rate tolerance is three binomial standard deviations (plus a little slack) instead of a flat 0.25, which let "never any defect" pass.
- **Docs and metadata:** the package description and the identity message no longer say the Digital Twin renders the images, the deployment target is a PC, `build/` and `dist/` are ignored, and the README (all languages) documents classes, labels, seeds and splits (58 tests).

## [0.0.9] - Dataset size limit, Portuguese README

- **A single command could fill the disk:** `generate` range-checked each argument (`--count` up to 10,000, `--width`/`--height` up to 4096) but not their product, and every scene is an uncompressed 24-bit BMP, so `--count 10000 --width 4096 --height 4096` would have written about 500 GB of images before anything complained - enough to fill the SD card of a CM5 from a typo. The estimated size of the images of the whole dataset is now checked before anything is written and a command over 4 GiB is refused with exit code 2 and a message naming the size and the three arguments to lower.
- **Tests:** a new test checks that the oversized command is refused with nothing created and another that a reasonable large dataset (two 1024x1024 scenes) is still generated (49 tests). The reproducibility of a seeded run and the rejection of out-of-range values were also confirmed against the real command.
- **Docs:** the README documents the argument ranges and the size limit and the test count is corrected (it said 47 in some languages and 42 in others), and a README in Portuguese (`README_por.md`) joins the other translations.

## [0.0.8] - A real Bresenham-line scratch, alongside the original rectangular defect overlay

- **`scene.py`**: `generate_scratch()` draws a real scratch defect via
  Bresenham's line algorithm between two randomized endpoints within a
  defect's bounding box, with independently randomized per-point
  half-width and opacity so it reads as an irregular surface scratch
  rather than a uniform stroke. `generate_scene()` now picks between
  this and the original solid rectangle 50/50 (same seeded `rng`, fully
  deterministic). The bounding box `Component` already carried for
  annotation purposes is unchanged either way - `export.py`'s YOLO/COCO
  writers needed no changes.
- **`render.py`**: a scratch-kind `Component` blends its line pixels
  into whatever is already painted beneath them (the parent component's
  own fill) instead of a flat rectangle overwrite.
- 5 new tests: Bresenham correctness (8-connected path, real start/end
  endpoints across several slopes/directions), scratch determinism,
  scratch points staying within their own bounding box, and a real
  pixel-level proof the render path actually blends scratch pixels
  against the background. 47/47 passing (was 42).

## [0.0.7]

- **Fixed a real bug found on code review: a small scene
  could always generate components larger than the canvas itself.**
  `generate_scene()`'s own `min_size`/`max_size` (defaults 16/48) were
  never compared against the real `width`/`height` being generated, and
  aren't exposed as CLI flags either - `main.py`'s own `MIN_DIMENSION`
  only validates that width/height are at least 16, never that they're
  large enough for a real component to actually fit. A CLI-accepted
  scene as small as `--width 20 --height 20` could produce a component
  wider/taller than the canvas, always position-clamped to `x=0`/`y=0`
  and overflowing the edge - `validate_scene_bounds` correctly caught it
  as `out_of_bounds`, but only after the invalid image/annotation files
  were already written to disk. `generate_scene()` now clamps both
  `min_size` and `max_size` to the real scene dimensions itself before
  ever picking a component size, so no caller (CLI or direct) can
  produce an out-of-canvas component regardless of what it passes. New
  regression test sweeping 50 seeds against a real 20x20 scene.

## [0.0.6] - Bounded dataset generation inputs

- **`main.py`** - `generate` rejects zero/oversized scene counts,
  dimensions outside 16..4096, invalid component counts and non-finite or
  out-of-range defect probabilities before it creates output files. This
  keeps malformed automation from producing invalid scenes or exhausting
  host resources.
- Added CLI regression coverage for each rejected input category.
- 41/41 tests passing.

## [0.0.5] - Reproducible-seed manifest and real output validation

- **`manifest.py`** - a real `manifest.json` is now written into every `generate` output directory: `seed`, a `reproducible` flag (true only when a `--seed` was given), the requested generation parameters, and one entry per scene with its label counts and a real sha256 checksum of the rendered BMP bytes. Reproducibility was already true in practice (`--seed` already drove a deterministic `random.Random` per scene) but was never a recorded, checkable claim - now two runs with the same seed can be proven byte-identical by comparing checksums instead of re-rendering and diffing files by hand.
- **`validate.py`** - real post-generation validation, run automatically at the end of every `generate` call: (1) scene-bounds checking, catching any component whose rectangle doesn't fully fit inside its own scene; (2) BMP-integrity checking, which recomputes the exact expected file size from `render.py`'s own row-padding layout and flags a truncated/corrupt image file (verified against a real truncated file, not just a synthetic byte string); (3) label-distribution sanity, flagging an observed defect rate that deviates from the configured `--defect-rate` by more than a tolerance once there are enough samples to mean something (guarded by a minimum sample size so small `--count` runs never flake). `generate` now exits 1 and prints every issue if validation fails, 0 otherwise - closes the "distribution/corrupt-output validation" requirement with real, tested checks rather than a TODO.
- **`main.py`** - `_run_generate()` now runs validation and writes the manifest after export, printing whether the run was reproducible and where the manifest landed; existing `--seed`/`--count`/`--format` behavior is unchanged.
- **`build.sh`** - fixed a version double-bump: the manifest-sync step ran `bump_manifest_version.py` without `--sync` *before* the native `bump_version.py` step, so `pyproject.toml` advanced twice per build while the manifest advanced once. Reordered to bump native first, then `--sync` after (matching `build.bat`, which already had the correct order).
- 17 new tests (`test_manifest.py`, `test_validate.py`, plus 3 new assertions in `test_cli.py` covering the manifest end-to-end and the seeded-checksum-match case) - 35 total, all passing. Verified live: a real `generate` run producing a real `manifest.json` with real sha256 checksums, and a real truncated BMP file (a genuine render cut in half, not a synthetic corrupt string) correctly caught by `validate_bmp_integrity` as a size mismatch.

## [0.0.4] - Real v0 procedural 2D dataset generation

- **`scene.py`** - real, deterministic (given a seeded `random.Random`) procedural placement of labeled rectangles, with a real "defect" overlay injected per component at a configurable probability. Honestly 2D placeholder shapes, not real 3D component meshes - the real photorealistic rendering needs HYDRA-UMC-TWIN's own physics/rendering engine, which doesn't exist yet (TWIN is itself still scaffolding).
- **`render.py`** - real, stdlib-only 24-bit BMP rasterization (`struct` only, no Pillow): writes a real, valid, viewable image file for each generated scene. `read_bmp_dimensions()` is used by this project's own tests.
- **`export.py`** - real YOLO (`classes.txt` + one label `.txt` per image, normalized boxes) and COCO (`annotations.json`, full images/annotations/categories schema) export, pixel-perfect by construction since bounding boxes come directly from the same coordinates `scene.py` placed and `render.py` painted. TFRecord export is future work (needs a real TensorFlow dependency this v0 doesn't take on).
- **`main.py`** - new `generate` subcommand (`--out`, `--count`, `--width`/`--height`, `--components`, `--defect-rate`, `--seed`, `--format yolo|coco|both`). Bare invocation is unchanged: identity/version/role.
- 16 new real tests (`tests/`) - generation determinism and bounds-checking, real BMP file validity (magic bytes, parsed dimensions, exact padded file size), YOLO/COCO export correctness against hand-computed expected values, and a real end-to-end CLI round-trip that generates a dataset and inspects the files on disk.
- Real verification beyond the test suite: generated a real 5-scene dataset via the CLI, opened one of the real output BMP files with an independent image library (.NET `System.Drawing`, re-encoded to PNG) and visually confirmed real colored rectangles including a visible defect overlay.

## [0.0.1] - Initial scaffolding

- **`src/hydra_umc_synthetic_data_gen/main.py`** - minimal real entry point. No generation logic yet - procedural scene randomization, physics-based rendering through HYDRA-UMC-TWIN, and automatic YOLO/COCO/TFRecord annotation export land in a later pass.
- **`pyproject.toml`** - packaging metadata, no runtime dependencies yet.
- **`bump_version.py`** - ecosystem-standard version bump script.
- **`build.sh` / `build.bat`**, **`run.sh` / `run.bat`** - venv creation, editable install, compile-check, and entry-point execution.

## Earlier history

### CI - real pytest suite now actually runs

- **`.github/workflows/ci.yml`** - the real `tests/` pytest suite is now
  actually installed and run in CI. The baseline workflow's Python
  handling previously only compile-checked (`py_compile`) every `.py`
  file and validated the manifest/docs - it never ran `pytest`, so a
  regression in `tests/` could be merged without CI ever failing.
  CI-only fix, no runtime code changed, no version bump.
