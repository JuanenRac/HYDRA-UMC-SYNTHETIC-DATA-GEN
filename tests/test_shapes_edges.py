# =============================================================================
# HYDRA-UMC-SYNTHETIC-DATA-GEN - tests/test_shapes_edges.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The polygons, the STL files and the catalogue of parts: what is drawn exactly, and what is refused (a file outside the folder included)."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from hydra_umc_synthetic_data_gen.shapes import (
    CatalogError,
    convex_hull,
    fit_polygon,
    load_catalog,
    painted_spans,
    parse_stl,
    parse_stl_mesh,
    polygon_spans,
    resolve_inside,
    spans_box,
)

SQUARE = [(0, 0), (4, 0), (4, 4), (0, 4)]


def binary_stl(triangles: list[tuple[tuple[float, float, float], ...]], header: bytes = b"x" * 80) -> bytes:
    body = b"".join(b"\0" * 12 + b"".join(struct.pack("<3f", *v) for v in tri) + b"\0\0" for tri in triangles)
    return header + struct.pack("<I", len(triangles)) + body


def ascii_stl(vertices: list[str]) -> bytes:
    return ("solid t\n" + "\n".join(f"vertex {v}" for v in vertices) + "\nendsolid t\n").encode()


def test_the_hull_keeps_the_corners_in_counter_clockwise_order_and_drops_what_is_inside() -> None:
    hull = convex_hull([(0, 0), (4, 0), (2, 2), (4, 4), (0, 4), (2, 0), (0, 0)])
    assert hull == [(0, 0), (4, 0), (4, 4), (0, 4)]
    assert convex_hull([(1, 1), (1, 1)]) == [(1, 1)] and convex_hull([(2, 2), (1, 1)]) == [(1, 1), (2, 2)] and convex_hull([]) == []
    assert convex_hull([(0, 0), (1, 1), (2, 2), (3, 3)]) == [(0, 0), (3, 3)]  # points on a line have no area


def test_the_spans_of_a_polygon_are_the_pixels_whose_centre_is_inside_and_are_clipped_to_the_canvas() -> None:
    assert polygon_spans(SQUARE, 10, 10) == [(y, 0, 4) for y in range(4)]
    assert polygon_spans(SQUARE, 3, 2) == [(0, 0, 3), (1, 0, 3)]  # clipped on the right and at the bottom
    assert polygon_spans([(-5, -5), (50, -5), (50, 50), (-5, 50)], 6, 4) == [(y, 0, 6) for y in range(4)]
    assert polygon_spans([(0, 0), (4, 0)], 10, 10) == [] and polygon_spans([], 10, 10) == []
    triangle = polygon_spans([(0, 0), (8, 0), (0, 8)], 10, 10)
    assert [stop - first for _row, first, stop in triangle] == sorted((stop - first for _row, first, stop in triangle), reverse=True)


def test_the_box_of_the_spans_is_where_the_pixels_are() -> None:
    assert spans_box([]) is None
    assert spans_box(polygon_spans(SQUARE, 10, 10)) == (0, 0, 4, 4)
    assert spans_box([(2, 3, 7), (3, 1, 5)]) == (1, 2, 6, 2)


def test_a_hole_takes_pixels_out_of_a_polygon_and_a_hole_outside_takes_nothing() -> None:
    hole = [(1, 1), (3, 1), (3, 3), (1, 3)]
    painted = painted_spans(SQUARE, [hole], 10, 10)
    pixels = {(row, column) for row, first, stop in painted for column in range(first, stop)}
    assert len(pixels) == 16 - 4 and (1, 1) not in pixels and (2, 2) not in pixels and (0, 0) in pixels and (3, 3) in pixels
    assert painted_spans(SQUARE, [], 10, 10) == polygon_spans(SQUARE, 10, 10)
    far = [(20, 20), (22, 20), (22, 22), (20, 22)]
    assert painted_spans(SQUARE, [far], 30, 30) == polygon_spans(SQUARE, 30, 30)
    everything = [(-1, -1), (9, -1), (9, 9), (-1, 9)]
    assert painted_spans(SQUARE, [everything], 10, 10) == []
    edge = painted_spans(SQUARE, [[(0, 0), (2, 0), (2, 4), (0, 4)]], 10, 10)
    assert {(first, stop) for _row, first, stop in edge} == {(2, 4)}  # a hole on the edge leaves one piece


def test_a_polygon_in_a_unit_box_is_placed_in_the_box_of_the_canvas() -> None:
    assert fit_polygon([(0, 0), (1, 0), (1, 1), (0, 1)], 10, 20, 5, 3) == ((10, 20), (14, 20), (14, 22), (10, 22))
    assert fit_polygon([(0.5, 0.5)], 0, 0, 11, 11) == ((5, 5),)


def test_a_binary_stl_gives_its_distinct_vertices_and_its_triangles() -> None:
    data = binary_stl([((0, 0, 0), (1, 0, 0), (0, 1, 0)), ((1, 0, 0), (0, 1, 0), (1, 1, 0))])
    vertices, mesh = parse_stl_mesh(data)
    assert len(vertices) == 4 and len(mesh) == 2 and mesh[0] == ((0, 0, 0), (1, 0, 0), (0, 1, 0))
    assert sorted(parse_stl(data)) == sorted(vertices)


def test_a_binary_stl_with_no_triangle_too_many_or_a_vertex_that_is_not_finite_is_refused() -> None:
    with pytest.raises(CatalogError, match="0 triangle"):
        parse_stl(b"x" * 80 + struct.pack("<I", 0), "part")
    with pytest.raises(CatalogError, match="limit is 1"):
        parse_stl(binary_stl([((0, 0, 0), (1, 0, 0), (0, 1, 0))] * 2), "part", max_triangles=1)
    with pytest.raises(CatalogError, match="not a finite"):
        parse_stl(binary_stl([((0, 0, 0), (float("nan"), 0, 0), (0, 1, 0))]), "part")
    with pytest.raises(CatalogError, match="not a finite"):
        parse_stl(binary_stl([((0, 0, 0), (float("inf"), 0, 0), (0, 1, 0))]), "part")


def test_an_ascii_stl_is_read_and_a_file_that_is_neither_form_is_refused() -> None:
    vertices, mesh = parse_stl_mesh(ascii_stl(["0 0 0", "1 0 0", "0 1 0", "1 1 0", "0 1 0", "1 0 0"]))
    assert len(vertices) == 4 and len(mesh) == 2
    assert len(parse_stl(ascii_stl(["0 0 0", "1 0 0"]))) == 2  # an incomplete last triangle still gives its vertices
    for data, words in ((b"\xff\xfe not text \xff", "neither"), (b"hello world", "neither"), (b"solid empty\nendsolid\n", "no vertex"),
                        (ascii_stl(["0 0 x"]), "not a number"), (ascii_stl(["0 0 nan"]), "not a finite"), (ascii_stl(["0 0 inf"]), "not a finite")):
        with pytest.raises(CatalogError, match=words):
            parse_stl(data, "part")


def test_an_ascii_stl_with_more_triangles_than_the_limit_is_refused() -> None:
    with pytest.raises(CatalogError, match="more than 2 triangles"):
        parse_stl(ascii_stl([f"{n} 0 0" for n in range(7)]), "part", max_triangles=2)


def test_a_binary_file_whose_size_does_not_match_its_count_is_read_as_text_and_refused() -> None:
    data = binary_stl([((0, 0, 0), (1, 0, 0), (0, 1, 0))])[:-3]
    with pytest.raises(CatalogError):
        parse_stl(data, "part")


@pytest.mark.parametrize("relative", ["", " part.stl", "part.stl ", "/part.stl", "\\part.stl", "C:part.stl", "C:\\part.stl", "../outside.stl", "sub/../../outside.stl", "missing.stl", "sub"])
def test_a_part_file_must_be_a_file_inside_the_folder_of_the_catalogue(tmp_path: Path, relative: str) -> None:
    root = tmp_path / "catalog"
    (root / "sub").mkdir(parents=True)
    (root / "part.stl").write_bytes(b"x")
    (tmp_path / "outside.stl").write_bytes(b"x")
    with pytest.raises(CatalogError):
        resolve_inside(root, root, relative, "part 0")


def test_a_part_file_inside_is_found_from_the_folder_of_the_file_that_names_it(tmp_path: Path) -> None:
    root = tmp_path / "catalog"
    (root / "sub").mkdir(parents=True)
    (root / "part.stl").write_bytes(b"x")
    (root / "sub" / "mesh.stl").write_bytes(b"x")
    assert resolve_inside(root, root, "part.stl", "p") == (root / "part.stl").resolve()
    assert resolve_inside(root, root / "sub", "../part.stl", "p") == (root / "part.stl").resolve()
    assert resolve_inside(root, root / "sub", "mesh.stl", "p") == (root / "sub" / "mesh.stl").resolve()
    with pytest.raises(CatalogError, match="leaves the folder"):
        resolve_inside(root, root / "sub", "../../part.stl", "p")


def write_catalog(folder: Path, document: object) -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / "catalog.json"
    path.write_text(document if isinstance(document, str) else json.dumps(document), encoding="utf-8")
    return path


PART = {"label": "bolt", "stl": "bolt.stl"}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "catalog"
    root.mkdir()
    (root / "bolt.stl").write_bytes(binary_stl([((0, 0, 0), (10, 0, 0), (0, 10, 5)), ((10, 0, 0), (0, 10, 5), (10, 10, 5))]))
    return root


@pytest.mark.parametrize(
    "document",
    [
        "{not json", "[]", {}, {"parts": []}, {"parts": "x"}, {"parts": [PART], "extra": 1},
        {"parts": [PART], "unit_scale": 0}, {"parts": [PART], "unit_scale": True}, {"parts": [PART], "unit_scale": 1001}, {"parts": [PART], "unit_scale": 10**400},
        {"parts": [PART], "unit_scale": "0.001"},
        {"parts": [PART], "max_triangles": 0}, {"parts": [PART], "max_triangles": 300001}, {"parts": [PART], "max_triangles": 1.5}, {"parts": [PART], "max_triangles": True},
        {"parts": [PART], "silhouette": "round"}, {"parts": [PART], "holes": "fill"}, {"parts": [PART], "holes": "keep"},
        {"parts": [PART], "urdf_joints": "all"},
        {"parts": [PART], "concave_max_triangles": 0}, {"parts": [PART], "concave_max_triangles": True},
        {"parts": [PART] * 201},
        {"parts": ["bolt"]}, {"parts": [{"label": "bolt"}]}, {"parts": [{"label": "bolt", "stl": "bolt.stl", "urdf": "x.urdf"}]},
        {"parts": [{**PART, "extra": 1}]}, {"parts": [{**PART, "label": ""}]}, {"parts": [{**PART, "label": "-bolt"}]}, {"parts": [{**PART, "label": "a" * 65}]},
        {"parts": [{**PART, "label": 5}]}, {"parts": [{**PART, "scale": 0}]}, {"parts": [{**PART, "scale": True}]}, {"parts": [{**PART, "scale": 10**400}]},
        {"parts": [{**PART, "stl": 5}]}, {"parts": [{**PART, "stl": "../bolt.stl"}]}, {"parts": [{**PART, "stl": "none.stl"}]},
    ],
)
def test_a_catalogue_that_is_not_one_is_refused(folder: Path, document: object) -> None:
    with pytest.raises(CatalogError):
        load_catalog(write_catalog(folder, document))


def test_a_missing_catalogue_is_refused_without_naming_its_path(tmp_path: Path) -> None:
    with pytest.raises(CatalogError) as caught:
        load_catalog(tmp_path / "none.json")
    assert str(tmp_path) not in str(caught.value)


def test_a_good_catalogue_gives_its_parts_in_metres_with_the_hash_of_each_file(folder: Path) -> None:
    import hashlib

    catalog = load_catalog(write_catalog(folder, {"unit_scale": 0.001, "parts": [PART, {"label": "big", "stl": "bolt.stl", "scale": 1}]}))
    assert [part.label for part in catalog.parts] == ["bolt", "big"] and catalog.unit_scale == 0.001
    assert catalog.parts[0].source_sha256 == hashlib.sha256((folder / "bolt.stl").read_bytes()).hexdigest()
    small = max(abs(c) for point in catalog.parts[0].points for c in point)
    large = max(abs(c) for point in catalog.parts[1].points for c in point)
    assert small == pytest.approx(0.01) and large == pytest.approx(10.0)
    assert catalog.parts[0].triangles == ()


def test_a_part_file_larger_than_the_limit_is_refused(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hydra_umc_synthetic_data_gen import shapes

    monkeypatch.setattr(shapes, "MAX_FILE_BYTES", 10)
    with pytest.raises(CatalogError, match="larger than"):
        load_catalog(write_catalog(folder, {"parts": [PART]}))
