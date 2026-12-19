"""Regression tests for the saved box position (the old YOLO bug), using an offscreen Qt scene."""
import pytest
from PyQt5.QtWidgets import QApplication, QGraphicsPixmapItem, QListWidget
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import QRectF, QSize, QPointF

from core.shapes import Box
from ui.graphicsItems import AlRectItem
from ui.graphicsScenes import AlGraphicsScene

SCALED_W, SCALED_H = 400, 300       # pixmap shown in the view
ORI_SIZE = QSize(800, 600)          # original image: everything x2


@pytest.fixture
def scene():
    app = QApplication.instance() or QApplication([])
    class_list = QListWidget()
    scene = AlGraphicsScene(class_list=class_list, classes=["dog"])
    pixmap_item = QGraphicsPixmapItem(QPixmap(SCALED_W, SCALED_H))
    scene.addItem(pixmap_item)
    scene.set_pixmap_and_rect(pixmap_item, ORI_SIZE)
    scene._keep = (app, class_list)
    return scene


def add(scene, rect, pos=None):
    item = AlRectItem(rect)
    item.setParentItem(scene.pixmap_item)
    item.classes = "dog"
    if pos is not None:
        item.setPos(*pos)
    scene.show_boxClass("dog", item)


def coords(box):
    return (round(box.x1), round(box.y1), round(box.x2), round(box.y2))


def test_normal_box(scene):
    add(scene, QRectF(50, 50, 100, 80))
    assert coords(scene.get_boxes()[0]) == (100, 100, 300, 260)


def test_reverse_dragged_box(scene):
    add(scene, QRectF(150, 130, -100, -80))
    assert coords(scene.get_boxes()[0]) == (100, 100, 300, 260)


def test_moved_box(scene):
    add(scene, QRectF(50, 50, 100, 80), pos=(30, 20))
    assert coords(scene.get_boxes()[0]) == (160, 140, 360, 300)


def test_edge_box_is_clipped_to_image(scene):
    add(scene, QRectF(300, 200, 150, 150))
    assert coords(scene.get_boxes()[0]) == (600, 400, 800, 600)


def test_add_boxes_roundtrip(scene):
    boxes = [Box(100, 100, 300, 260, "dog")]
    scene.add_boxes(boxes)
    assert [coords(b) for b in scene.get_boxes()] == [(100, 100, 300, 260)]


def test_take_prompt_points(scene):
    scene.create_prompt_point(True, QPointF(100, 50))
    scene.create_prompt_point(False, QPointF(10, 20))
    add(scene, QRectF(0, 0, 50, 50))

    points, labels = scene.take_prompt_points()
    assert points == [[200, 100], [20, 40]]
    assert labels == [1, 0]
    assert scene.class_list.count() == 1        # only the box is left
