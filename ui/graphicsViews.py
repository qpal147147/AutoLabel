from typing import List

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QGraphicsPixmapItem, QListWidget
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import Qt

from ui.graphicsScenes import AlGraphicsScene


class AlGraphicsView(QtWidgets.QGraphicsView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent=parent)
        self.class_list = None
        self.al_scene = None
        self.scaled_pixmap = None
        self.scaled_pixmap_item = None

    def setup(self, class_list: QListWidget, classes: List[str]) -> AlGraphicsScene:
        self.class_list = class_list
        self.al_scene = AlGraphicsScene(class_list=class_list, classes=classes)
        self.setScene(self.al_scene)
        return self.al_scene

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self.al_scene.clear()       # initial data
        self.class_list.clear()     # initial data

        self.scaled_pixmap = pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scaled_pixmap_item = QGraphicsPixmapItem(self.scaled_pixmap)
        self.al_scene.addItem(self.scaled_pixmap_item)
        self.al_scene.setSceneRect(self.scaled_pixmap_item.boundingRect())
        self.al_scene.set_pixmap_and_rect(self.scaled_pixmap_item, pixmap.size())
