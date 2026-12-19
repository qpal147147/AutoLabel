from typing import List, Optional

from PyQt5.QtWidgets import QDialog, QVBoxLayout, QListWidget, QDialogButtonBox


class CategoryDialog(QDialog):
    def __init__(self, classes: List[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select Classes")

        layout = QVBoxLayout()
        self.listWidget = QListWidget()
        self.listWidget.addItems(classes)
        self.listWidget.setCurrentRow(0)
        self.listWidget.itemDoubleClicked.connect(lambda: self.accept())
        layout.addWidget(self.listWidget)

        self.buttonBox = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)
        layout.addWidget(self.buttonBox)
        self.setLayout(layout)

    def selected_class(self) -> Optional[str]:
        if self.exec_() == QDialog.Accepted and self.listWidget.currentItem() is not None:
            return self.listWidget.currentItem().text()
        return None

