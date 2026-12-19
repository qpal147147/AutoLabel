from enum import Enum
from pathlib import Path
from typing import List
import json
import xml.etree.ElementTree as ET

from core.shapes import Box


class AutoLabelFormat(Enum):
    PascalVOC = 0
    COCO = 1
    YOLO = 2


def load_classes_from_file(file_path: Path) -> List[str]:
    if not file_path.exists():
        file_path.write_text("dog\nperson\ncat\ntv\ncar")

    return [line.strip() for line in file_path.read_text().splitlines() if line.strip()]


# ---------- YOLO ----------
def read_yolo(file_path: Path, classes: List[str], width: int, height: int) -> List[Box]:
    """Read a YOLO label file.

    Bad values written by old versions (negative size, values over 1) are repaired.

    Args:
        file_path: The .txt label file.
        classes: Class names; a line's class index points into this list.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Boxes in original image pixels.
    """
    boxes = []
    for line in Path(file_path).read_text().splitlines():
        values = line.split()
        if len(values) != 5:
            continue

        classes_idx = int(values[0])
        if not 0 <= classes_idx < len(classes):
            print(f"The categories of \"{file_path}\" and the classes file are inconsistent.")
            continue

        x, y, w, h = [float(val) for val in values[1:]]
        w, h = abs(w), abs(h)
        x, y, w, h = [min(max(val, 0.0), 1.0) for val in (x, y, w, h)]

        box = Box((x - w / 2) * width, (y - h / 2) * height,
                  (x + w / 2) * width, (y + h / 2) * height, classes[classes_idx])
        boxes.append(box.fixed(width, height))

    return boxes


def write_yolo(file_path: Path, boxes: List[Box], classes: List[str], width: int, height: int) -> None:
    """Write boxes to a YOLO label file (class x_center y_center w h, normalized to 0~1).

    Args:
        file_path: The .txt label file.
        boxes: Boxes in original image pixels. Boxes whose class is not in `classes` are skipped.
        classes: Class names; the index is written as the class id.
        width: Image width in pixels.
        height: Image height in pixels.
    """
    lines = []
    for box in boxes:
        if box.classes not in classes:
            continue

        box = box.fixed(width, height)
        x = (box.x1 + box.x2) / 2 / width
        y = (box.y1 + box.y2) / 2 / height
        w = (box.x2 - box.x1) / width
        h = (box.y2 - box.y1) / height
        lines.append(f"{classes.index(box.classes)} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n")

    Path(file_path).write_text("".join(lines))


# ---------- Pascal VOC ----------
def read_voc(file_path: Path, width: int, height: int) -> List[Box]:
    """Read a Pascal VOC .xml label file.

    Args:
        file_path: The .xml label file.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Boxes in original image pixels, sorted and clipped to the image.
    """
    boxes = []
    root = ET.parse(file_path).getroot()
    for obj in root.iter("object"):
        bndbox = obj.find("bndbox")
        x1, y1, x2, y2 = [float(bndbox.find(tag).text) for tag in ("xmin", "ymin", "xmax", "ymax")]
        boxes.append(Box(x1, y1, x2, y2, obj.find("name").text).fixed(width, height))

    return boxes


def write_voc(file_path: Path, image_path: Path, boxes: List[Box], classes: List[str], width: int, height: int) -> None:
    """Write boxes to a Pascal VOC .xml label file.

    Args:
        file_path: The .xml label file.
        image_path: The image these boxes belong to.
        boxes: Boxes in original image pixels. Boxes whose class is not in `classes` are skipped.
        classes: Class names.
        width: Image width in pixels.
        height: Image height in pixels.
    """
    def add(parent, tag, text=None):
        elem = ET.SubElement(parent, tag)
        if text is not None:
            elem.text = str(text)
        return elem

    root = ET.Element("annotation")
    add(root, "folder", image_path.parent.name)
    add(root, "filename", image_path.name)
    add(root, "path", str(image_path))
    add(add(root, "source"), "database", "Unknown")

    size = add(root, "size")
    add(size, "width", width)
    add(size, "height", height)
    add(size, "depth", 3)
    add(root, "segmented", 0)

    for box in boxes:
        if box.classes not in classes:
            continue

        box = box.fixed(width, height)
        obj = add(root, "object")
        add(obj, "name", box.classes)
        add(obj, "pose", "Unspecified")
        add(obj, "truncated", 0)
        add(obj, "difficult", 0)

        bndbox = add(obj, "bndbox")
        for tag, val in zip(("xmin", "ymin", "xmax", "ymax"), (box.x1, box.y1, box.x2, box.y2)):
            add(bndbox, tag, round(val))

    tree = ET.ElementTree(root)
    ET.indent(tree)
    tree.write(file_path, encoding="utf-8")


# ---------- COCO ----------
def read_coco(file_path: Path, file_name: str, classes: List[str], width: int, height: int) -> List[Box]:
    """Read one image's boxes from a COCO annotations.json.

    Args:
        file_path: The annotations.json file.
        file_name: Image file name, as stored in "images".
        classes: Class names; a category id is an index into this list.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Boxes in original image pixels, sorted and clipped to the image.
    """
    data = json.loads(Path(file_path).read_text())

    image_ids = [img["id"] for img in data["images"] if img["file_name"] == file_name]
    if not image_ids:
        return []

    boxes = []
    for annot in data["annotations"]:
        if annot["image_id"] != image_ids[0]:
            continue

        category_id = annot["category_id"]
        if not 0 <= category_id < len(classes):
            print(f"The categories of \"{file_path}\" and the classes file are inconsistent.")
            continue

        x, y, w, h = annot["bbox"]
        boxes.append(Box(x, y, x + w, y + h, classes[category_id]).fixed(width, height))

    return boxes


def write_coco(file_path: Path, file_name: str, boxes: List[Box], classes: List[str], width: int, height: int) -> None:
    """Save one image's boxes into a COCO annotations.json.

    The existing file is read first: this image's entries are replaced, other images are kept,
    and all ids are renumbered.

    Args:
        file_path: The annotations.json file. Created if it does not exist.
        file_name: Image file name, stored in "images".
        boxes: Boxes in original image pixels. Boxes whose class is not in `classes` are skipped.
        classes: Class names; the index is written as the category id.
        width: Image width in pixels.
        height: Image height in pixels.
    """
    file_path = Path(file_path)
    data = json.loads(file_path.read_text()) if file_path.exists() else {"images": [], "annotations": []}

    # replace this image (keep its position) or append it
    images = data["images"]
    image = {"id": None, "file_name": file_name, "width": width, "height": height}
    names = [img["file_name"] for img in images]
    if file_name in names:
        old_image_id = images[names.index(file_name)]["id"]
        images[names.index(file_name)] = image
    else:
        old_image_id = None
        images.append(image)

    # renumber images, keep annotations of the other images
    id_mapping = {img["id"]: idx for idx, img in enumerate(images) if img is not image}
    annotations = [annot for annot in data["annotations"]
                   if annot["image_id"] != old_image_id and annot["image_id"] in id_mapping]
    for annot in annotations:
        annot["image_id"] = id_mapping[annot["image_id"]]
    for idx, img in enumerate(images):
        img["id"] = idx

    for box in boxes:
        if box.classes not in classes:
            continue

        box = box.fixed(width, height)
        x, y = round(box.x1), round(box.y1)
        w, h = round(box.x2) - x, round(box.y2) - y
        annotations.append({
            "iscrowd": 0,
            "ignore": 0,
            "image_id": image["id"],
            "bbox": [float(x), float(y), float(w), float(h)],
            "area": float(w * h),
            "segmentation": [],
            "category_id": classes.index(box.classes),
            "id": None,
        })

    for idx, annot in enumerate(annotations):
        annot["id"] = idx

    data = {
        "images": images,
        "annotations": annotations,
        "categories": [{"supercategory": "none", "id": idx, "name": name} for idx, name in enumerate(classes)],
    }
    file_path.write_text(json.dumps(data, indent=4))
