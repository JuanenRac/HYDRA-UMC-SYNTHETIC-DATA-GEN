# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - src/hydra_umc_synthetic_data_gen/oracle.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""A second, independent solver for the labels of a finished dataset, and the parity of the seeds.

The labels of a scenario dataset (`zones.json`, `poses.json`) are written by the generator that made the scene. An oracle solves the same episode again from
what the file itself holds, with its own arithmetic, and says which episodes it cannot reproduce: a label that the oracle does not agree with is a label a
model should not be trained on. Nothing here imports the arithmetic of the generator, so a mistake there is not repeated here.

- **Safety (`zones.json`)**: the overlap of every person with every zone is computed again from the box and the zone rectangle (the size of the image comes from
  `manifest.json`), and the action (`stop`, `slow`, `clear`, or `ambiguous` when the file says there is a band) is decided again from those overlaps.
- **Poses (`poses.json`)**: the quaternion is built again from the roll, pitch and yaw of the record (the order of the generator: rotation about z, then y, then x),
  must be a unit quaternion and equal to the recorded one (either sign), and the part must be in front of the camera and project inside the image.

The parity of the seeds (`--seed-parity even|odd`) keeps the seeds of a training run and of an evaluation run from ever being the same number.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import cast

from .validate import ValidationIssue
from hydra_umc_synthetic_data_gen.finite import is_finite

PARITIES = ("any", "even", "odd")
_QUATERNION_TOLERANCE = 1e-4  # the angles are recorded with four decimals of a degree
_OVERLAP_TOLERANCE = 2e-4  # the overlap is recorded with four decimals


def seed_matches(seed: int, parity: str) -> bool:
    """Whether `seed` is of the parity asked for (`any` always is)."""
    if parity not in PARITIES:
        raise ValueError(f"parity must be one of {', '.join(PARITIES)}")
    return parity == "any" or (seed % 2 == 0) == (parity == "even")


def seed_with_parity(seed: int, parity: str) -> int:
    """The seed itself when it has the parity, else its neighbour (the last bit flipped, so it stays non-negative and within range)."""
    return seed if seed_matches(seed, parity) else seed ^ 1


def _read(path: Path, issues: list[ValidationIssue]) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        issues.append(ValidationIssue("oracle_unreadable", f"{path.name} cannot be read: {error}"))
        return None
    if not isinstance(data, dict):
        issues.append(ValidationIssue("oracle_unreadable", f"{path.name} must hold an object"))
        return None
    return data


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and is_finite(value)


# -- safety -----------------------------------------------------------------------------------------------------------

def _area_overlap(box: list, rect: list, width: int, height: int) -> float:
    """The fraction of the box that lies inside the rectangle (fractions of the image)."""
    bx0, by0, bw, bh = box
    left, top, right, bottom = rect[0] * width, rect[1] * height, rect[2] * width, rect[3] * height
    inter_w = min(bx0 + bw, right) - max(bx0, left)
    inter_h = min(by0 + bh, bottom) - max(by0, top)
    if inter_w <= 0 or inter_h <= 0 or bw * bh <= 0:
        return 0.0
    return inter_w * inter_h / (bw * bh)


def _action(overlaps: list[tuple[str, float]], min_overlap: float, ambiguous_below: float | None) -> str:
    """The worst action over every (zone kind, overlap) pair; `ambiguous` when a more severe one is only possible inside the band."""
    rank = {"clear": 0, "slow": 1, "stop": 2}

    def worst(threshold: float) -> str:
        found = "clear"
        for kind, value in overlaps:
            if value >= threshold and rank["stop" if kind == "stop" else "slow"] > rank[found]:
                found = "stop" if kind == "stop" else "slow"
        return found

    certain = worst(min_overlap)
    if ambiguous_below is not None and rank[worst(ambiguous_below)] > rank[certain]:
        return "ambiguous"
    return certain


def _safety_issues(zones: dict, width: int, height: int) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    rects = {z.get("name"): (z.get("kind"), z.get("rect")) for z in zones.get("zones", []) if isinstance(z, dict)}
    min_overlap = zones.get("min_overlap")
    band = zones.get("ambiguous_below")
    if not _is_number(min_overlap) or any(not (isinstance(r, list) and len(r) == 4 and all(_is_number(v) for v in r)) for _, r in rects.values()):
        return [ValidationIssue("oracle_unreadable", "zones.json has no usable zones or min_overlap")]
    images = zones.get("images")
    if not isinstance(images, dict):
        return [ValidationIssue("oracle_unreadable", "zones.json has no images")]
    for name in sorted(images):
        issues.extend(_safety_image_issues(name, images[name], rects, float(cast(float, min_overlap)), float(cast(float, band)) if _is_number(band) else None, width, height))
    return issues


def _safety_image_issues(name: str, record: object, rects: dict, min_overlap: float, band: float | None, width: int, height: int) -> list[ValidationIssue]:
    """One episode of the safety scenario: the overlaps and the action solved again from its boxes."""
    issues: list[ValidationIssue] = []
    people = record.get("people") if isinstance(record, dict) else None
    if not isinstance(record, dict) or not isinstance(people, list):
        return [ValidationIssue("oracle_unsolved", f"{name}: the record has no list of people")]
    pairs: list[tuple[str, float]] = []
    for index, person in enumerate(people):
        box = person.get("box") if isinstance(person, dict) else None
        if not (isinstance(box, (list, tuple)) and len(box) == 4 and all(_is_number(v) for v in box)):
            issues.append(ValidationIssue("oracle_unsolved", f"{name}: person {index} has no usable box"))
            continue
        stored = person.get("overlap", {})
        for zone_name, (kind, rect) in rects.items():
            again = _area_overlap(list(box), rect, width, height)
            pairs.append((kind, again))
            if not isinstance(stored, dict) or not _is_number(stored.get(zone_name)) or abs(stored[zone_name] - again) > _OVERLAP_TOLERANCE:
                issues.append(ValidationIssue("oracle_unsolved", f"{name}: person {index} against zone {zone_name!r}: recorded {stored.get(zone_name) if isinstance(stored, dict) else None}, solved {again:.4f}"))
    expected = _action(pairs, min_overlap, band)
    if record.get("expected_action") != expected:
        issues.append(ValidationIssue("oracle_unsolved", f"{name}: recorded action {record.get('expected_action')!r}, solved {expected!r}"))
    return issues


# -- poses ------------------------------------------------------------------------------------------------------------

def _quaternion_zyx(roll: float, pitch: float, yaw: float) -> tuple[float, float, float, float]:
    """(w, x, y, z) of the rotation Rz(yaw) * Ry(pitch) * Rx(roll)."""
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    cy, sy = math.cos(yaw / 2), math.sin(yaw / 2)
    return (
        cr * cp * cy + sr * sp * sy,
        sr * cp * cy - cr * sp * sy,
        cr * sp * cy + sr * cp * sy,
        cr * cp * sy - sr * sp * cy,
    )


def _pose_issues(poses: dict, width: int, height: int) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    camera = poses.get("camera")
    images = poses.get("images")
    if not isinstance(camera, dict) or not isinstance(images, dict) or not all(_is_number(camera.get(k)) for k in ("fx", "fy", "cx", "cy")):
        return [ValidationIssue("oracle_unreadable", "poses.json has no usable camera or images")]
    for name in sorted(images):
        issues.extend(_pose_image_issues(name, images[name], camera, width, height))
    return issues


def _pose_image_issues(name: str, items: object, camera: dict, width: int, height: int) -> list[ValidationIssue]:
    """One episode of the servoing scenario: every pose of the image solved again."""
    issues: list[ValidationIssue] = []
    for index, item in enumerate(items if isinstance(items, list) else []):
        where = f"{name}: object {index}"
        t, q, rpy = (item.get(k) if isinstance(item, dict) else None for k in ("translation_m", "rotation_quaternion_wxyz", "rotation_rpy_deg"))
        if t is None or q is None or rpy is None or not all(isinstance(v, (list, tuple)) and all(_is_number(x) for x in v) for v in (t, q, rpy)) or len(t) != 3 or len(q) != 4 or len(rpy) != 3:
            issues.append(ValidationIssue("oracle_unsolved", f"{where}: the pose is not three numbers, four numbers and three numbers"))
            continue
        if abs(math.sqrt(sum(c * c for c in q)) - 1.0) > 1e-6:
            issues.append(ValidationIssue("oracle_unsolved", f"{where}: the quaternion is not a unit quaternion"))
        again = _quaternion_zyx(*(math.radians(a) for a in rpy))
        sign = 1.0 if sum(a * b for a, b in zip(again, q, strict=True)) >= 0 else -1.0
        if max(abs(sign * a - b) for a, b in zip(again, q, strict=True)) > _QUATERNION_TOLERANCE:
            issues.append(ValidationIssue("oracle_unsolved", f"{where}: the quaternion does not follow from the roll, pitch and yaw"))
        if t[2] <= 0:
            issues.append(ValidationIssue("oracle_unsolved", f"{where}: the part is not in front of the camera"))
            continue
        u = camera["fx"] * t[0] / t[2] + camera["cx"]
        v = camera["fy"] * t[1] / t[2] + camera["cy"]
        if not (0 <= u <= width and 0 <= v <= height):
            issues.append(ValidationIssue("oracle_unsolved", f"{where}: the origin of the part projects to ({u:.1f}, {v:.1f}), outside the {width}x{height} image"))
    return issues


def episode_issues(name: str, extra: dict, plan: object, width: int, height: int) -> list[ValidationIssue]:
    """The oracle for ONE episode while the dataset is generated: the scenario records of a scene (`extra`, as `_make_scene` returns them) solved
    again with `plan` (the servoing and safety settings); an empty list means the episode is solved and kept. A scene without scenario records has
    nothing to solve here: its boxes are read by `box_issues` once the labels are written."""
    from .scenarios import camera_intrinsics  # the camera is an input of the episode, not the arithmetic of its labels

    issues: list[ValidationIssue] = []
    servoing, safety = getattr(plan, "servoing", None), getattr(plan, "safety", None)
    if servoing is not None and "poses" in extra:
        camera = camera_intrinsics(servoing, width, height)
        issues.extend(_pose_image_issues(name, extra["poses"], camera, width, height))
    if safety is not None:
        rects = {z.name: (z.kind, list(z.rect)) for z in safety.zones}
        issues.extend(_safety_image_issues(name, extra.get("safety", {"people": [], "expected_action": "clear"}), rects, float(safety.min_overlap),
                                           float(safety.ambiguous_below) if safety.ambiguous_below is not None else None, width, height))
    return issues


# -- boxes (every scenario) ---------------------------------------------------------------------------------------------

def _box_issues(folder: Path, manifest: dict, width: int, height: int) -> list[ValidationIssue]:
    """The YOLO boxes of every scene read again as pixels: each must hold at least 2 x 2 pixels, lie inside the image and be as many as the
    manifest says; the class must be one of the manifest. It applies to every scenario (plain, catalog, classes of a model, servoing, safety)."""
    issues: list[ValidationIssue] = []
    classes, scenes = manifest.get("classes"), manifest.get("scenes")
    if manifest.get("format", "both") not in ("yolo", "both") or not isinstance(scenes, list) or not isinstance(classes, list):
        return issues
    for scene in scenes:
        if not isinstance(scene, dict) or not isinstance(scene.get("image"), str):
            continue
        stem = Path(scene["image"]).stem
        part = str(scene["split"]) if manifest.get("layout") == "ultralytics" and isinstance(scene.get("split"), str) else ""
        path = folder / "labels" / part / f"{stem}.txt"
        try:
            lines = [line.split() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:
            continue  # a missing file is the business of `verify`, not of the oracle
        expected = scene.get("num_components")
        if isinstance(expected, int) and expected != len(lines):
            issues.append(ValidationIssue("oracle_unsolved", f"{stem}: {len(lines)} box(es) in the labels, the manifest says {expected}"))
        for number, fields in enumerate(lines, 1):
            try:
                class_id, cx, cy, w, h = int(fields[0]), *(float(v) for v in fields[1:5])
            except (ValueError, IndexError):
                issues.append(ValidationIssue("oracle_unsolved", f"{stem}: line {number} is not a box"))
                continue
            left, top, right, bottom = (cx - w / 2) * width, (cy - h / 2) * height, (cx + w / 2) * width, (cy + h / 2) * height
            if not 0 <= class_id < len(classes):
                issues.append(ValidationIssue("oracle_unsolved", f"{stem}: line {number} names a class that the manifest does not have"))
            if right - left < 2 or bottom - top < 2:
                issues.append(ValidationIssue("oracle_unsolved", f"{stem}: line {number} is a box of less than 2 x 2 pixels"))
            if left < -0.5 or top < -0.5 or right > width + 0.5 or bottom > height + 0.5:
                issues.append(ValidationIssue("oracle_unsolved", f"{stem}: line {number} leaves the image"))
    return issues


def oracle_issues(out_dir: str | Path) -> list[ValidationIssue]:
    """Solves again every scenario label of a dataset folder; an empty list means the oracle agrees with every episode. The boxes of every dataset are solved too; a folder without a manifest has nothing to solve."""
    folder = Path(out_dir)
    issues: list[ValidationIssue] = []
    zones_path, poses_path = folder / "zones.json", folder / "poses.json"
    if not zones_path.exists() and not poses_path.exists() and not (folder / "manifest.json").exists():
        return issues
    manifest = _read(folder / "manifest.json", issues)
    if manifest is None:
        return issues
    width, height = manifest.get("width"), manifest.get("height")
    if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (width, height)):
        return issues + [ValidationIssue("oracle_unreadable", "manifest.json has no usable width and height")]
    width, height = cast(int, width), cast(int, height)
    issues.extend(_box_issues(folder, manifest, width, height))
    for path, solver in ((zones_path, _safety_issues), (poses_path, _pose_issues)):
        if path.exists():
            data = _read(path, issues)
            if data is not None:
                issues.extend(solver(data, width, height))
    return issues
