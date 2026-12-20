"""Tests for converting scene items to annotations (incl. the old YOLO position bug), using an offscreen Qt scene."""
import pytest
from PyQt5.QtWidgets import QApplication, QGraphicsPixmapItem, QListWidget
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import QRectF, QSize, QPointF, Qt

from core.shapes import Annotation
from ui.graphicsItems import AlRectItem, AlPolygonItem, AlRotatedRectItem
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


TRIANGLE = Annotation([[(100, 100), (500, 140), (300, 500)]], "dog")


def item_at(scene, row=0):
    return scene.class_list.item(row).data(Qt.UserRole)


def test_each_format_shows_its_own_shape_and_keeps_the_polygon(scene):
    scene.add_annotations([TRIANGLE])
    for kind, item_type in [("box", AlRectItem), ("rotated", AlRotatedRectItem), ("polygon", AlPolygonItem), ("box", AlRectItem)]:
        scene.set_shape_kind(kind)
        assert type(item_at(scene)) is item_type
        assert scene.get_annotations()[0].parts == TRIANGLE.parts      # the SAM polygon is not lost


def test_moving_a_box_moves_the_polygon_behind_it(scene):
    scene.shape_kind = "box"
    scene.add_annotations([TRIANGLE])
    item_at(scene).setPos(10, 20)       # = 20, 40 original pixels
    assert scene.get_annotations()[0].parts == [[(120, 140), (520, 180), (320, 540)]]


def test_resizing_a_box_replaces_the_polygon(scene):
    scene.shape_kind = "box"
    scene.add_annotations([TRIANGLE])
    item = item_at(scene)
    item.setRect(QRectF(50, 50, 100, 100))      # what a corner drag does
    item.shape_edited = True
    ann = scene.get_annotations()[0]
    assert ann.is_box() and coords(ann) == (100, 100, 300, 300)

    scene.set_shape_kind("polygon")             # the edited box stays a box
    assert type(item_at(scene)) is AlRectItem


def test_rotated_box_corner_drag_keeps_a_rectangle(scene):
    diamond = Annotation([[(400, 100), (600, 300), (400, 500), (200, 300)]], "dog")
    scene.shape_kind = "rotated"
    scene.add_annotations([diamond])
    item = item_at(scene)
    corners = list(item.parts[0])
    opposite = corners[2]

    item.move_vertex(0, 0, corners[0] + QPointF(0, -30))     # pull the top corner further up
    new = item.parts[0]
    assert new[2] == opposite                                   # the opposite corner stays put
    for i in range(4):                                          # all angles stay 90 degrees
        a, b = new[(i + 1) % 4] - new[i], new[(i + 3) % 4] - new[i]
        assert abs(QPointF.dotProduct(a, b)) < 1e-6

    item.move_vertex(0, 0, opposite)                            # dragged onto the opposite corner
    edge = item.parts[0][1] - item.parts[0][2]
    assert (edge.x() ** 2 + edge.y() ** 2) ** 0.5 >= 20 - 1e-6  # no flip, minimum size kept


def test_rotated_box_repeated_drags_do_not_skew():
    # corners already 0.03 degrees off (from the pixmap's slightly different x/y scale)
    item = AlRotatedRectItem([QPointF(466.6, 329.0), QPointF(290.3, 267.6), QPointF(316.0, 193.8), QPointF(492.4, 255.1)])
    start = item.parts[0][0]
    for step in range(1, 21):
        item.move_vertex(0, 0, start + QPointF(step, -step))

    c = item.parts[0]
    for i in range(4):
        a, b = c[(i + 1) % 4] - c[i], c[(i + 3) % 4] - c[i]
        assert abs(QPointF.dotProduct(a, b)) < 1e-6


def drag(scene, start, end):
    """Drag with the left mouse button from `start` to `end` (scene coordinates) through a real view."""
    from PyQt5.QtCore import QEvent
    from PyQt5.QtGui import QMouseEvent
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QGraphicsView
    view = QGraphicsView(scene)
    view.resize(SCALED_W + 50, SCALED_H + 50)
    view.show()
    viewport = view.viewport()
    start, end = view.mapFromScene(QPointF(*start)), view.mapFromScene(QPointF(*end))
    QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, start)
    # QTest.mouseMove sends no button state offscreen, so send the move event directly
    QApplication.sendEvent(viewport, QMouseEvent(QEvent.MouseMove, end, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, end)
    view.setScene(None)         # the scene is freed after the test; the view must not paint it later


@pytest.mark.parametrize("offset", [(-6, -6), (5, 5), (-13, -13)])    # outside / inside / 18px from the corner
def test_corner_grab_near_handle_resizes_instead_of_drawing(scene, offset):
    add(scene, QRectF(100, 100, 100, 80))
    drag(scene, (100 + offset[0], 100 + offset[1]), (80, 70))
    rects = [i for i in scene.items() if isinstance(i, AlRectItem)]
    assert len(rects) == 1                                   # no new box was drawn
    assert rects[0].shape_edited
    assert coords(scene.get_annotations()[0])[2:] == (400, 360)     # the opposite corner stayed


def test_vertex_at_picks_the_nearest_vertex():
    item = AlPolygonItem([[QPointF(0, 0), QPointF(12, 0), QPointF(12, 50), QPointF(0, 50)]])
    assert item.vertex_at(QPointF(8, 1)) == (0, 1)     # both corners are in range; (12, 0) is nearer
    assert item.vertex_at(QPointF(6, 30)) is None      # far from every vertex
