# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - src/hydra_umc_synthetic_data_gen/manifest.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0 - see LICENSE
# =============================================================================
"""Real dataset manifest: what was actually generated, how, and whether it
passed validation - written as manifest.json alongside the images/labels
so a consumer never has to guess the generation parameters, trust an
unverified dataset, or re-render to check whether two runs match.

Each scene entry carries a real sha256 of its rendered BMP bytes, which
is what makes "reproducible seed" a checkable claim rather than a
comment: two runs with the same seed must produce byte-identical
checksums, and the regression test in test_manifest.py proves it.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .export import Dataset, class_names
from .scene import Scene
from .split import SPLIT_FILES
from .validate import ValidationIssue


@dataclass(frozen=True)
class SceneManifestEntry:
    image: str
    num_components: int
    label_counts: dict[str, int]
    sha256: str
    # the part of the dataset the image belongs to; only in the Ultralytics layout
    split: str | None = None


@dataclass(frozen=True)
class DatasetManifest:
    seed: int | None
    reproducible: bool
    count: int
    width: int
    height: int
    requested_components: int
    defect_rate: float
    labels: tuple[str, ...]
    format: str
    scenes: tuple[SceneManifestEntry, ...]
    validation_issues: tuple[str, ...]
    # The class list exactly as the exports use it (FIXED_CLASSES first, then any other label seen), in order, and a
    # hash of it: a consumer that registers a model trained on this dataset can check that the class order it was
    # trained with is this one. The hash is of the text of classes.txt, so `sha256sum classes.txt` gives the same.
    classes: tuple[str, ...] = ()
    classes_sha256: str = ""
    # "flat" (images/ and labels/) or "ultralytics" (images/<part>/ and labels/<part>/, annotations/instances_<part>.json)
    layout: str = "flat"
    # the realism settings the images were made with (realism.py), when they were
    realism: dict | None = None
    # where the classes, the parts and the extra annotations came from (names, sizes and checksums, never a path)
    scenario: dict | None = None
    # what the images were made with, so they can be made again and compared (`verify --regenerate`)
    generator_version: str = ""
    image_format: str = ""
    # "given" (--seed) or "drawn" (picked at random and recorded)
    seed_source: str = ""
    # sha256 of the scenario files given, by option name, so `verify --regenerate` can tell it is given the same files
    scenario_files: dict | None = None
    # sha256 of every other delivered file (labels, annotations, poses, zones, lists, TFRecord), by path inside the folder
    files: dict[str, str] | None = None

    @property
    def is_clean(self) -> bool:
        return len(self.validation_issues) == 0


def classes_hash(classes: tuple[str, ...] | list[str]) -> str:
    """sha256 of the class list written as classes.txt writes it: one name a line, a final newline."""
    return hashlib.sha256(("\n".join(classes) + "\n").encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_sha256(path: Path) -> str:
    """sha256 of a delivered file. A TFRecord is read in pieces, as it can be gigabytes. The text files are hashed with
    LF line ends, so a folder copied through a tool that converts them still matches."""
    if path.suffix != ".tfrecord":
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def delivered_files(out_dir: Path) -> list[str]:
    """The files of a dataset folder other than the images and the manifest, as paths inside it."""
    names = ["classes.txt", "annotations.json", "poses.json", "zones.json", "data.yaml", *SPLIT_FILES]
    found = {name for name in names if (out_dir / name).is_file()}
    for pattern in ("labels/**/*.txt", "annotations/*.json", "tfrecord/*.tfrecord"):
        found.update(path.relative_to(out_dir).as_posix() for path in out_dir.glob(pattern) if path.is_file())
    return sorted(found)


def _label_counts(scene: Scene) -> dict[str, int]:
    counts: dict[str, int] = {}
    for c in scene.components:
        counts[c.label] = counts.get(c.label, 0) + 1
    return counts


def build_manifest(
    dataset: Dataset,
    images_dir: Path,
    *,
    seed: int | None,
    width: int,
    height: int,
    requested_components: int,
    defect_rate: float,
    labels: tuple[str, ...],
    fmt: str,
    issues: list[ValidationIssue],
    layout: str = "flat",
    image_parts: dict[str, str] | None = None,
    realism: dict | None = None,
    scenario: dict | None = None,
    generator_version: str = "",
    image_format: str = "",
    seed_source: str = "",
    scenario_files: dict | None = None,
) -> DatasetManifest:
    scene_entries = tuple(
        SceneManifestEntry(
            image=image_name,
            num_components=len(scene.components),
            label_counts=_label_counts(scene),
            sha256=_sha256_file((images_dir / image_parts[image_name] if image_parts else images_dir) / image_name),
            split=image_parts[image_name] if image_parts else None,
        )
        for image_name, scene in dataset.scenes
    )
    classes = tuple(class_names(dataset))
    return DatasetManifest(
        seed=seed,
        reproducible=seed is not None,
        count=len(dataset.scenes),
        width=width,
        height=height,
        requested_components=requested_components,
        defect_rate=defect_rate,
        labels=tuple(labels),
        format=fmt,
        scenes=scene_entries,
        validation_issues=tuple(f"{issue.kind}: {issue.detail}" for issue in issues),
        classes=classes,
        classes_sha256=classes_hash(classes),
        layout=layout,
        realism=realism,
        scenario=scenario,
        generator_version=generator_version,
        image_format=image_format,
        seed_source=seed_source,
        scenario_files=scenario_files,
    )


def write_manifest(manifest: DatasetManifest, path: Path) -> None:
    payload: dict[str, Any] = {
        "seed": manifest.seed,
        "reproducible": manifest.reproducible,
        "count": manifest.count,
        "width": manifest.width,
        "height": manifest.height,
        "requested_components": manifest.requested_components,
        "defect_rate": manifest.defect_rate,
        "labels": list(manifest.labels),
        "format": manifest.format,
        "scenes": [
            {
                "image": entry.image,
                "num_components": entry.num_components,
                "label_counts": entry.label_counts,
                "sha256": entry.sha256,
            }
            for entry in manifest.scenes
        ],
        "validation_issues": list(manifest.validation_issues),
        "classes": list(manifest.classes),
        "classes_sha256": manifest.classes_sha256,
    }
    # a flat dataset without realism writes the manifest it always wrote
    if manifest.layout != "flat":
        payload["layout"] = manifest.layout
        for entry, item in zip(manifest.scenes, payload["scenes"], strict=True):
            item["split"] = entry.split
    if manifest.realism is not None:
        payload["realism"] = manifest.realism
    if manifest.scenario is not None:
        payload["scenario"] = manifest.scenario
    if manifest.scenario_files:
        payload["scenario_files"] = manifest.scenario_files
    if manifest.files:
        payload["files"] = manifest.files
    for key in ("generator_version", "image_format", "seed_source"):
        if getattr(manifest, key):
            payload[key] = getattr(manifest, key)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, indent=2))
