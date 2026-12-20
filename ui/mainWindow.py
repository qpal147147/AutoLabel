from typing import List
from pathlib import Path

from PyQt5 import QtWidgets
from PyQt5.QtWidgets import QFileDialog, QGraphicsItem, QMenu, QAction, QActionGroup, QMessageBox, QListWidgetItem, QToolButton
from PyQt5.QtGui import QKeyEvent, QPixmap, QImage
from PyQt5.QtCore import Qt, QPoint, QSettings
import cv2

from core.formats import AutoLabelFormat, FORMAT_GROUPS, save_annotations, load_annotations
from ui.graphicsItems import AlPromptPoint
import ui.autoLabel_ui as ui


class AutoLabel(QtWidgets.QMainWindow, ui.Ui_AutoLabel):
    def __init__(self, classes: List[str], segmenter=None):
        super().__init__()
        self.setupUi(self)

        self.classes = classes
        self.segmenter = segmenter

        self.pixmap = None
        self.current_image_index = 0
        self.is_modified = False
        self.settings = QSettings("AutoLabel", "AutoLabel")
        saved_format = self.settings.value("format", AutoLabelFormat.YOLO.value)
        self.save_format = next((f for f in AutoLabelFormat if f.value == saved_format), AutoLabelFormat.YOLO)
        self.setup_format_menu()

        self.scene = self.graphicsView.setup(self.classList, self.classes)
        self.scene.modified.connect(self.set_modified)

        self.openFileBtn.clicked.connect(self.open_file)
        self.openDirBtn.clicked.connect(self.open_dir)
        self.nextImageBtn.clicked.connect(self.next_img)
        self.prevImageBtn.clicked.connect(self.prev_img)
        self.predBtn.clicked.connect(lambda: self.predict_event())
        self.saveBtn.clicked.connect(self.save)
        self.classList.itemClicked.connect(self.highlight_clicked_item)
        self.classList.customContextMenuRequested.connect(self.show_tool_menu)
        self.fileList.itemDoubleClicked.connect(lambda item: self.switch_img(self.fileList.row(item)))

    # override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_D:
            self.next_img()
        elif event.key() == Qt.Key_A:
            self.prev_img()
        elif event.key() == Qt.Key_Delete:
            self.delete_event()
        elif event.key() == Qt.Key_Space:
            self.predict_event()
        elif event.modifiers() == Qt.ControlModifier and event.key() == Qt.Key_S:
            self.save()

        return super().keyPressEvent(event)

    def set_modified(self) -> None:
        self.is_modified = True

    def open_file(self) -> None:
        if self.confirm_modified():
            self.current_image_index = 0  # initial index

            file_path, _ = QFileDialog.getOpenFileName(None, "Select file", "", "Image Files (*.jpg;*.jpeg;*.png;*.bmp;)")
            if file_path:
                self.show_file_path([file_path])
                self.show_image(self.current_image_index)


    def open_dir(self) -> None:
        if self.confirm_modified():
            self.current_image_index = 0  # initial index

            folder_path = QFileDialog.getExistingDirectory(self, "Open folder", "./")
            if folder_path:
                extensions = ["*.jpg", "*.jpeg", "*.png", "*.bmp"]
                files = []
                for ext in extensions:
                    files.extend(Path(folder_path).glob(ext))

                if files:
                    self.show_file_path([str(img) for img in files])
                    self.show_image(self.current_image_index)


    def show_file_path(self, file_path: list) -> None:
        self.fileList.clear()
        self.fileList.addItems(file_path)
        self.fileList.setCurrentItem(self.fileList.item(0))


    def show_image(self, index: int) -> None:
        image = cv2.imread(self.fileList.item(index).text())
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        height, width, channel = image.shape

        bytesPerLine = 3 * width
        self.pixmap = QPixmap.fromImage(QImage(image, width, height, bytesPerLine, QImage.Format_RGB888))

        self.graphicsView.set_pixmap(self.pixmap)
        self.show_annotations(Path(self.fileList.item(index).text()))


    def show_annotations(self, file_path: Path) -> None:
        """Load the image's label file of the current save format, if any, and show its annotations."""
        annotations = load_annotations(self.save_format, file_path, self.classes, self.pixmap.width(), self.pixmap.height())
        self.scene.add_annotations(annotations)


    def next_img(self) -> None:
        if self.confirm_modified():
            if self.current_image_index+1 < len(self.fileList):
                self.current_image_index += 1
                self.switch_img(self.current_image_index)


    def prev_img(self) -> None:
        if self.confirm_modified():
            if self.current_image_index-1 >= 0:
                self.current_image_index -= 1
                self.switch_img(self.current_image_index)


    def switch_img(self, index: int) -> None:
        if self.confirm_modified():
            self.current_image_index = index
            self.show_image(index)
            self.fileList.setCurrentRow(index)


    def predict_event(self) -> None:
        """Turn the prompt points into a polygon with SAM.

        The prompt points are removed after use, and the user is asked for the polygon's class.
        """
        if self.pixmap is None or self.segmenter is None:
            return

        points, labels = self.scene.take_prompt_points()
        if points:
            image_path = self.fileList.currentItem().text()
            annotation = self.segmenter.predict(image_path, points, labels)
            if annotation is not None:
                self.scene.add_predicted(annotation)


    def delete_event(self) -> None:
        list_item = self.classList.currentItem()
        if list_item is not None:
            self.scene.remove_list_item(list_item)
            self.unsetCursor()
            self.set_modified()


    def confirm_modified(self) -> bool:
        if self.is_modified:
            reply = QMessageBox.warning(self, "Attention", "You have unsaved changes, process anyway?", QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.is_modified = False
                return True
            else:
                return False

        return True


    def highlight_clicked_item(self) -> None:
        self.scene.clearSelection()

        list_item = self.classList.currentItem()
        box_item = list_item.data(Qt.UserRole)
        box_item.setSelected(True)
        self.set_item_to_Top(box_item)

        self.scene.update()


    def set_item_to_Top(self, item: QGraphicsItem) -> None:
        z_values = [box.zValue() for box in self.scene.items()]
        item.setZValue(max(z_values) + 1)


    def show_tool_menu(self, pos: QPoint) -> None:
        item = self.classList.itemAt(pos)
        if item is not None:
            menu = QMenu(self.classList)

            delete_action = QAction("Delete", self.classList)
            delete_action.triggered.connect(lambda: self.delete_event())
            menu.addAction(delete_action)

            if not isinstance(item.data(Qt.UserRole), AlPromptPoint):
                class_action = QAction("Edit Class", self.classList)
                class_action.triggered.connect(lambda: self.edit_item_class(item))
                menu.addAction(class_action)

            menu.exec_(self.classList.mapToGlobal(pos))


    def edit_item_class(self, item: QListWidgetItem) -> None:
        selected_classes = self.scene.select_class()
        if selected_classes is not None:
            item.data(Qt.UserRole).classes = selected_classes
            item.setText(selected_classes)
            self.set_modified()


    def setup_format_menu(self) -> None:
        """Turn the format button into a drop-down menu of all save formats, grouped by shape."""
        menu = QMenu(self.changeFormatBtn)
        group = QActionGroup(menu)
        for title, formats in FORMAT_GROUPS.items():
            header = menu.addAction(title)
            header.setEnabled(False)
            for format in formats:
                action = menu.addAction(f"    {format.value}")
                action.setCheckable(True)
                action.setChecked(format == self.save_format)
                action.triggered.connect(lambda checked, f=format: self.change_save_format(f))
                group.addAction(action)
            menu.addSeparator()

        self.changeFormatBtn.setMenu(menu)
        self.changeFormatBtn.setPopupMode(QToolButton.InstantPopup)
        self.changeFormatBtn.setText(self.save_format.value)


    def change_save_format(self, format: AutoLabelFormat) -> None:
        self.save_format = format
        self.changeFormatBtn.setText(format.value)
        self.settings.setValue("format", format.value)


    def save(self) -> None:
        """Save the current image's annotations in the chosen format, into that format's sub-folder."""
        if self.pixmap is None:
            return

        image_path = Path(self.fileList.currentItem().text())
        save_path = save_annotations(self.save_format, image_path, self.scene.get_annotations(),
                                     self.classes, self.pixmap.width(), self.pixmap.height())

        self.statusbar.showMessage(f"Saved to {save_path.relative_to(image_path.parent).as_posix()}", 5000)
        self.is_modified = False
