import cv2
import numpy as np

from core.shapes import Annotation, mask_to_polygon, merge_parts


def test_from_box_and_is_box():
    ann = Annotation.from_box(120, 50, 20, 10, "dog")
    assert ann.box() == (20, 10, 120, 50)
    assert ann.is_box()
    assert not Annotation([[(0, 0), (10, 0), (12, 10), (0, 10)]]).is_box()


def test_fixed_clips_and_drops_empty_shapes():
    ann = Annotation([[(-10, 5), (200, 5), (200, 80)], [(1, 1), (2, 2)]], "dog").fixed(100, 40)
    assert ann.parts == [[(0, 5), (100, 5), (100, 40)]]
    assert Annotation([[(-5, -5), (-1, -5), (-1, -1)]]).fixed(100, 40) is None


def test_rotated_box_of_a_diamond():
    ann = Annotation([[(50, 0), (100, 50), (50, 100), (0, 50)]])
    corners = sorted((round(x), round(y)) for x, y in ann.rotated_box())
    assert corners == [(0, 50), (50, 0), (50, 100), (100, 50)]


def test_mask_to_polygon_empty():
    assert mask_to_polygon(np.zeros((10, 10), bool)) is None


def test_mask_to_polygon_follows_the_outline():
    mask = np.zeros((200, 200), np.uint8)
    triangle = np.array([[20, 180], [180, 180], [100, 20]], np.int32)
    cv2.fillPoly(mask, [triangle], 1)

    ann = mask_to_polygon(mask)
    assert len(ann.parts) == 1
    assert len(ann.parts[0]) < 10                   # simplified, not every boundary pixel
    filled = np.zeros_like(mask)
    cv2.fillPoly(filled, [np.array(ann.parts[0], np.int32)], 1)
    overlap = (filled & mask).sum() / (filled | mask).sum()
    assert overlap > 0.97


def test_mask_to_polygon_keeps_both_parts_of_an_occluded_object():
    mask = np.zeros((100, 100), bool)
    mask[10:60, 10:30] = True       # left half of a person
    mask[10:60, 40:55] = True       # right half, split by a pole
    ann = mask_to_polygon(mask)
    assert len(ann.parts) == 2
    assert ann.box() == (10, 10, 54, 59)


def test_mask_to_polygon_ignores_small_noise():
    mask = np.zeros((100, 100), bool)
    mask[20:80, 20:80] = True
    mask[95:97, 95:97] = True       # a few stray pixels
    ann = mask_to_polygon(mask)
    assert len(ann.parts) == 1
    assert ann.box() == (20, 20, 79, 79)


def test_merge_parts_covers_every_part():
    parts = [[(0, 0), (10, 0), (10, 10), (0, 10)], [(20, 0), (30, 0), (30, 10), (20, 10)]]
    merged = merge_parts(parts)
    assert all(p in merged for part in parts for p in part)

    mask = np.zeros((20, 40), np.uint8)
    cv2.fillPoly(mask, [np.array(merged, np.int32)], 1)
    assert mask[5, 5] and mask[5, 25]       # inside both squares


def test_as_shape():
    tri = Annotation([[(0, 0), (100, 20), (40, 80)]], "dog")
    assert tri.as_shape("polygon") is tri
    assert tri.as_shape("box").is_box() and tri.as_shape("box").box() == (0, 0, 100, 80)
    rotated = tri.as_shape("rotated")
    assert len(rotated.parts) == 1 and len(rotated.parts[0]) == 4 and rotated.classes == "dog"


def test_translated():
    assert Annotation([[(1, 2), (3, 4), (5, 6)]], "dog").translated(10, 20).parts == [[(11, 22), (13, 24), (15, 26)]]
