"""Tests for Ctrl + wheel zoom in the view, using an offscreen Qt view."""
import pytest
from PyQt5.QtWidgets import QApplication, QListWidget
from PyQt5.QtGui import QPixmap, QWheelEvent
from PyQt5.QtCore import QPoint, QPointF, Qt

from core.shapes import Annotation
from ui.graphicsViews import AlGraphicsView, MAX_ZOOM


@pytest.fixture
def view():
    app = QApplication.instance() or QApplication([])
    class_list = QListWidget()
    view = AlGraphicsView()
    view.setup(class_list, ["dog"])
    view.resize(420, 320)
    view.show()
    view.set_pixmap(QPixmap(1600, 1200))
    view.al_scene.add_annotations([Annotation([[(400, 400), (800, 400), (800, 700), (400, 700)]], "dog")])
    yield view
    view.close()


def wheel(view, steps, modifiers=Qt.ControlModifier):
    at = QPoint(200, 150)
    for _ in range(abs(steps)):
        event = QWheelEvent(QPointF(at), QPointF(view.viewport().mapToGlobal(at)), QPoint(),
                            QPoint(0, 120 if steps > 0 else -120), Qt.NoButton, modifiers, Qt.NoScrollPhase, False)
        QApplication.sendEvent(view.viewport(), event)


def zoom(view):
    return view.transform().m11()


def test_ctrl_wheel_zooms_between_fit_and_max(view):
    wheel(view, -5)
    assert zoom(view) == 1.0
    wheel(view, 3)
    assert zoom(view) == pytest.approx(1.25 ** 3)
    wheel(view, 30)
    assert zoom(view) == MAX_ZOOM


def test_wheel_without_ctrl_does_not_zoom(view):
    wheel(view, 3, Qt.NoModifier)
    assert zoom(view) == 1.0


def test_zoom_keeps_annotations_and_resets_on_new_image(view):
    wheel(view, 4)
    assert [round(v) for v in view.al_scene.get_annotations()[0].box()] == [400, 400, 800, 700]
    view.rescale()                      # window resized: zoom stays
    assert zoom(view) == pytest.approx(1.25 ** 4)
    view.set_pixmap(QPixmap(1600, 1200))  # another image: zoom resets
    assert zoom(view) == 1.0
