import json

import numpy as np
import pytest

from core.formats import (AutoLabelFormat, label_path, save_annotations, load_annotations,
                          read_yolo, read_voc, read_coco, write_coco)
from core.shapes import Annotation

CLASSES = ["dog", "person", "cat"]
W, H = 640, 480

BOX = Annotation.from_box(10, 20, 110, 220, "dog")
TRIANGLE = Annotation([[(100, 100), (300, 120), (180, 400)]], "cat")
TWO_PARTS = Annotation([[(10, 10), (60, 10), (60, 60), (10, 60)],
                        [(200, 10), (260, 10), (260, 70)]], "person")


def assert_points_close(a, b, tol=0.5):
    assert np.allclose(np.array(a, dtype=float), np.array(b, dtype=float), atol=tol)


def save_and_load(tmp_path, format, annotations):
    image = tmp_path / "img.jpg"
    path = save_annotations(format, image, annotations, CLASSES, W, H)
    return path, load_annotations(format, image, CLASSES, W, H)


def test_each_format_has_its_own_folder(tmp_path):
    image = tmp_path / "img.jpg"
    paths = {label_path(f, image).relative_to(tmp_path).as_posix() for f in AutoLabelFormat}
    assert paths == {"yolo/img.txt", "voc/img.xml", "yolo_seg/img.txt", "coco/annotations.json", "yolo_obb/img.txt"}


@pytest.mark.parametrize("format", list(AutoLabelFormat))
def test_box_roundtrip_in_every_format(tmp_path, format):
    _, loaded = save_and_load(tmp_path, format, [BOX])
    assert len(loaded) == 1 and loaded[0].classes == "dog"
    assert_points_close(loaded[0].box(), BOX.box())
    assert loaded[0].is_box()


@pytest.mark.parametrize("format", [AutoLabelFormat.YOLO, AutoLabelFormat.PascalVOC])
def test_box_formats_save_polygons_as_boxes(tmp_path, format):
    _, loaded = save_and_load(tmp_path, format, [TRIANGLE])
    assert loaded[0].is_box()
    assert_points_close(loaded[0].box(), (100, 100, 300, 400))


@pytest.mark.parametrize("format", [AutoLabelFormat.YOLOSeg, AutoLabelFormat.COCO])
def test_polygon_formats_keep_the_outline(tmp_path, format):
    _, loaded = save_and_load(tmp_path, format, [TRIANGLE])
    assert_points_close(loaded[0].parts[0], TRIANGLE.parts[0])


def test_coco_keeps_every_part(tmp_path):
    _, loaded = save_and_load(tmp_path, AutoLabelFormat.COCO, [TWO_PARTS])
    assert len(loaded[0].parts) == 2
    assert_points_close(loaded[0].parts[1], TWO_PARTS.parts[1])


def test_yolo_seg_merges_parts_into_one_outline(tmp_path):
    _, loaded = save_and_load(tmp_path, AutoLabelFormat.YOLOSeg, [TWO_PARTS])
    assert len(loaded[0].parts) == 1
    assert_points_close(loaded[0].box(), TWO_PARTS.box())
    # every original point is still on the merged outline
    merged = {(round(x), round(y)) for x, y in loaded[0].parts[0]}
    assert all((x, y) in merged for part in TWO_PARTS.parts for x, y in part)


def test_yolo_obb_writes_the_rotated_box(tmp_path):
    diamond = Annotation([[(200, 100), (300, 200), (200, 300), (100, 200)]], "dog")
    path, loaded = save_and_load(tmp_path, AutoLabelFormat.YOLOOBB, [diamond])

    values = path.read_text().split()
    assert len(values) == 9     # class + 4 corners
    corners = sorted((round(x), round(y)) for x, y in loaded[0].parts[0])
    assert corners == sorted([(200, 100), (300, 200), (200, 300), (100, 200)])


@pytest.mark.parametrize("format", [AutoLabelFormat.YOLO, AutoLabelFormat.YOLOSeg, AutoLabelFormat.YOLOOBB])
def test_yolo_output_is_normalized_and_writes_classes(tmp_path, format):
    outside = Annotation([[(-50, -50), (700, -10), (700, 500), (-20, 520)]], "person")
    path, _ = save_and_load(tmp_path, format, [outside, TRIANGLE])

    for line in path.read_text().splitlines():
        assert all(0 <= float(v) <= 1 for v in line.split()[1:])
    assert (path.parent / "classes.txt").read_text().split() == CLASSES


def test_unknown_classes_are_skipped(tmp_path):
    path, loaded = save_and_load(tmp_path, AutoLabelFormat.YOLO, [Annotation.from_box(0, 0, 10, 10, "unknown")])
    assert path.read_text() == "" and loaded == []


def test_missing_label_file_loads_nothing(tmp_path):
    assert load_annotations(AutoLabelFormat.COCO, tmp_path / "img.jpg", CLASSES, W, H) == []


def test_yolo_reader_tells_box_and_polygon_apart_and_repairs_bad_values(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("0 0.25 0.5 -0.1 -0.2\n"           # box with negative size (old bug)
                    "2 0.1 0.1 0.5 0.1 0.3 1.2\n"      # polygon, one value over 1
                    "1 0.5 0.5 0.1\n"                  # broken line
                    "9 0.5 0.5 0.1 0.1\n")             # unknown class index
    boxes = read_yolo(path, CLASSES, W, H)

    assert [a.classes for a in boxes] == ["dog", "cat"]
    assert boxes[0].is_box()
    assert_points_close(boxes[0].box(), (128, 192, 192, 288))
    assert_points_close(boxes[1].parts[0], [(64, 48), (320, 48), (192, 480)])


def test_voc_repairs_swapped_and_outside_coordinates(tmp_path):
    path = tmp_path / "a.xml"
    path.write_text("""<annotation><object><name>dog</name>
        <bndbox><xmin>200</xmin><ymin>300</ymin><xmax>-10</xmax><ymax>900</ymax></bndbox>
        </object></annotation>""")
    assert_points_close(read_voc(path, W, H)[0].box(), (0, 300, 200, 480))


def test_coco_falls_back_to_bbox_without_polygon(tmp_path):
    path = tmp_path / "annotations.json"
    path.write_text(json.dumps({
        "images": [{"id": 0, "file_name": "a.jpg", "width": W, "height": H}],
        "annotations": [{"image_id": 0, "category_id": 0, "bbox": [10, 20, 100, 50], "segmentation": []}],
    }))
    loaded = read_coco(path, "a.jpg", CLASSES, W, H)
    assert loaded[0].is_box()
    assert_points_close(loaded[0].box(), (10, 20, 110, 70))


def test_coco_merges_images_across_saves(tmp_path):
    path = tmp_path / "annotations.json"
    write_coco(path, "a.jpg", [BOX, TRIANGLE], CLASSES, W, H)
    write_coco(path, "b.jpg", [Annotation.from_box(1, 2, 3, 4, "person")], CLASSES, W, H)
    write_coco(path, "a.jpg", [Annotation.from_box(5, 5, 50, 50, "cat")], CLASSES, W, H)   # re-save a.jpg

    data = json.loads(path.read_text())
    assert [img["file_name"] for img in data["images"]] == ["a.jpg", "b.jpg"]
    assert [img["id"] for img in data["images"]] == [0, 1]
    assert [annot["id"] for annot in data["annotations"]] == list(range(len(data["annotations"])))

    assert_points_close(read_coco(path, "a.jpg", CLASSES, W, H)[0].box(), (5, 5, 50, 50))
    assert_points_close(read_coco(path, "b.jpg", CLASSES, W, H)[0].box(), (1, 2, 3, 4))
