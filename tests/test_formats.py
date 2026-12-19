import json

import pytest

from core.formats import read_yolo, write_yolo, read_voc, write_voc, read_coco, write_coco
from core.shapes import Box

CLASSES = ["dog", "person", "cat"]
W, H = 640, 480


def boxes_equal(a, b, tol=0.5):
    assert len(a) == len(b)
    for p, q in zip(a, b):
        assert p.classes == q.classes
        for u, v in zip((p.x1, p.y1, p.x2, p.y2), (q.x1, q.y1, q.x2, q.y2)):
            assert abs(u - v) <= tol


BOXES = [Box(10, 20, 110, 220, "dog"), Box(300, 100, 640, 480, "cat")]


def test_yolo_roundtrip(tmp_path):
    path = tmp_path / "a.txt"
    write_yolo(path, BOXES, CLASSES, W, H)
    boxes_equal(read_yolo(path, CLASSES, W, H), BOXES)


def test_yolo_output_follows_yolov5_rules(tmp_path):
    path = tmp_path / "a.txt"
    reversed_box = Box(110, 220, 10, 20, "dog")         # reverse drag
    outside_box = Box(-5, -5, 700, 500, "person")       # beyond the image edges
    write_yolo(path, [reversed_box, outside_box], CLASSES, W, H)

    for line in path.read_text().splitlines():
        values = line.split()
        assert len(values) == 5
        assert all(0 <= float(v) <= 1 for v in values[1:])
        assert float(values[3]) > 0 and float(values[4]) > 0


def test_yolo_skips_unknown_classes(tmp_path):
    path = tmp_path / "a.txt"
    write_yolo(path, [Box(0, 0, 10, 10, "unknown")], CLASSES, W, H)
    assert path.read_text() == ""


def test_yolo_repairs_old_bad_files(tmp_path):
    path = tmp_path / "a.txt"
    # old versions wrote negative sizes for reverse drags and values slightly over 1 at edges
    path.write_text("0 0.25 0.5 -0.1 -0.2\n2 0.9 0.9 0.2 1.002\n9 0.5 0.5 0.1 0.1\n")
    boxes = read_yolo(path, CLASSES, W, H)

    assert len(boxes) == 2      # unknown class index 9 is skipped
    for box in boxes:
        assert 0 <= box.x1 <= box.x2 <= W and 0 <= box.y1 <= box.y2 <= H
    boxes_equal(boxes[:1], [Box(128, 192, 192, 288, "dog")])


def test_voc_roundtrip(tmp_path):
    path = tmp_path / "a.xml"
    write_voc(path, tmp_path / "a.jpg", BOXES, CLASSES, W, H)
    boxes_equal(read_voc(path, W, H), BOXES)


def test_voc_repairs_swapped_and_outside_coordinates(tmp_path):
    path = tmp_path / "a.xml"
    path.write_text("""<annotation><object><name>dog</name>
        <bndbox><xmin>200</xmin><ymin>300</ymin><xmax>-10</xmax><ymax>900</ymax></bndbox>
        </object></annotation>""")
    boxes_equal(read_voc(path, W, H), [Box(0, 300, 200, 480, "dog")])


def test_coco_roundtrip(tmp_path):
    path = tmp_path / "annotations.json"
    write_coco(path, "a.jpg", BOXES, CLASSES, W, H)
    boxes_equal(read_coco(path, "a.jpg", CLASSES, W, H), BOXES)
    assert read_coco(path, "missing.jpg", CLASSES, W, H) == []


def test_coco_merges_images_across_saves(tmp_path):
    path = tmp_path / "annotations.json"
    write_coco(path, "a.jpg", BOXES, CLASSES, W, H)
    write_coco(path, "b.jpg", [Box(1, 2, 3, 4, "person")], CLASSES, W, H)
    write_coco(path, "a.jpg", [Box(5, 5, 50, 50, "cat")], CLASSES, W, H)   # re-save a.jpg

    data = json.loads(path.read_text())
    assert [img["file_name"] for img in data["images"]] == ["a.jpg", "b.jpg"]
    assert [img["id"] for img in data["images"]] == [0, 1]
    assert [annot["id"] for annot in data["annotations"]] == list(range(len(data["annotations"])))

    boxes_equal(read_coco(path, "a.jpg", CLASSES, W, H), [Box(5, 5, 50, 50, "cat")])
    boxes_equal(read_coco(path, "b.jpg", CLASSES, W, H), [Box(1, 2, 3, 4, "person")])
