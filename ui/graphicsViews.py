from typing import List

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QGraphicsPixmapItem, QListWidget
from PyQt5.QtGui import QPixmap, QResizeEvent
from PyQt5.QtCore import Qt, QTimer

from ui.graphicsScenes import AlGraphicsScene


class AlGraphicsView(QtWidgets.QGraphicsView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent=parent)
        self.class_list = None
        self.al_scene = None
        self.pixmap = None              # original image
        self.scaled_pixmap = None
        self.scaled_pixmap_item = None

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

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self.al_scene.clear()       # initial data
        self.class_list.clear()     # initial data

        self.pixmap = pixmap
        self.scaled_pixmap = pixmap.scaled(self.viewport().size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scaled_pixmap_item = QGraphicsPixmapItem(self.scaled_pixmap)
        self.al_scene.addItem(self.scaled_pixmap_item)
        self.al_scene.setSceneRect(self.scaled_pixmap_item.boundingRect())
        self.al_scene.set_pixmap_and_rect(self.scaled_pixmap_item, pixmap.size())

    # override
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.pixmap is not None:
            self.resize_timer.start()

    def rescale(self) -> None:
        """Fit the image to the new view size and rebuild its annotations and prompt points.

        Everything is read in original image pixels first, so positions do not change.
        """
        annotations = self.al_scene.get_annotations()
        points, labels = self.al_scene.get_prompt_points()

        self.set_pixmap(self.pixmap)
        self.al_scene.add_annotations(annotations)
        for (x, y), label in zip(points, labels):
            self.al_scene.create_prompt_point(label == 1, self.al_scene.to_scene(x, y))
