from typing import List

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QListWidget
from PyQt5.QtGui import QPixmap, QResizeEvent, QTransform, QWheelEvent
from PyQt5.QtCore import Qt, QTimer

from ui.graphicsItems import AlPixmapItem
from ui.graphicsScenes import AlGraphicsScene

ZOOM_STEP = 1.25
MAX_ZOOM = 10.0


class AlGraphicsView(QtWidgets.QGraphicsView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent=parent)
        self.class_list = None
        self.al_scene = None
        self.pixmap = None              # original image
        self.scaled_pixmap = None
        self.scaled_pixmap_item = None
        self.last_size = None

        # rescale once the window stops resizing, not on every resize step
        self.resize_timer = QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(150)
        self.resize_timer.timeout.connect(self.rescale)

    def setup(self, class_list: QListWidget, classes: List[str]) -> AlGraphicsScene:
        self.class_list = class_list
        self.al_scene = AlGraphicsScene(class_list=class_list, classes=classes)
        self.setScene(self.al_scene)
        return self.al_scene

    def set_pixmap(self, pixmap: QPixmap, keep_zoom: bool = False) -> None:
        self.al_scene.clear()       # initial data
        self.class_list.clear()     # initial data
        if not keep_zoom:
            self.resetTransform()   # zoom only lasts for the current image

        self.pixmap = pixmap
        # fit the size without scroll bars, so showing them while zoomed does not change the fit
        self.scaled_pixmap = pixmap.scaled(self.maximumViewportSize(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scaled_pixmap_item = AlPixmapItem(self.scaled_pixmap, pixmap)
        self.al_scene.addItem(self.scaled_pixmap_item)
        self.al_scene.setSceneRect(self.scaled_pixmap_item.boundingRect())
        self.al_scene.set_pixmap_and_rect(self.scaled_pixmap_item, pixmap.size())

    # override
    def wheelEvent(self, event: QWheelEvent) -> None:
        """Ctrl + wheel zooms in or out around the mouse, between fit-to-view and MAX_ZOOM."""
        if not event.modifiers() & Qt.ControlModifier or self.pixmap is None:
            return super().wheelEvent(event)

        delta = event.angleDelta().y()
        if delta == 0:
            return
        zoom = self.transform().m11() * (ZOOM_STEP if delta > 0 else 1 / ZOOM_STEP)
        zoom = min(max(zoom, 1.0), MAX_ZOOM)

        # keep the image point under the mouse where it is
        anchor = self.mapToScene(event.pos())
        self.setTransform(QTransform.fromScale(zoom, zoom))
        moved = self.mapFromScene(anchor) - event.pos()
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + moved.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + moved.y())
        self.al_scene.update()      # handle grab areas depend on the zoom

    # override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # the view itself resized (not just scroll bars shown or hidden inside it)
        if self.pixmap is not None and self.size() != self.last_size:
            self.resize_timer.start()
        self.last_size = self.size()

    def rescale(self) -> None:
        """Fit the image to the new view size and rebuild its annotations and prompt points.

        Everything is read in original image pixels first, so positions do not change.
        """
        annotations = self.al_scene.get_annotations()
        points, labels = self.al_scene.get_prompt_points()

        self.set_pixmap(self.pixmap, keep_zoom=True)
        self.al_scene.add_annotations(annotations)
        for (x, y), label in zip(points, labels):
            self.al_scene.create_prompt_point(label == 1, self.al_scene.to_scene(x, y))
