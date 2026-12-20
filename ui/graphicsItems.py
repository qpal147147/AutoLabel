from typing import List, Optional, Tuple

from PyQt5.QtWidgets import QGraphicsRectItem, QGraphicsItem, QGraphicsPolygonItem, QGraphicsPathItem, QGraphicsPixmapItem
from PyQt5.QtGui import QBrush, QColor, QPainter, QPen, QKeyEvent, QPolygonF, QPainterPath, QPixmap
from PyQt5.QtCore import Qt, QRectF, QLineF, QPoint, QPointF
from PyQt5.QtWidgets import QGraphicsSceneHoverEvent, QGraphicsSceneMouseEvent

ARROW_OFFSETS = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
HANDLE_SIZE = 8         # drawn size of a corner / vertex handle
HANDLE_RADIUS = 20      # how close (inside or outside the shape) the mouse must be to grab a handle
# Sizes are in screen pixels: lines and handles keep their size when the view is zoomed in.


def view_zoom(item: QGraphicsItem) -> float:
    """How much the view is zoomed in (1 = image fitted to the view)."""
    scene = item.scene()
    return scene.views()[0].transform().m11() if scene is not None and scene.views() else 1.0


def screen_pen(color, width: float) -> QPen:
    pen = QPen(color, width)
    pen.setCosmetic(True)       # width in screen pixels, whatever the zoom
    return pen


def add_handles(path: QPainterPath, points: List[QPointF], radius: float) -> QPainterPath:
    """Add the grab area of each handle to a mouse selectable shape."""
    for point in points:
        path.addRect(QRectF(point.x() - radius, point.y() - radius, 2 * radius, 2 * radius))
    return path


class AlPixmapItem(QGraphicsPixmapItem):
    """The image, fitted to the view. When zoomed in, it paints the original image so it stays sharp."""

    def __init__(self, scaled: QPixmap, original: QPixmap) -> None:
        super().__init__(scaled)
        self.original = original

    # override
    def paint(self, painter, option, widget=None) -> None:
        if painter.worldTransform().m11() > 1:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(self.boundingRect(), self.original, QRectF(self.original.rect()))
        else:
            super().paint(painter, option, widget)


def notify_modified(item: QGraphicsItem) -> None:
    if item.scene() is not None:
        item.scene().modified.emit()


def nudge(item: QGraphicsItem, event: QKeyEvent) -> None:
    """Move a selected item by 1 pixel with the arrow keys."""
    if item.isSelected() and event.key() in ARROW_OFFSETS:
        dx, dy = ARROW_OFFSETS[event.key()]
        item.setPos(item.x() + dx, item.y() + dy)
        notify_modified(item)


def limit_to_parent(item: QGraphicsItem, initial_pos: QPointF, value: QPointF) -> QPointF:
    """Return the new position, shifted back so the item stays inside its parent pixmap."""
    delta = value - initial_pos
    content = item.content_rect() if hasattr(item, "content_rect") else item.boundingRect()    # without handles
    new_rect = item.mapRectToScene(content.translated(delta))
    parent_rect = item.mapRectToScene(item.parentItem().boundingRect())

    if parent_rect.contains(new_rect):
        return value

    dx_left = new_rect.left() - parent_rect.left()
    dx_right = new_rect.right() - parent_rect.right()
    dy_top = new_rect.top() - parent_rect.top()
    dy_bottom = new_rect.bottom() - parent_rect.bottom()

    if dx_left < 0:
        delta.setX(delta.x() - dx_left)
    elif dx_right > 0:
        delta.setX(delta.x() - dx_right)
    if dy_top < 0:
        delta.setY(delta.y() - dy_top)
    elif dy_bottom > 0:
        delta.setY(delta.y() - dy_bottom)

    return initial_pos + delta


class AlRectItem(QGraphicsRectItem):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFlags(QGraphicsRectItem.ItemIsMovable | 
                      QGraphicsRectItem.ItemIsSelectable | 
                      QGraphicsItem.ItemSendsGeometryChanges |
                      QGraphicsItem.ItemIsFocusable)
        self.setAcceptHoverEvents(True)
        self.setPen(screen_pen(Qt.black, 1))     # the outline drawn by QGraphicsRectItem.paint
        
        self.classes = None
        self.source = None              # the annotation shown (original pixels), until the shape is edited
        self.shape_edited = False
        self.initial_pos = self.pos()
        self.corner_grabbed = None      # record mouse pressed corner when resizing

    # override
    def paint(self, painter, option, widget=None) -> None:
        if self.isSelected():
            painter.save()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(18, 175, 252, 170)))
            painter.drawRect(self.rect())
            painter.restore()
        else:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.setPen(screen_pen(Qt.black, 2))
            painter.setBrush(QBrush(QColor(255, 0, 0, 40)))
            painter.drawRect(self.rect())

            green_pen = screen_pen(Qt.green, HANDLE_SIZE)
            for point in self.get_corner_points():
                painter.setPen(green_pen)
                painter.drawPoint(point)
        
        return super().paint(painter, option, widget)
    
    # override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        nudge(self, event)
        return super().keyPressEvent(event)

    # override
    def hoverEnterEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        self.setCursor(Qt.OpenHandCursor)
        return super().hoverEnterEvent(event)
    
    def content_rect(self) -> QRectF:
        return self.rect().normalized()

    # override
    def boundingRect(self) -> QRectF:
        return super().boundingRect().adjusted(-HANDLE_RADIUS, -HANDLE_RADIUS, HANDLE_RADIUS, HANDLE_RADIUS)

    # override
    # mouse selectable range: the box, plus the corner handles (also just outside the box)
    def shape(self) -> QPainterPath:
        return add_handles(super().shape(), self.get_corner_points(), HANDLE_RADIUS / view_zoom(self))

    def corner_at(self, pos: QPointF) -> Optional[str]:
        """Return the name of the corner within HANDLE_RADIUS of `pos` (item coordinates), if any."""
        rect = self.rect()
        corners = {"topleft": rect.topLeft(), "topright": rect.topRight(),
                   "bottomleft": rect.bottomLeft(), "bottomright": rect.bottomRight()}
        name, point = min(corners.items(), key=lambda kv: QLineF(pos, kv[1]).length())
        return name if QLineF(pos, point).length() <= HANDLE_RADIUS / view_zoom(self) else None

    # override
    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        self.setCursor(Qt.PointingHandCursor if self.corner_at(event.pos()) else Qt.OpenHandCursor)
        return super().hoverMoveEvent(event)

    # override
    def hoverLeaveEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        self.unsetCursor()
        return super().hoverLeaveEvent(event)

    # override
    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.parentItem():
            return limit_to_parent(self, self.initial_pos, value)

        return super().itemChange(change, value)
    
    # override
    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.setCursor(Qt.ClosedHandCursor)
            self.corner_grabbed = self.corner_at(event.pos())

            if self.corner_grabbed is not None:
                self.setFlag(QGraphicsItem.ItemIsMovable, False)

        return super().mousePressEvent(event)
    
    # override
    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        """Move the box, or resize it when a corner was grabbed in mousePressEvent.

        While resizing, the grabbed corner follows the mouse but is kept inside the parent
        pixmap, and the box never gets smaller than `minSize` pixels in either direction.
        """
        if self.corner_grabbed:
            self.shape_edited = True
            parent_rect = self.parentItem().boundingRect()
            rect = self.rect()
            mouse_pos = self.mapToScene(event.pos())

            corner_actions = {
                "topleft": rect.setTopLeft,
                "topright": rect.setTopRight,
                "bottomleft": rect.setBottomLeft,
                "bottomright": rect.setBottomRight
            }

            if self.corner_grabbed in corner_actions:
                corner_actions[self.corner_grabbed](event.pos())

            # limit maximum range
            if not parent_rect.contains(self.mapRectToScene(self.content_rect())):
                if mouse_pos.x() < parent_rect.left():
                    delta = mouse_pos.x() - parent_rect.left()
                    rect.setLeft(rect.left() - delta)
                elif mouse_pos.x() > parent_rect.right():
                    delta = mouse_pos.x() - parent_rect.right()
                    rect.setRight(rect.right() - delta)

                if mouse_pos.y() < parent_rect.top():
                    delta = mouse_pos.y() - parent_rect.top()
                    rect.setTop(rect.top() - delta)
                elif mouse_pos.y() > parent_rect.bottom():
                    delta = mouse_pos.y() - parent_rect.bottom()
                    rect.setBottom(rect.bottom() - delta)

            # limit minimum range
            minSize = 20
            if rect.width() < minSize:
                if self.corner_grabbed == "topleft" or self.corner_grabbed == "bottomleft":
                    rect.setLeft(rect.right() - minSize)
                else:
                    rect.setRight(rect.left() + minSize)

            if rect.height() < minSize:
                if self.corner_grabbed == "topleft" or self.corner_grabbed == "topright":
                    rect.setTop(rect.bottom() - minSize)
                else:
                    rect.setBottom(rect.top() + minSize)

            self.setRect(rect)
        
        return super().mouseMoveEvent(event)
    
    # override
    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.corner_grabbed = None
        self.setCursor(Qt.OpenHandCursor)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)

        return super().mouseReleaseEvent(event)

    def get_corner_points(self):
        rect = self.rect()
        return [rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()]
    

class AlPromptPoint(QGraphicsPolygonItem):
    """A point telling SAM which area belongs to the object (positive) or not (negative)."""

    def __init__(self, parent=None, positive: bool=True) -> None:
        super().__init__(parent)
        self.setFlags(QGraphicsPolygonItem.ItemIsMovable | 
                      QGraphicsPolygonItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges |
                      QGraphicsItem.ItemIsFocusable |
                      QGraphicsItem.ItemIgnoresTransformations)     # same size on screen at any zoom
        self.initial_pos = self.pos()
        self.positive = positive
        self.color = Qt.green if positive else Qt.red

    def label(self) -> str:
        return "positive" if self.positive else "negative"
    
    # override
    def paint(self, painter, option, widget=None) -> None:
        painter.setPen(self.color)
        painter.setBrush(self.color)

        points = [
            QPoint(0, -5),
            QPoint(-5, 0),
            QPoint(0, 5),
            QPoint(5, 0),
        ]
        painter.drawPolygon(QPolygonF(points))

        return super().paint(painter, option, widget)
    
    # override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        nudge(self, event)
        return super().keyPressEvent(event)

    # override
    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.parentItem():
            return limit_to_parent(self, self.initial_pos, value)

        return super().itemChange(change, value)

    # override
    # mouse selectable range
    def shape(self):    
        extended_rect = self.boundingRect().adjusted(-5, -5, 5, 5)
        path = QPainterPath()
        path.addRect(extended_rect)
        return path
    
    # override
    def boundingRect(self):
        return QRectF(-5, -5, 10, 10)


class AlPolygonItem(QGraphicsPathItem):
    """A polygon annotation, usually predicted by SAM. It may have several parts.

    Click it to select it and show its vertices; drag a vertex to fix the outline, or drag
    inside to move the whole polygon.
    """

    def __init__(self, parts: List[List[QPointF]], parent=None) -> None:
        super().__init__(parent)
        self.setFlags(QGraphicsItem.ItemIsMovable |
                      QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges |
                      QGraphicsItem.ItemIsFocusable)
        self.setAcceptHoverEvents(True)

        self.classes = None
        self.source = None              # the annotation shown (original pixels), until the shape is edited
        self.shape_edited = False
        self.keep_selected = True       # stays selected after a click, to edit its vertices
        self.parts = [list(part) for part in parts]     # in item coordinates
        self.initial_pos = self.pos()
        self.vertex_grabbed = None      # (part index, point index) while dragging a vertex
        self.update_path()

    def update_path(self) -> None:
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        for part in self.parts:
            path.addPolygon(QPolygonF(part))
            path.closeSubpath()
        self.setPath(path)

    def vertices_editable(self) -> bool:
        return self.isSelected()

    def move_vertex(self, part_idx: int, point_idx: int, pos: QPointF) -> None:
        self.parts[part_idx][point_idx] = pos

    def vertex_at(self, pos: QPointF) -> Optional[Tuple[int, int]]:
        """Return (part index, point index) of the vertex nearest to `pos`, if within HANDLE_RADIUS."""
        radius = HANDLE_RADIUS / view_zoom(self)
        nearest, nearest_dist = None, radius
        for part_idx, part in enumerate(self.parts):
            for point_idx, point in enumerate(part):
                dist = QLineF(pos, point).length()
                if dist <= nearest_dist:
                    nearest, nearest_dist = (part_idx, point_idx), dist
        return nearest

    def content_rect(self) -> QRectF:
        return self.path().boundingRect()

    # override
    def boundingRect(self) -> QRectF:
        return super().boundingRect().adjusted(-HANDLE_RADIUS, -HANDLE_RADIUS, HANDLE_RADIUS, HANDLE_RADIUS)

    # override
    # mouse selectable range: the polygon, plus the vertex handles when selected
    def shape(self) -> QPainterPath:
        path = QPainterPath(self.path())
        if self.vertices_editable():
            add_handles(path, [point for part in self.parts for point in part], HANDLE_RADIUS / view_zoom(self))
        return path

    # override
    def paint(self, painter, option, widget=None) -> None:
        if self.isSelected():
            painter.setPen(screen_pen(QColor(18, 175, 252), 2))
            painter.setBrush(QBrush(QColor(18, 175, 252, 90)))
            painter.drawPath(self.path())

            painter.setPen(screen_pen(Qt.black, 1))
            painter.setBrush(Qt.white)
            size = HANDLE_SIZE / view_zoom(self)
            for part in self.parts:
                for point in part:
                    painter.drawRect(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
        else:
            painter.setPen(screen_pen(Qt.black, 2))
            painter.setBrush(QBrush(QColor(255, 0, 0, 40)))
            painter.drawPath(self.path())

    # override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        nudge(self, event)
        return super().keyPressEvent(event)

    # override
    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        near_vertex = self.vertices_editable() and self.vertex_at(event.pos()) is not None
        self.setCursor(Qt.PointingHandCursor if near_vertex else Qt.OpenHandCursor)
        return super().hoverMoveEvent(event)

    # override
    def hoverLeaveEvent(self, event: QGraphicsSceneHoverEvent) -> None:
        self.unsetCursor()
        return super().hoverLeaveEvent(event)

    # override
    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.parentItem():
            return limit_to_parent(self, self.initial_pos, value)

        return super().itemChange(change, value)

    # override
    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.setCursor(Qt.ClosedHandCursor)
            self.vertex_grabbed = self.vertex_at(event.pos()) if self.vertices_editable() else None
            if self.vertex_grabbed is not None:
                self.setFlag(QGraphicsItem.ItemIsMovable, False)

        return super().mousePressEvent(event)

    # override
    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        """Move the polygon, or drag the grabbed vertex, kept inside the parent pixmap."""
        if self.vertex_grabbed is not None:
            parent_rect = self.mapRectFromParent(self.parentItem().boundingRect())
            pos = event.pos()
            pos = QPointF(min(max(pos.x(), parent_rect.left()), parent_rect.right()),
                          min(max(pos.y(), parent_rect.top()), parent_rect.bottom()))

            part_idx, point_idx = self.vertex_grabbed
            self.prepareGeometryChange()
            self.move_vertex(part_idx, point_idx, pos)
            self.update_path()
            self.shape_edited = True

        return super().mouseMoveEvent(event)

    # override
    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self.vertex_grabbed = None
        self.setCursor(Qt.OpenHandCursor)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)

        return super().mouseReleaseEvent(event)


class AlRotatedRectItem(AlPolygonItem):
    """A rotated box (4 corners). Drag a corner to resize it; the angle stays the same."""

    def __init__(self, corners: List[QPointF], parent=None) -> None:
        super().__init__([corners], parent)
        self.keep_selected = False

    def vertices_editable(self) -> bool:
        return True     # corners can always be dragged, like AlRectItem

    def move_vertex(self, part_idx: int, point_idx: int, pos: QPointF) -> None:
        """Move one corner to `pos`, keeping the opposite corner fixed and the box a rectangle.

        The box's axes are rebuilt each time as two exactly perpendicular unit vectors: u along
        one edge leaving the opposite corner, v at 90 degrees to it. The new width and height are
        the mouse offset measured along u and v, and the four corners are rebuilt from them, so
        small errors never add up. The box never gets smaller than `minSize` pixels or flips over.
        """
        corners = self.parts[0]
        origin = corners[(point_idx + 2) % 4]
        u = corners[(point_idx + 3) % 4] - origin     # one edge leaving the opposite corner
        u_len = QLineF(QPointF(), u).length()
        if u_len == 0:
            return
        u = u / u_len
        v = QPointF(-u.y(), u.x())                      # perpendicular, on the side of the other edge
        if QPointF.dotProduct(v, corners[(point_idx + 1) % 4] - origin) < 0:
            v = -v

        minSize = 20
        d = pos - origin
        width = max(QPointF.dotProduct(d, u), minSize)
        height = max(QPointF.dotProduct(d, v), minSize)

        new_corners = list(corners)
        new_corners[(point_idx + 3) % 4] = origin + u * width
        new_corners[(point_idx + 1) % 4] = origin + v * height
        new_corners[point_idx] = origin + u * width + v * height
        self.parts[0] = new_corners

    # override
    def paint(self, painter, option, widget=None) -> None:
        if self.isSelected():
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(18, 175, 252, 170)))
            painter.drawPath(self.path())
        else:
            painter.setPen(screen_pen(Qt.black, 2))
            painter.setBrush(QBrush(QColor(255, 0, 0, 40)))
            painter.drawPath(self.path())

            painter.setPen(screen_pen(Qt.green, HANDLE_SIZE))
            for point in self.parts[0]:
                painter.drawPoint(point)
