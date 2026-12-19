from pathlib import Path
import argparse
import sys

from PyQt5 import QtWidgets

from core.formats import load_classes_from_file
from ui.mainWindow import AutoLabel


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AutoLabel: box annotation with SAM")
    parser.add_argument("--model", default="small", choices=["tiny", "small", "base-plus", "large"], help="SAM 2.1 model size")
    parser.add_argument("--classes", type=Path, default=Path("classes.txt"), help="class list file, one class per line")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    from core.sam import SA     # imported here so the UI modules do not need torch
    segmenter = SA(size=args.model)

    app = QtWidgets.QApplication(sys.argv)
    window = AutoLabel(load_classes_from_file(args.classes), segmenter)
    window.show()
    sys.exit(app.exec_())
