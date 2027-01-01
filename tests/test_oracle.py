# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - tests/test_oracle.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The independent solver of the scenario labels (verify --oracle) and the parity of the seeds (generate --seed-parity)."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from hydra_umc_synthetic_data_gen.main import main
from hydra_umc_synthetic_data_gen.oracle import oracle_issues, seed_matches, seed_with_parity


def _safety_file(tmp_path: Path) -> Path:
    path = tmp_path / "safety.json"
    path.write_text(json.dumps({
        "enabled": True,
        "zones": [{"name": "danger", "kind": "stop", "rect": [0.0, 0.0, 0.5, 1.0]}, {"name": "near", "kind": "slow", "rect": [0.5, 0.0, 1.0, 1.0]}],
        "people": {"min": 1, "max": 2}, "in_zone_probability": 0.8, "ambiguous_below": 0.05,
    }), encoding="utf-8")
    return path


@pytest.fixture()
def safety_dataset(tmp_path: Path) -> Path:
    out = tmp_path / "ds"
    assert main(["generate", "--out", str(out), "--count", "12", "--seed", "4", "--safety-config", str(_safety_file(tmp_path))]) == 0
    return out


def _edit(path: Path, change) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_the_oracle_agrees_with_every_episode_of_a_generated_safety_dataset(safety_dataset: Path) -> None:
    assert oracle_issues(safety_dataset) == []
    assert main(["verify", "--out", str(safety_dataset), "--oracle"]) == 0


def test_a_changed_action_is_an_unsolved_episode(safety_dataset: Path, capsys: pytest.CaptureFixture[str]) -> None:
    zones = json.loads((safety_dataset / "zones.json").read_text(encoding="utf-8"))
    name = next(n for n, r in zones["images"].items() if r["expected_action"] in ("stop", "slow"))
    _edit(safety_dataset / "zones.json", lambda d: d["images"][name].update(expected_action="clear"))
    found = oracle_issues(safety_dataset)
    assert [i.kind for i in found] == ["oracle_unsolved"] and name in found[0].detail and "'clear'" in found[0].detail
    assert main(["verify", "--out", str(safety_dataset), "--oracle"]) == 1
    assert "oracle_unsolved" in capsys.readouterr().out
    capsys.readouterr()
    assert main(["verify", "--out", str(safety_dataset)]) == 1
    out = capsys.readouterr().out
    assert "checksum_mismatch" in out and "oracle_unsolved" not in out, "without --oracle only the checksum of zones.json tells"


def test_a_moved_box_or_a_wrong_overlap_is_an_unsolved_episode(safety_dataset: Path) -> None:
    zones = json.loads((safety_dataset / "zones.json").read_text(encoding="utf-8"))
    name = next(n for n, r in zones["images"].items() if r["people"])
    _edit(safety_dataset / "zones.json", lambda d: d["images"][name]["people"][0]["overlap"].update(danger=0.5 if d["images"][name]["people"][0]["overlap"]["danger"] != 0.5 else 0.25))
    assert any("against zone 'danger'" in i.detail for i in oracle_issues(safety_dataset))


def test_unreadable_files_are_reported_not_raised(safety_dataset: Path) -> None:
    (safety_dataset / "zones.json").write_text("{not json", encoding="utf-8")
    assert [i.kind for i in oracle_issues(safety_dataset)] == ["oracle_unreadable"]
    (safety_dataset / "manifest.json").unlink()
    assert [i.kind for i in oracle_issues(safety_dataset)] == ["oracle_unreadable"]


def test_a_dataset_without_scenario_files_has_nothing_to_solve(tmp_path: Path) -> None:
    out = tmp_path / "plain"
    assert main(["generate", "--out", str(out), "--count", "2", "--seed", "1"]) == 0
    assert oracle_issues(out) == []
    assert main(["verify", "--out", str(out), "--oracle"]) == 0


# -- poses ------------------------------------------------------------------------------------------------------------

def _quaternion(roll_deg: float, pitch_deg: float, yaw_deg: float) -> list[float]:
    r, p, y = (math.radians(a) / 2 for a in (roll_deg, pitch_deg, yaw_deg))
    return [
        math.cos(r) * math.cos(p) * math.cos(y) + math.sin(r) * math.sin(p) * math.sin(y),
        math.sin(r) * math.cos(p) * math.cos(y) - math.cos(r) * math.sin(p) * math.sin(y),
        math.cos(r) * math.sin(p) * math.cos(y) + math.sin(r) * math.cos(p) * math.sin(y),
        math.cos(r) * math.cos(p) * math.sin(y) - math.sin(r) * math.sin(p) * math.cos(y),
    ]


def _poses_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "poses"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"width": 160, "height": 120}), encoding="utf-8")
    item = {"label": "bolt", "translation_m": [0.01, -0.02, 0.4], "rotation_quaternion_wxyz": _quaternion(10, -5, 120), "rotation_rpy_deg": [10, -5, 120], "box": [60, 40, 20, 20]}
    (folder / "poses.json").write_text(json.dumps({"camera": {"fx": 138.56, "fy": 138.56, "cx": 80, "cy": 60}, "images": {"a.png": [item]}}), encoding="utf-8")
    return folder


def test_a_consistent_pose_is_solved(tmp_path: Path) -> None:
    assert oracle_issues(_poses_folder(tmp_path)) == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda i: i.update(rotation_quaternion_wxyz=_quaternion(10, -5, 121)), "does not follow"),
        (lambda i: i.update(rotation_quaternion_wxyz=[2, 0, 0, 0]), "unit quaternion"),
        (lambda i: i.update(translation_m=[0.01, -0.02, -0.4]), "in front of the camera"),
        (lambda i: i.update(translation_m=[5.0, 0.0, 0.4]), "outside the 160x120 image"),
        (lambda i: i.update(translation_m=[0.0, 0.0]), "three numbers"),
        (lambda i: i.update(rotation_rpy_deg=[1, "x", 3]), "three numbers"),
    ],
)
def test_an_inconsistent_pose_is_an_unsolved_episode(tmp_path: Path, change, expected: str) -> None:
    folder = _poses_folder(tmp_path)
    _edit(folder / "poses.json", lambda d: change(d["images"]["a.png"][0]))
    assert any(expected in i.detail for i in oracle_issues(folder)), [i.detail for i in oracle_issues(folder)]


def test_the_quaternion_of_the_opposite_sign_is_the_same_rotation(tmp_path: Path) -> None:
    folder = _poses_folder(tmp_path)
    _edit(folder / "poses.json", lambda d: d["images"]["a.png"][0].update(rotation_quaternion_wxyz=[-c for c in _quaternion(10, -5, 120)]))
    assert oracle_issues(folder) == []


def test_the_oracle_does_not_change_the_files_it_reads(safety_dataset: Path) -> None:
    before = {p.name: p.read_bytes() for p in safety_dataset.glob("*.json")}
    oracle_issues(safety_dataset)
    assert {p.name: p.read_bytes() for p in safety_dataset.glob("*.json")} == before
    assert copy.deepcopy(before) == before


# -- the parity of the seeds ------------------------------------------------------------------------------------------

def test_the_parity_of_a_seed() -> None:
    assert seed_matches(4, "even") and not seed_matches(4, "odd") and seed_matches(5, "odd") and seed_matches(0, "even")
    assert seed_matches(7, "any") and seed_matches(8, "any")
    with pytest.raises(ValueError):
        seed_matches(1, "both")
    for seed in (0, 1, 2, 2**31 - 1):
        for parity in ("even", "odd"):
            assert seed_matches(seed_with_parity(seed, parity), parity)
            assert 0 <= seed_with_parity(seed, parity) < 2**31 + 1


def test_a_seed_of_the_wrong_parity_is_refused_and_nothing_is_written(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "a"
    assert main(["generate", "--out", str(out), "--count", "2", "--seed", "3", "--seed-parity", "even"]) == 2
    assert "--seed 3 is not even" in capsys.readouterr().err
    assert not out.exists()
    assert main(["generate", "--out", str(out), "--count", "2", "--seed", "4", "--seed-parity", "even"]) == 0


def test_a_drawn_seed_has_the_parity_asked_for(tmp_path: Path) -> None:
    for parity in ("even", "odd"):
        for attempt in range(4):
            out = tmp_path / f"{parity}{attempt}"
            assert main(["generate", "--out", str(out), "--count", "1", "--seed-parity", parity]) == 0
            assert seed_matches(json.loads((out / "manifest.json").read_text(encoding="utf-8"))["seed"], parity)


# -- a real servoing dataset ------------------------------------------------------------------------------------------

from test_scenarios import catalog_dir  # noqa: E402,F401  (the fixture that builds a small catalogue)


def test_the_oracle_agrees_with_every_pose_of_a_generated_servoing_dataset(tmp_path: Path, catalog_dir: Path) -> None:  # noqa: F811
    config = tmp_path / "servo.json"
    config.write_text(json.dumps({"enabled": True, "objects": {"min": 1, "max": 3}, "depth_m": {"min": 0.3, "max": 0.6}}), encoding="utf-8")
    out = tmp_path / "servo"
    assert main(["generate", "--out", str(out), "--count", "8", "--seed", "2", "--width", "160", "--height", "120",
                 "--catalog", str(catalog_dir / "catalog.json"), "--servoing-config", str(config)]) == 0
    poses = json.loads((out / "poses.json").read_text(encoding="utf-8"))
    assert sum(len(items) for items in poses["images"].values()) >= 8, "the test would prove nothing without poses"
    assert oracle_issues(out) == []


# -- keeping only the solved episodes while generating, and the boxes of every scenario ---------------------------------

def _flag(names: set[str]):
    from hydra_umc_synthetic_data_gen.oracle import episode_issues as real
    from hydra_umc_synthetic_data_gen.validate import ValidationIssue

    def fake(name, extra, plan, width, height):
        return [ValidationIssue("oracle_unsolved", f"{name}: forced")] if name in names else real(name, extra, plan, width, height)

    return fake


def test_the_oracle_filter_keeps_everything_when_the_oracle_agrees(tmp_path: Path) -> None:
    out = tmp_path / "ds"
    assert main(["generate", "--out", str(out), "--count", "8", "--seed", "4", "--safety-config", str(_safety_file(tmp_path)), "--oracle-filter"]) == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["count"] == 8 and manifest["scenario"]["oracle_filter"] == {"dropped": 0}
    assert main(["verify", "--out", str(out), "--oracle"]) == 0


def test_the_oracle_filter_leaves_out_the_unsolved_episodes_and_the_rest_still_verifies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import hydra_umc_synthetic_data_gen.main as generator

    monkeypatch.setattr(generator, "episode_issues", _flag({"scene_0001.bmp", "scene_0003.bmp"}))
    out, safety = tmp_path / "ds", _safety_file(tmp_path)
    assert main(["generate", "--out", str(out), "--count", "6", "--seed", "4", "--safety-config", str(safety), "--oracle-filter"]) == 0
    assert "2 episode(s) left out" in capsys.readouterr().out
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["count"] == 4 and manifest["scenario"]["oracle_filter"] == {"dropped": 2}
    assert sorted(p.name for p in (out / "images").iterdir()) == ["scene_0000.bmp", "scene_0002.bmp", "scene_0004.bmp", "scene_0005.bmp"]
    assert set(json.loads((out / "zones.json").read_text(encoding="utf-8"))["images"]) == {"scene_0000.bmp", "scene_0002.bmp", "scene_0004.bmp", "scene_0005.bmp"}
    monkeypatch.undo()
    assert main(["verify", "--out", str(out), "--oracle", "--regenerate", "--safety-config", str(safety)]) == 0


def test_without_the_oracle_filter_nothing_is_left_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import hydra_umc_synthetic_data_gen.main as generator

    monkeypatch.setattr(generator, "episode_issues", _flag({"scene_0001.bmp"}))
    out = tmp_path / "ds"
    assert main(["generate", "--out", str(out), "--count", "3", "--seed", "4", "--safety-config", str(_safety_file(tmp_path))]) == 0
    assert json.loads((out / "manifest.json").read_text(encoding="utf-8"))["count"] == 3


def test_the_oracle_filter_with_every_episode_unsolved_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import hydra_umc_synthetic_data_gen.main as generator

    monkeypatch.setattr(generator, "episode_issues", _flag({"scene_0000.bmp", "scene_0001.bmp"}))
    assert main(["generate", "--out", str(tmp_path / "ds"), "--count", "2", "--seed", "4", "--safety-config", str(_safety_file(tmp_path)), "--oracle-filter"]) == 1
    assert "solved none" in capsys.readouterr().err


def test_the_oracle_filter_keeps_the_parts_of_an_ultralytics_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import hydra_umc_synthetic_data_gen.main as generator

    monkeypatch.setattr(generator, "episode_issues", _flag({"scene_0002.bmp"}))
    out = tmp_path / "ds"
    args = ["generate", "--out", str(out), "--count", "8", "--seed", "4", "--safety-config", str(_safety_file(tmp_path)), "--oracle-filter",
            "--format", "yolo", "--layout", "ultralytics", "--split", "train=0.75,val=0.25"]
    assert main(args) == 0
    monkeypatch.undo()
    assert main(["verify", "--out", str(out)]) == 0
    assert not list(out.glob("images/*/scene_0002.bmp"))


def test_the_oracle_reads_the_boxes_of_a_plain_dataset(tmp_path: Path) -> None:
    out = tmp_path / "plain"
    assert main(["generate", "--out", str(out), "--count", "3", "--seed", "1"]) == 0
    label = out / "labels" / "scene_0000.txt"
    first = label.read_text(encoding="utf-8").splitlines()[0].split()
    label.write_text(" ".join([first[0], first[1], first[2], "0.001", "0.001"]) + "\n", encoding="utf-8")
    found = [i.detail for i in oracle_issues(out)]
    assert any("less than 2 x 2" in d for d in found) and any("the manifest says" in d for d in found)


def test_the_oracle_flags_a_box_that_leaves_the_image_or_a_foreign_class(tmp_path: Path) -> None:
    out = tmp_path / "plain"
    assert main(["generate", "--out", str(out), "--count", "2", "--seed", "1", "--format", "yolo"]) == 0
    label = out / "labels" / "scene_0001.txt"
    lines = label.read_text(encoding="utf-8").splitlines()
    lines[0] = "99 0.99 0.99 0.2 0.2"
    label.write_text("\n".join(lines) + "\n", encoding="utf-8")
    found = [i.detail for i in oracle_issues(out)]
    assert any("leaves the image" in d for d in found) and any("class that the manifest does not have" in d for d in found)
