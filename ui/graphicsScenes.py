from typing import List, Optional, Tuple

from PyQt5 import QtGui, QtWidgets
from PyQt5.QtWidgets import QListWidget, QGraphicsPixmapItem, QGraphicsItem, QListWidgetItem
from PyQt5.QtGui import QCursor
from PyQt5.QtCore import Qt, QRectF, QPointF, QSize, pyqtSignal
from PyQt5.QtWidgets import QGraphicsSceneMouseEvent

from core.shapes import Box
from ui.classSelectionDialog import CategoryDialog
from ui.graphicsItems import AlRectItem, AlPromptPoint


class AlGraphicsScene(QtWidgets.QGraphicsScene):
    modified = pyqtSignal()     # the user changed a box ("changed" is already a QGraphicsScene signal)

    def __init__(self, parent=None, class_list: QListWidget=None, classes: List[str]=None) -> None:
        super().__init__(parent=parent)
        self.class_list = class_list
        self.classes = classes or []

        # drawing
        self.mouse_start_pos = None
        self.temp_item = None

        # pixmap
        self.pixmap_item = None
        self.pixmap_scene_rect = None
        self.ori_size = None        # original image size, boxes are converted to it

        # dragging
        self.selected_item = None
        self.dragging = False

        # scaling
        self.scaling = False

    # override
    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return

        if QCursor().shape() == Qt.PointingHandCursor:
            self.scaling = True

        item = self.itemAt(event.scenePos(), QtGui.QTransform())
        if item is not None and isinstance(item, (AlRectItem, AlPromptPoint)):
            self.selected_item = item
            self.dragging = True

            for row in range(self.class_list.count()):  # highlight label of selected item
                row_item = self.class_list.item(row)
                if row_item.data(Qt.UserRole) == self.selected_item:
                    self.class_list.setCurrentRow(row)
                    break
        elif isinstance(item, QGraphicsPixmapItem):
            self.mouse_start_pos = event.scenePos()
            self.temp_item = AlRectItem()
            self.temp_item.setParentItem(self.pixmap_item)
        else:
            self.clearSelection()

        self.update()
        return super().mousePressEvent(event)

    # override
    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.temp_item:   # painting
            rect, intersect_rect = self.get_rects(self.mouse_start_pos, event.scenePos())
            self.temp_item.setRect(intersect_rect if not self.pixmap_scene_rect.contains(event.scenePos()) else rect)    # prevent out of bounds

        self.update()
        return super().mouseMoveEvent(event)

    # override
    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.RightButton:
            self.right_click_event(event)
        elif event.button() == Qt.LeftButton:
            self.left_click_event(event)

        self.update()
        return super().mouseReleaseEvent(event)

    def right_click_event(self, event: QGraphicsSceneMouseEvent) -> None:
        mouse_pos = event.scenePos()
        if self.pixmap_scene_rect.contains(mouse_pos):
            self.create_prompt_point(False, mouse_pos)

    def left_click_event(self, event: QGraphicsSceneMouseEvent) -> None:
        if self.dragging:
            self.selected_item.setSelected(False)
            self.selected_item = None
            self.dragging = False
            self.scaling = False
        elif self.temp_item:
            area = self.calculate_area(self.temp_item.rect())
            if  area < 10:
                self.removeItem(self.temp_item)

                mousePos = event.scenePos()
                if self.pixmap_scene_rect.contains(mousePos):
                    self.create_prompt_point(True, mousePos)
            else:
                self.mouse_start_pos = None
                self.label_box(self.temp_item)

            self.temp_item = None

    def set_pixmap_and_rect(self, pixmap_item: QGraphicsPixmapItem, ori_size: QSize) -> None:
        self.pixmap_item = pixmap_item
        self.pixmap_scene_rect = pixmap_item.mapRectToScene(pixmap_item.boundingRect())
        self.ori_size = ori_size

    def get_scale(self) -> Tuple[float, float]:
        return (self.pixmap_scene_rect.width() / self.ori_size.width(),
                self.pixmap_scene_rect.height() / self.ori_size.height())

    def get_boxes(self) -> List[Box]:
        """Collect every labelled box, in the order of the class list.

        The box position comes from rect() mapped to the scene, so moved boxes are included and
        the pen width is not. The rect is normalized, clipped to the pixmap, and then scaled from
        the shown pixmap to original image pixels.

        Returns:
            Boxes in original image pixels.
        """
        scale_x, scale_y = self.get_scale()
        origin = self.pixmap_scene_rect.topLeft()

        boxes = []
        for row in range(self.class_list.count()):
            item = self.class_list.item(row).data(Qt.UserRole)
            if isinstance(item, AlRectItem):
                rect = item.mapRectToScene(item.rect()).normalized().intersected(self.pixmap_scene_rect)
                rect.translate(-origin)
                boxes.append(Box(rect.left() / scale_x, rect.top() / scale_y,
                                 rect.right() / scale_x, rect.bottom() / scale_y, item.classes))
        return boxes

    def create_rect_item(self, box: Box) -> AlRectItem:
        """Create a rectangle item on the pixmap from a box in original image pixels."""
        scale_x, scale_y = self.get_scale()
        origin = self.pixmap_scene_rect.topLeft()

        rect = QRectF(QPointF(box.x1 * scale_x, box.y1 * scale_y), QPointF(box.x2 * scale_x, box.y2 * scale_y))
        item = AlRectItem(rect.translated(origin))
        item.setParentItem(self.pixmap_item)
        return item

    def add_boxes(self, boxes: List[Box]) -> None:
        """Show boxes read from a label file. This is not a user change, so `modified` is not emitted."""
        for box in boxes:
            item = self.create_rect_item(box)
            item.classes = box.classes
            self.show_boxClass(box.classes, item)

    def add_predicted_box(self, box: Box) -> None:
        """Add a box predicted by SAM and ask the user for its class."""
        self.label_box(self.create_rect_item(box))

    def take_prompt_points(self) -> Tuple[List[List[float]], List[int]]:
        """Collect the prompt points for SAM and remove them from the scene.

        Returns:
            points: [[x, y], ...] in original image pixels.
            labels: 1 for a positive point, 0 for a negative point.
        """
        scale_x, scale_y = self.get_scale()
        origin = self.pixmap_scene_rect.topLeft()

        points, labels, used = [], [], []
        for row in range(self.class_list.count()):
            list_item = self.class_list.item(row)
            item = list_item.data(Qt.UserRole)
            if isinstance(item, AlPromptPoint):
                pos = item.scenePos() - origin
                points.append([pos.x() / scale_x, pos.y() / scale_y])
                labels.append(1 if item.positive else 0)
                used.append(list_item)

        for list_item in used:
            self.remove_list_item(list_item)

        return points, labels

    def label_box(self, item: AlRectItem) -> None:
        classes = self.select_class()
        if classes is None:
            self.removeItem(item)
            return

        item.classes = classes
        self.show_boxClass(classes, item)
        self.modified.emit()

    def remove_list_item(self, list_item: QListWidgetItem) -> None:
        self.removeItem(list_item.data(Qt.UserRole))
        self.class_list.takeItem(self.class_list.row(list_item))

    def calculate_area(self, rect: QRectF) -> float:
        return abs(rect.width() * rect.height())

    def create_prompt_point(self, positive: bool, pos: QPointF) -> AlPromptPoint:
        point = AlPromptPoint(positive=positive)
        point.setPos(pos)
        point.setParentItem(self.pixmap_item)
        self.show_boxClass(point.label(), point)
        return point

    def get_rects(self, startPos: QPointF, endPos: QPointF) -> Tuple[QRectF, QRectF]:
        rect = QRectF(startPos, endPos)
        intersect_rect = rect.intersected(self.pixmap_scene_rect)
        return rect, intersect_rect

    def show_boxClass(self, text: str, item: QGraphicsItem) -> None:
        list_item = QListWidgetItem()
        list_item.setData(Qt.UserRole, item)
        list_item.setText(text)
        self.class_list.addItem(list_item)

    def select_class(self) -> Optional[str]:
        return CategoryDialog(self.classes).selected_class()
