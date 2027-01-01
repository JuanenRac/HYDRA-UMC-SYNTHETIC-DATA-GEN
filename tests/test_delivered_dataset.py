# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - tests/test_delivered_dataset.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0 - see LICENSE
# =============================================================================
"""What is delivered is what it says: poses match the boxes, class ids are stable, every file is checked."""
from __future__ import annotations

import json
import random
import tracemalloc
from pathlib import Path

import pytest

from hydra_umc_synthetic_data_gen.main import main
from hydra_umc_synthetic_data_gen.scene import Component, visible_components
from hydra_umc_synthetic_data_gen.verify import verify_output


def _write(path: Path, data: object) -> str:
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _generate(out: Path, *extra: str) -> int:
    return main(["generate", "--count", "3", "--width", "96", "--height", "96", "--seed", "7", "--out", str(out), *extra])


def _box_stl(path: Path, x: float, y: float, z: float) -> None:
    corners = [(i * x, j * y, k * z) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    faces = ((0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3))
    lines = ["solid box"]
    for face in faces:
        lines += ["facet normal 0 0 0", "outer loop", *("vertex %g %g %g" % corners[i] for i in face), "endloop", "endfacet"]
    path.write_text("\n".join([*lines, "endsolid box"]), encoding="ascii")


def _catalog(tmp_path: Path, labels: tuple[str, ...] = ("zed", "mid", "aro")) -> str:
    parts = []
    for index, label in enumerate(labels):
        _box_stl(tmp_path / f"{label}.stl", 40 + index, 30, 10)
        parts.append({"label": label, "stl": f"{label}.stl"})
    return _write(tmp_path / "catalog.json", {"parts": parts})


def _servoing(tmp_path: Path) -> str:
    return _write(tmp_path / "servoing.json", {"enabled": True, "depth_m": {"min": 0.15, "max": 0.25}, "objects": {"min": 1, "max": 3}})


@pytest.mark.parametrize("section", [{"rotation": {"max_degrees": 40}}, {"perspective": {"max_shift_fraction": 0.2}}])
def test_effects_that_move_the_image_are_refused_with_poses(tmp_path: Path, section: dict, capsys: pytest.CaptureFixture[str]) -> None:
    realism = _write(tmp_path / "realism.json", {"enabled": True, **section})
    code = _generate(tmp_path / "out", "--catalog", _catalog(tmp_path), "--servoing-config", _servoing(tmp_path), "--realism-config", realism)
    assert code == 2
    assert "poses" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("fmt", ["coco", "yolo"])
def test_a_pose_whose_box_is_not_labelled_fails_verification(tmp_path: Path, fmt: str) -> None:
    out = tmp_path / "out"
    assert _generate(out, "--catalog", _catalog(tmp_path), "--servoing-config", _servoing(tmp_path), "--format", fmt) == 0
    assert verify_output(out) == []
    poses = json.loads((out / "poses.json").read_text(encoding="utf-8"))
    name = next(name for name, records in poses["images"].items() if records)
    poses["images"][name][0]["box"][0] += 3
    _write(out / "poses.json", poses)
    assert any("does not match any labelled box" in issue.detail for issue in verify_output(out))


def test_two_runs_of_one_catalogue_number_the_classes_the_same(tmp_path: Path) -> None:
    catalog = _catalog(tmp_path)
    lists = set()
    for seed in ("1", "3"):
        out = tmp_path / seed
        assert main(["generate", "--count", "1", "--components", "1", "--width", "96", "--height", "96", "--seed", seed, "--catalog", catalog, "--out", str(out)]) == 0
        lists.add((out / "classes.txt").read_text(encoding="utf-8"))
    assert len(lists) == 1
    assert lists.pop().split()[-3:] == ["zed", "mid", "aro"]


def test_the_coco_of_every_part_has_the_classes_of_the_model(tmp_path: Path) -> None:
    registry = _write(tmp_path / "registry.json", [{"name": "m", "version": "1.0.0", "classes": ["gear", "defect", "bolt"], "input_shape": [96, 96, 3]}])
    out = tmp_path / "out"
    code = _generate(out, "--classes-from", registry, "--model", "m", "--split", "train=0.6,val=0.4", "--layout", "ultralytics")
    assert code == 0
    for part in ("train", "val"):
        data = json.loads((out / "annotations" / f"instances_{part}.json").read_text(encoding="utf-8"))
        assert [c["name"] for c in data["categories"]] == ["gear", "defect", "bolt"]


def test_memory_does_not_grow_with_the_number_of_components() -> None:
    rng = random.Random(1)
    parts = tuple(Component("bolt", rng.randint(0, 200), rng.randint(0, 200), 48, 48, (1, 1, 1)) for _ in range(300))
    tracemalloc.start()
    try:
        visible_components(parts, 256, 256)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 50 * 1024 * 1024


@pytest.mark.parametrize("name", ["tfrecord/all.tfrecord", "poses.json", "annotations.json", "labels/scene_0000.txt", "classes.txt"])
def test_every_delivered_file_is_checked(tmp_path: Path, name: str) -> None:
    out = tmp_path / "out"
    assert _generate(out, "--catalog", _catalog(tmp_path), "--servoing-config", _servoing(tmp_path), "--tfrecord") == 0
    assert verify_output(out) == []
    assert name in json.loads((out / "manifest.json").read_text(encoding="utf-8"))["files"]
    (out / name).write_bytes((out / name).read_bytes() + b" ")
    assert any(name in issue.detail for issue in verify_output(out))
    (out / name).unlink()
    assert verify_output(out) != []


def test_a_damaged_tfrecord_is_reported_even_without_checksums(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _generate(out, "--tfrecord") == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    del manifest["files"]
    _write(out / "manifest.json", manifest)
    (out / "tfrecord" / "all.tfrecord").write_bytes(b"x")
    assert [issue.kind for issue in verify_output(out)] == ["bad_tfrecord"]
