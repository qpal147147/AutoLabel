import numpy as np

from core.shapes import Box, mask_to_box


def test_fixed_sorts_and_clips():
    box = Box(120, -10, 20, 50, "dog").fixed(100, 40)
    assert (box.x1, box.y1, box.x2, box.y2, box.classes) == (20, 0, 100, 40, "dog")


def test_mask_to_box_empty():
    assert mask_to_box(np.zeros((10, 10), bool)) is None


def test_mask_to_box_keeps_both_parts_of_an_occluded_object():
    mask = np.zeros((100, 100), bool)
    mask[10:60, 10:30] = True       # left half of a person
    mask[10:60, 40:55] = True       # right half, split by a pole
    box = mask_to_box(mask)
    assert (box.x1, box.y1, box.x2, box.y2) == (10, 10, 55, 60)


def test_mask_to_box_ignores_small_noise():
    mask = np.zeros((100, 100), bool)
    mask[20:80, 20:80] = True
    mask[95:97, 95:97] = True       # a few stray pixels
    box = mask_to_box(mask)
    assert (box.x1, box.y1, box.x2, box.y2) == (20, 20, 80, 80)
