"""Tests for converting scene items to annotations (incl. the old YOLO position bug), using an offscreen Qt scene."""
import pytest
from PyQt5.QtWidgets import QApplication, QGraphicsPixmapItem, QListWidget
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import QRectF, QSize, QPointF, Qt

from core.shapes import Annotation
from ui.graphicsItems import AlRectItem, AlPolygonItem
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


def coords(annotation):
    return tuple(round(v) for v in annotation.box())


def test_normal_box(scene):
    add(scene, QRectF(50, 50, 100, 80))
    assert coords(scene.get_annotations()[0]) == (100, 100, 300, 260)


def test_reverse_dragged_box(scene):
    add(scene, QRectF(150, 130, -100, -80))
    assert coords(scene.get_annotations()[0]) == (100, 100, 300, 260)


def test_moved_box(scene):
    add(scene, QRectF(50, 50, 100, 80), pos=(30, 20))
    assert coords(scene.get_annotations()[0]) == (160, 140, 360, 300)


def test_edge_box_is_clipped_to_image(scene):
    add(scene, QRectF(300, 200, 150, 150))
    assert coords(scene.get_annotations()[0]) == (600, 400, 800, 600)


def test_add_annotations_roundtrip(scene):
    box = Annotation.from_box(100, 100, 300, 260, "dog")
    polygon = Annotation([[(100, 100), (500, 140), (300, 500)], [(600, 20), (700, 20), (650, 90)]], "dog")
    scene.add_annotations([box, polygon])

    items = [scene.class_list.item(row).data(Qt.UserRole) for row in range(scene.class_list.count())]
    assert isinstance(items[0], AlRectItem) and isinstance(items[1], AlPolygonItem)

    box_out, polygon_out = scene.get_annotations()
    assert box_out.is_box() and coords(box_out) == (100, 100, 300, 260)
    assert polygon_out.parts == polygon.parts


def test_moved_polygon(scene):
    scene.add_annotations([Annotation([[(100, 100), (300, 100), (200, 300)]], "dog")])
    item = scene.class_list.item(0).data(Qt.UserRole)
    item.setPos(10, 20)     # scene pixels = 20, 40 original pixels
    assert scene.get_annotations()[0].parts == [[(120, 140), (320, 140), (220, 340)]]


def test_take_prompt_points(scene):
    scene.create_prompt_point(True, QPointF(100, 50))
    scene.create_prompt_point(False, QPointF(10, 20))
    add(scene, QRectF(0, 0, 50, 50))

    points, labels = scene.take_prompt_points()
    assert points == [[200, 100], [20, 40]]
    assert labels == [1, 0]
    assert scene.class_list.count() == 1        # only the box is left


def test_set_annotations_replaces_shapes_but_keeps_prompt_points(scene):
    scene.add_annotations([Annotation.from_box(0, 0, 100, 100, "dog")])
    scene.create_prompt_point(True, QPointF(10, 10))

    polygon = Annotation([[(100, 100), (500, 140), (300, 500)]], "dog")
    scene.set_annotations([polygon])

    assert [a.parts for a in scene.get_annotations()] == [polygon.parts]
    points, labels = scene.take_prompt_points()
    assert labels == [1]
