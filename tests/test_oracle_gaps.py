# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - tests/test_oracle_gaps.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Exact limits, non-finite numbers, booleans, non-objects, a missing final newline and failures of the independent solver of the labels."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from hydra_umc_synthetic_data_gen import oracle
from hydra_umc_synthetic_data_gen.oracle import oracle_issues, seed_matches, seed_with_parity

NAN = float("nan")
INF = float("inf")


def _folder(tmp_path: Path, labels: dict[str, str], *, scenes: list | None = None, width: object = 100, height: object = 100) -> Path:
    (tmp_path / "labels").mkdir()
    for stem, text in labels.items():
        (tmp_path / "labels" / f"{stem}.txt").write_text(text, encoding="utf-8")
    manifest = {"width": width, "height": height, "classes": ["a", "b"], "format": "yolo",
                "scenes": scenes if scenes is not None else [{"image": f"{stem}.png", "num_components": 1} for stem in labels]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def _kinds(issues: list) -> list[str]:
    return [issue.kind for issue in issues]


# -- seeds ----------------------------------------------------------------------------------------------------------------

def test_unknown_parity_is_refused() -> None:
    with pytest.raises(ValueError, match="parity must be one of"):
        seed_matches(2, "both")


@pytest.mark.parametrize(("seed", "parity", "expected"), [(0, "even", True), (0, "odd", False), (1, "odd", True), (1, "even", False), (7, "any", True)])
def test_parity_of_the_edge_seeds(seed: int, parity: str, expected: bool) -> None:
    assert seed_matches(seed, parity) is expected


def test_seed_with_parity_flips_only_the_last_bit() -> None:
    assert seed_with_parity(4, "even") == 4
    assert seed_with_parity(4, "odd") == 5
    assert seed_with_parity(5, "even") == 4
    assert seed_with_parity(0, "odd") == 1  # never negative


# -- numbers ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", [True, False, NAN, INF, -INF, "1", None, [1], {"a": 1}])
def test_is_number_refuses_booleans_non_finite_and_non_numbers(value: object) -> None:
    assert oracle._is_number(value) is False


@pytest.mark.parametrize("value", [0, -3, 2.5, 1e308])
def test_is_number_accepts_finite_numbers(value: object) -> None:
    assert oracle._is_number(value) is True


# -- reading ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["[1, 2]", "3", "null", '"text"'])
def test_read_refuses_json_that_is_not_an_object(tmp_path: Path, text: str) -> None:
    path = tmp_path / "x.json"
    path.write_text(text, encoding="utf-8")
    issues: list = []
    assert oracle._read(path, issues) is None
    assert _kinds(issues) == ["oracle_unreadable"]
    assert "must hold an object" in issues[0].detail


def test_read_reports_a_broken_and_a_missing_file(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    issues: list = []
    assert oracle._read(broken, issues) is None
    assert oracle._read(tmp_path / "absent.json", issues) is None
    assert _kinds(issues) == ["oracle_unreadable", "oracle_unreadable"]
    assert "cannot be read" in issues[0].detail


# -- overlap and action -----------------------------------------------------------------------------------------------------

def test_boxes_that_only_touch_the_zone_do_not_overlap() -> None:
    assert oracle._area_overlap([0, 0, 50, 50], [0.5, 0.0, 1.0, 1.0], 100, 100) == 0.0  # shares the edge x = 50 only
    assert oracle._area_overlap([0, 0, 50, 50], [0.0, 0.5, 1.0, 1.0], 100, 100) == 0.0  # shares the edge y = 50 only


def test_a_box_without_area_has_no_overlap() -> None:
    assert oracle._area_overlap([10, 10, 0, 20], [0.0, 0.0, 1.0, 1.0], 100, 100) == 0.0
    assert oracle._area_overlap([10, 10, 20, 0], [0.0, 0.0, 1.0, 1.0], 100, 100) == 0.0
    assert oracle._area_overlap([10, 10, -5, 20], [0.0, 0.0, 1.0, 1.0], 100, 100) == 0.0


def test_a_box_inside_the_zone_overlaps_completely_and_half_a_box_overlaps_half() -> None:
    assert oracle._area_overlap([10, 10, 20, 20], [0.0, 0.0, 1.0, 1.0], 100, 100) == 1.0
    assert oracle._area_overlap([40, 0, 20, 10], [0.5, 0.0, 1.0, 1.0], 100, 100) == 0.5


def test_the_action_threshold_is_inclusive() -> None:
    assert oracle._action([("stop", 0.25)], 0.25, None) == "stop"
    assert oracle._action([("stop", 0.2499)], 0.25, None) == "clear"
    assert oracle._action([("slow", 0.25)], 0.25, None) == "slow"
    assert oracle._action([], 0.25, None) == "clear"


def test_the_worst_zone_wins_and_the_band_is_ambiguous_only_when_it_could_change_the_action() -> None:
    assert oracle._action([("slow", 0.9), ("stop", 0.5)], 0.5, None) == "stop"
    assert oracle._action([("slow", 0.9), ("stop", 0.1)], 0.5, 0.1) == "ambiguous"  # the stop is possible inside the band
    assert oracle._action([("slow", 0.9), ("stop", 0.1)], 0.5, 0.2) == "slow"
    assert oracle._action([("stop", 0.9)], 0.5, 0.0) == "stop"  # nothing more severe is possible


# -- safety records -----------------------------------------------------------------------------------------------------------

def _zones(**changes: object) -> dict:
    zones = {"zones": [{"name": "danger", "kind": "stop", "rect": [0.0, 0.0, 0.5, 1.0]}], "min_overlap": 0.5, "images": {}}
    zones.update(changes)
    return zones


def test_safety_refuses_a_boolean_min_overlap_and_a_non_finite_rect() -> None:
    assert _kinds(oracle._safety_issues(_zones(min_overlap=True), 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._safety_issues(_zones(min_overlap=NAN), 100, 100)) == ["oracle_unreadable"]
    bad = _zones(zones=[{"name": "danger", "kind": "stop", "rect": [0.0, 0.0, INF, 1.0]}])
    assert _kinds(oracle._safety_issues(bad, 100, 100)) == ["oracle_unreadable"]
    short = _zones(zones=[{"name": "danger", "kind": "stop", "rect": [0.0, 0.0, 1.0]}])
    assert _kinds(oracle._safety_issues(short, 100, 100)) == ["oracle_unreadable"]


def test_safety_refuses_images_that_are_not_an_object() -> None:
    assert _kinds(oracle._safety_issues(_zones(images=[]), 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._safety_issues({"zones": [], "min_overlap": 0.5}, 100, 100)) == ["oracle_unreadable"]


def test_safety_ignores_zones_that_are_not_objects() -> None:
    zones = _zones(zones=["zone", 3, None, {"name": "danger", "kind": "stop", "rect": [0.0, 0.0, 0.5, 1.0]}])
    assert oracle._safety_issues(zones, 100, 100) == []


@pytest.mark.parametrize("record", [None, [], "x", 3, {}, {"people": "none"}, {"people": None}])
def test_a_safety_record_without_a_list_of_people_is_not_solved(record: object) -> None:
    issues = oracle._safety_image_issues("img", record, {}, 0.5, None, 100, 100)
    assert _kinds(issues) == ["oracle_unsolved"]
    assert "no list of people" in issues[0].detail


@pytest.mark.parametrize("box", [None, "abcd", [1, 2, 3], [1, 2, 3, 4, 5], [1, 2, 3, True], [1, 2, 3, NAN], [1, 2, INF, 4], {"x": 1}])
def test_a_person_without_a_usable_box_is_reported(box: object) -> None:
    record = {"people": [{"box": box}], "expected_action": "clear"}
    issues = oracle._safety_image_issues("img", record, {}, 0.5, None, 100, 100)
    assert _kinds(issues) == ["oracle_unsolved"]
    assert "person 0 has no usable box" in issues[0].detail


def test_a_person_that_is_not_an_object_is_reported() -> None:
    issues = oracle._safety_image_issues("img", {"people": ["x"], "expected_action": "clear"}, {}, 0.5, None, 100, 100)
    assert "person 0 has no usable box" in issues[0].detail


def test_the_recorded_overlap_is_held_to_its_tolerance() -> None:
    rects = {"danger": ("stop", [0.0, 0.0, 0.5, 1.0])}
    box = [0, 0, 100, 100]  # half of it is inside: 0.5
    inside = {"people": [{"box": box, "overlap": {"danger": 0.5 + 2e-4}}], "expected_action": "stop"}
    outside = {"people": [{"box": box, "overlap": {"danger": 0.5 + 3e-4}}], "expected_action": "stop"}
    assert oracle._safety_image_issues("img", inside, rects, 0.5, None, 100, 100) == []
    assert _kinds(oracle._safety_image_issues("img", outside, rects, 0.5, None, 100, 100)) == ["oracle_unsolved"]


@pytest.mark.parametrize("stored", [None, [], "0.5", {}, {"danger": True}, {"danger": NAN}, {"danger": "0.5"}])
def test_a_recorded_overlap_that_is_not_a_finite_number_is_reported(stored: object) -> None:
    rects = {"danger": ("stop", [0.0, 0.0, 0.5, 1.0])}
    record = {"people": [{"box": [0, 0, 100, 100], "overlap": stored}], "expected_action": "stop"}
    issues = oracle._safety_image_issues("img", record, rects, 0.5, None, 100, 100)
    assert _kinds(issues) == ["oracle_unsolved"]
    assert "against zone 'danger'" in issues[0].detail


def test_a_wrong_recorded_action_is_reported() -> None:
    rects = {"danger": ("stop", [0.0, 0.0, 0.5, 1.0])}
    record = {"people": [{"box": [0, 0, 100, 100], "overlap": {"danger": 0.5}}], "expected_action": "clear"}
    issues = oracle._safety_image_issues("img", record, rects, 0.5, None, 100, 100)
    assert "recorded action 'clear', solved 'stop'" in issues[0].detail


# -- pose records -------------------------------------------------------------------------------------------------------------

CAMERA = {"fx": 100.0, "fy": 100.0, "cx": 50.0, "cy": 50.0}


def _pose(**changes: object) -> dict:
    pose = {"translation_m": [0.0, 0.0, 1.0], "rotation_quaternion_wxyz": [1.0, 0.0, 0.0, 0.0], "rotation_rpy_deg": [0.0, 0.0, 0.0]}
    pose.update(changes)
    return pose


def test_a_centred_pose_is_solved() -> None:
    assert oracle._pose_image_issues("img", [_pose()], CAMERA, 100, 100) == []


def test_the_origin_may_project_exactly_onto_the_edge_of_the_image_but_not_past_it() -> None:
    on_edge = _pose(translation_m=[0.5, 0.5, 1.0])  # u = v = 100 = width = height
    past_edge = _pose(translation_m=[0.5 + 1e-6, 0.5, 1.0])
    at_zero = _pose(translation_m=[-0.5, -0.5, 1.0])  # u = v = 0
    assert oracle._pose_image_issues("img", [on_edge, at_zero], CAMERA, 100, 100) == []
    issues = oracle._pose_image_issues("img", [past_edge], CAMERA, 100, 100)
    assert "outside the 100x100 image" in issues[0].detail


@pytest.mark.parametrize("z", [0.0, -1.0])
def test_a_part_on_or_behind_the_camera_is_reported(z: float) -> None:
    issues = oracle._pose_image_issues("img", [_pose(translation_m=[0.0, 0.0, z])], CAMERA, 100, 100)
    assert [issue.detail.split(": ", 1)[1] for issue in issues] == ["object 0: the part is not in front of the camera"]


@pytest.mark.parametrize("field", ["translation_m", "rotation_quaternion_wxyz", "rotation_rpy_deg"])
@pytest.mark.parametrize("bad", [None, "abc", 5, [1, 2], [True, 0, 0], [NAN, 0, 0], [INF, 0, 0, 0], {"x": 1}])
def test_a_pose_made_of_the_wrong_things_is_reported(field: str, bad: object) -> None:
    issues = oracle._pose_image_issues("img", [_pose(**{field: bad})], CAMERA, 100, 100)
    assert _kinds(issues) == ["oracle_unsolved"]
    assert "three numbers, four numbers and three numbers" in issues[0].detail


def test_a_pose_that_is_not_an_object_or_a_list_is_handled() -> None:
    assert _kinds(oracle._pose_image_issues("img", ["x"], CAMERA, 100, 100)) == ["oracle_unsolved"]
    assert oracle._pose_image_issues("img", None, CAMERA, 100, 100) == []
    assert oracle._pose_image_issues("img", {"a": 1}, CAMERA, 100, 100) == []


def test_a_quaternion_that_is_not_a_unit_is_reported_and_the_sign_does_not_matter() -> None:
    issues = oracle._pose_image_issues("img", [_pose(rotation_quaternion_wxyz=[2.0, 0.0, 0.0, 0.0])], CAMERA, 100, 100)
    assert any("not a unit quaternion" in issue.detail for issue in issues)
    assert oracle._pose_image_issues("img", [_pose(rotation_quaternion_wxyz=[-1.0, 0.0, 0.0, 0.0])], CAMERA, 100, 100) == []


def test_a_quaternion_that_does_not_follow_from_the_angles_is_reported() -> None:
    half = math.sqrt(0.5)
    issues = oracle._pose_image_issues("img", [_pose(rotation_quaternion_wxyz=[half, half, 0.0, 0.0])], CAMERA, 100, 100)
    assert [issue.detail for issue in issues] == ["img: object 0: the quaternion does not follow from the roll, pitch and yaw"]
    assert oracle._pose_image_issues("img", [_pose(rotation_rpy_deg=[90.0, 0.0, 0.0], rotation_quaternion_wxyz=[half, half, 0.0, 0.0])], CAMERA, 100, 100) == []


def test_the_poses_refuse_a_camera_without_finite_intrinsics() -> None:
    assert _kinds(oracle._pose_issues({"camera": {"fx": 1, "fy": 1, "cx": 1}, "images": {}}, 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._pose_issues({"camera": {"fx": True, "fy": 1, "cx": 1, "cy": 1}, "images": {}}, 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._pose_issues({"camera": {"fx": NAN, "fy": 1, "cx": 1, "cy": 1}, "images": {}}, 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._pose_issues({"camera": [], "images": {}}, 100, 100)) == ["oracle_unreadable"]
    assert _kinds(oracle._pose_issues({"camera": CAMERA, "images": []}, 100, 100)) == ["oracle_unreadable"]
    assert oracle._pose_issues({"camera": CAMERA, "images": {}}, 100, 100) == []


# -- boxes of a dataset -------------------------------------------------------------------------------------------------------

def test_a_box_of_exactly_two_pixels_is_kept_and_a_thinner_one_is_not(tmp_path: Path) -> None:
    folder = _folder(tmp_path, {"ok": "0 0.5 0.5 0.02 0.02", "thin": "0 0.5 0.5 0.0199 0.5"})  # no newline at the end of the file
    issues = oracle_issues(folder)
    assert [issue.detail.split(":")[0] for issue in issues] == ["thin"]
    assert "less than 2 x 2 pixels" in issues[0].detail


def test_a_box_may_overhang_the_image_by_half_a_pixel_and_no_more(tmp_path: Path) -> None:
    # 64 px wide image, boxes of 8 px (all of these fractions are exact in binary): left = -0.5 px is kept, left = -1 px is not
    folder = _folder(tmp_path, {"edge": "0 0.0546875 0.5 0.125 0.25\n", "past": "0 0.046875 0.5 0.125 0.25\n"}, width=64, height=64)
    issues = oracle_issues(folder)
    assert [issue.detail for issue in issues] == ["past: line 1 leaves the image"]


def test_the_manifest_count_of_boxes_is_checked_with_and_without_a_final_newline(tmp_path: Path) -> None:
    scenes = [{"image": "a.png", "num_components": 2}, {"image": "b.png", "num_components": 1}, {"image": "c.png", "num_components": True}]
    folder = _folder(tmp_path, {"a": "0 0.5 0.5 0.1 0.1", "b": "0 0.5 0.5 0.1 0.1\n\n  \n", "c": "0 0.5 0.5 0.1 0.1\n"}, scenes=scenes)
    issues = oracle_issues(folder)
    assert [issue.detail for issue in issues] == ["a: 1 box(es) in the labels, the manifest says 2"]


def test_a_class_outside_the_manifest_and_a_line_that_is_not_a_box_are_reported(tmp_path: Path) -> None:
    folder = _folder(tmp_path, {"a": "2 0.5 0.5 0.1 0.1\n-1 0.5 0.5 0.1 0.1\n", "b": "x 0.5 0.5 0.1 0.1\n", "c": "0 0.5 0.5 0.1\n", "d": "0 0.5 nan 0.1 0.1\n"},
                     scenes=[{"image": s + ".png"} for s in "abcd"])
    details = [issue.detail for issue in oracle_issues(folder)]
    assert details.count("a: line 1 names a class that the manifest does not have") == 1
    assert "a: line 2 names a class that the manifest does not have" in details
    assert "b: line 1 is not a box" in details
    assert "c: line 1 is not a box" in details
    assert not any(detail.startswith("d:") and "is not a box" in detail for detail in details)  # nan parses as a number; it is a box that leaves the image or is too thin


def test_a_missing_label_file_is_left_to_verify(tmp_path: Path) -> None:
    folder = _folder(tmp_path, {"a": "0 0.5 0.5 0.1 0.1\n"}, scenes=[{"image": "a.png"}, {"image": "missing.png"}])
    assert oracle_issues(folder) == []


def test_scenes_that_are_not_usable_are_skipped_and_other_formats_are_not_read(tmp_path: Path) -> None:
    folder = _folder(tmp_path, {"a": "9 0.5 0.5 0.0 0.0\n"}, scenes=["a", {"image": 3}, {"nothing": 1}])
    assert oracle_issues(folder) == []
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(format="coco", scenes=[{"image": "a.png"}])
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert oracle_issues(folder) == []


def test_the_ultralytics_layout_reads_the_labels_of_the_split(tmp_path: Path) -> None:
    (tmp_path / "labels" / "val").mkdir(parents=True)
    (tmp_path / "labels" / "val" / "a.txt").write_text("5 0.5 0.5 0.1 0.1\n", encoding="utf-8")
    manifest = {"width": 100, "height": 100, "classes": ["a"], "layout": "ultralytics", "scenes": [{"image": "a.png", "split": "val"}, {"image": "b.png", "split": 7}]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert [issue.detail for issue in oracle_issues(tmp_path)] == ["a: line 1 names a class that the manifest does not have"]


# -- the folder ---------------------------------------------------------------------------------------------------------------

def test_an_empty_folder_has_nothing_to_solve(tmp_path: Path) -> None:
    assert oracle_issues(tmp_path) == []


@pytest.mark.parametrize("size", [(True, 100), (100, False), (0, 100), (100, -1), (100.0, 100), ("100", 100), (None, 100)])
def test_a_manifest_without_a_usable_size_is_reported(tmp_path: Path, size: tuple) -> None:
    (tmp_path / "manifest.json").write_text(json.dumps({"width": size[0], "height": size[1]}), encoding="utf-8")
    issues = oracle_issues(tmp_path)
    assert _kinds(issues) == ["oracle_unreadable"]
    assert "no usable width and height" in issues[0].detail


def test_a_manifest_that_is_not_an_object_or_is_broken_stops_the_oracle(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("[]", encoding="utf-8")
    assert _kinds(oracle_issues(tmp_path)) == ["oracle_unreadable"]
    (tmp_path / "manifest.json").write_text("{", encoding="utf-8")
    assert _kinds(oracle_issues(tmp_path)) == ["oracle_unreadable"]


def test_a_zones_file_that_is_broken_is_reported_next_to_the_manifest(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text(json.dumps({"width": 10, "height": 10}), encoding="utf-8")
    (tmp_path / "zones.json").write_text("[1]", encoding="utf-8")
    (tmp_path / "poses.json").write_text("{", encoding="utf-8")
    assert _kinds(oracle_issues(tmp_path)) == ["oracle_unreadable", "oracle_unreadable"]


def test_zones_without_a_manifest_are_reported_not_ignored(tmp_path: Path) -> None:
    (tmp_path / "zones.json").write_text("{}", encoding="utf-8")
    assert _kinds(oracle_issues(tmp_path)) == ["oracle_unreadable"]
