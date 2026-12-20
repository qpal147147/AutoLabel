from enum import Enum
from pathlib import Path
from typing import List
import json
import xml.etree.ElementTree as ET

from core.shapes import Annotation, merge_parts


class AutoLabelFormat(Enum):
    """Save formats. The value is the name shown in the UI."""
    YOLO = "YOLO"
    PascalVOC = "Pascal VOC"
    YOLOSeg = "YOLO-seg"
    COCO = "COCO"
    YOLOOBB = "YOLO-OBB"


FORMAT_GROUPS = {
    "Box": [AutoLabelFormat.YOLO, AutoLabelFormat.PascalVOC],
    "Polygon": [AutoLabelFormat.YOLOSeg, AutoLabelFormat.COCO],
    "Rotated box": [AutoLabelFormat.YOLOOBB],
}

# the shape each format keeps, also used to show annotations while labelling
FORMAT_SHAPES = {
    AutoLabelFormat.YOLO: "box",
    AutoLabelFormat.PascalVOC: "box",
    AutoLabelFormat.YOLOSeg: "polygon",
    AutoLabelFormat.COCO: "polygon",
    AutoLabelFormat.YOLOOBB: "rotated",
}

FORMAT_FOLDERS = {
    AutoLabelFormat.YOLO: "yolo",
    AutoLabelFormat.PascalVOC: "voc",
    AutoLabelFormat.YOLOSeg: "yolo_seg",
    AutoLabelFormat.COCO: "coco",
    AutoLabelFormat.YOLOOBB: "yolo_obb",
}

YOLO_FORMATS = (AutoLabelFormat.YOLO, AutoLabelFormat.YOLOSeg, AutoLabelFormat.YOLOOBB)


def load_classes_from_file(file_path: Path) -> List[str]:
    if not file_path.exists():
        file_path.write_text("dog\nperson\ncat\ntv\ncar")

    return [line.strip() for line in file_path.read_text().splitlines() if line.strip()]


def label_path(format: AutoLabelFormat, image_path: Path) -> Path:
    """Return where the label file of an image is stored: a sub-folder per format next to the image."""
    folder = image_path.parent / FORMAT_FOLDERS[format]
    if format == AutoLabelFormat.COCO:
        return folder / "annotations.json"
    if format == AutoLabelFormat.PascalVOC:
        return folder / f"{image_path.stem}.xml"
    return folder / f"{image_path.stem}.txt"


def save_annotations(format: AutoLabelFormat, image_path: Path, annotations: List[Annotation],
                     classes: List[str], width: int, height: int) -> Path:
    """Save an image's annotations in the chosen format, in that format's sub-folder.

    Annotations whose class is not in `classes` are skipped. YOLO folders also get a copy of
    the class list, since YOLO files only store class ids.

    Args:
        format: The save format.
        image_path: The image the annotations belong to.
        annotations: Annotations in original image pixels.
        classes: Class names; the index is the class id.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        The written label file.
    """
    path = label_path(format, image_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    annotations = [ann for ann in (a.fixed(width, height) for a in annotations if a.classes in classes) if ann]

    if format == AutoLabelFormat.PascalVOC:
        write_voc(path, image_path, annotations, width, height)
    elif format == AutoLabelFormat.COCO:
        write_coco(path, image_path.name, annotations, classes, width, height)
    else:
        write_yolo(path, format, annotations, classes, width, height)
        (path.parent / "classes.txt").write_text("\n".join(classes) + "\n")

    return path


def load_annotations(format: AutoLabelFormat, image_path: Path, classes: List[str],
                     width: int, height: int) -> List[Annotation]:
    """Load an image's annotations from the chosen format's sub-folder, if the file exists."""
    path = label_path(format, image_path)
    if not path.exists():
        return []

    if format == AutoLabelFormat.PascalVOC:
        return read_voc(path, width, height)
    if format == AutoLabelFormat.COCO:
        return read_coco(path, image_path.name, classes, width, height)
    return read_yolo(path, classes, width, height)


# ---------- YOLO (box / seg / OBB) ----------
def read_yolo(file_path: Path, classes: List[str], width: int, height: int) -> List[Annotation]:
    """Read a YOLO label file. Box, seg, and OBB files are told apart per line by the number of values.

    - class x y w h: a box. Bad values from old versions (negative size, over 1) are repaired.
    - class x1 y1 x2 y2 x3 y3 ...: a polygon (seg, or the 4 corners of an OBB).

    Args:
        file_path: The .txt label file.
        classes: Class names; a line's class index points into this list.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Annotations in original image pixels.
    """
    annotations = []
    for line in Path(file_path).read_text().splitlines():
        values = line.split()
        if not values:
            continue

        classes_idx = int(values[0])
        if not 0 <= classes_idx < len(classes):
            print(f"The categories of \"{file_path}\" and the classes file are inconsistent.")
            continue

        numbers = [float(val) for val in values[1:]]
        if len(numbers) == 4:
            x, y, w, h = numbers
            w, h = abs(w), abs(h)
            annotation = Annotation.from_box((x - w / 2) * width, (y - h / 2) * height,
                                             (x + w / 2) * width, (y + h / 2) * height, classes[classes_idx])
        elif len(numbers) >= 6 and len(numbers) % 2 == 0:
            points = [(numbers[i] * width, numbers[i + 1] * height) for i in range(0, len(numbers), 2)]
            annotation = Annotation([points], classes[classes_idx])
        else:
            continue

        annotation = annotation.fixed(width, height)
        if annotation:
            annotations.append(annotation)

    return annotations


def write_yolo(file_path: Path, format: AutoLabelFormat, annotations: List[Annotation],
               classes: List[str], width: int, height: int) -> None:
    """Write annotations to a YOLO label file, normalized to 0~1.

    - YOLO: class x_center y_center w h of the enclosing box.
    - YOLO-seg: class x1 y1 x2 y2 ... of the polygon; several parts are merged into one outline.
    - YOLO-OBB: class x1 y1 ... x4 y4 of the smallest rotated rectangle.

    Args:
        file_path: The .txt label file.
        format: One of the YOLO formats.
        annotations: Annotations in original image pixels, already clipped to the image.
        classes: Class names; the index is written as the class id.
        width: Image width in pixels.
        height: Image height in pixels.
    """
    def clip(val):
        return min(max(val, 0.0), 1.0)

    lines = []
    for ann in annotations:
        classes_idx = classes.index(ann.classes)

        if format == AutoLabelFormat.YOLO:
            x1, y1, x2, y2 = ann.box()
            values = [(x1 + x2) / 2 / width, (y1 + y2) / 2 / height, (x2 - x1) / width, (y2 - y1) / height]
        else:
            points = merge_parts(ann.parts) if format == AutoLabelFormat.YOLOSeg else ann.rotated_box()
            values = [v for x, y in points for v in (x / width, y / height)]

        lines.append(f"{classes_idx} " + " ".join(f"{clip(v):.6f}" for v in values) + "\n")

    Path(file_path).write_text("".join(lines))


# ---------- Pascal VOC (box only) ----------
def read_voc(file_path: Path, width: int, height: int) -> List[Annotation]:
    """Read a Pascal VOC .xml label file.

    Args:
        file_path: The .xml label file.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Box annotations in original image pixels, clipped to the image.
    """
    annotations = []
    root = ET.parse(file_path).getroot()
    for obj in root.iter("object"):
        bndbox = obj.find("bndbox")
        x1, y1, x2, y2 = [float(bndbox.find(tag).text) for tag in ("xmin", "ymin", "xmax", "ymax")]
        annotation = Annotation.from_box(x1, y1, x2, y2, obj.find("name").text).fixed(width, height)
        if annotation:
            annotations.append(annotation)

    return annotations


def write_voc(file_path: Path, image_path: Path, annotations: List[Annotation], width: int, height: int) -> None:
    """Write the enclosing boxes of the annotations to a Pascal VOC .xml label file.

    Args:
        file_path: The .xml label file.
        image_path: The image these annotations belong to.
        annotations: Annotations in original image pixels, already clipped to the image.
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

    for ann in annotations:
        obj = add(root, "object")
        add(obj, "name", ann.classes)
        add(obj, "pose", "Unspecified")
        add(obj, "truncated", 0)
        add(obj, "difficult", 0)

        bndbox = add(obj, "bndbox")
        for tag, val in zip(("xmin", "ymin", "xmax", "ymax"), ann.box()):
            add(bndbox, tag, round(val))

    tree = ET.ElementTree(root)
    ET.indent(tree)
    tree.write(file_path, encoding="utf-8")


# ---------- COCO (bbox + polygon segmentation) ----------
def read_coco(file_path: Path, file_name: str, classes: List[str], width: int, height: int) -> List[Annotation]:
    """Read one image's annotations from a COCO annotations.json.

    Polygon segmentations are read as polygons. Annotations without one (empty, or RLE) fall back
    to their bbox.

    Args:
        file_path: The annotations.json file.
        file_name: Image file name, as stored in "images".
        classes: Class names; a category id is an index into this list.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        Annotations in original image pixels, clipped to the image.
    """
    data = json.loads(Path(file_path).read_text())

    image_ids = [img["id"] for img in data["images"] if img["file_name"] == file_name]
    if not image_ids:
        return []

    annotations = []
    for annot in data["annotations"]:
        if annot["image_id"] != image_ids[0]:
            continue

        category_id = annot["category_id"]
        if not 0 <= category_id < len(classes):
            print(f"The categories of \"{file_path}\" and the classes file are inconsistent.")
            continue

        segmentation = annot.get("segmentation")
        if isinstance(segmentation, list) and segmentation:
            parts = [[(seg[i], seg[i + 1]) for i in range(0, len(seg) - 1, 2)] for seg in segmentation]
            annotation = Annotation(parts, classes[category_id])
        else:
            x, y, w, h = annot["bbox"]
            annotation = Annotation.from_box(x, y, x + w, y + h, classes[category_id])

        annotation = annotation.fixed(width, height)
        if annotation:
            annotations.append(annotation)

    return annotations


def write_coco(file_path: Path, file_name: str, annotations: List[Annotation],
               classes: List[str], width: int, height: int) -> None:
    """Save one image's annotations into a COCO annotations.json, with bbox and polygon segmentation.

    The existing file is read first: this image's entries are replaced, other images are kept,
    and all ids are renumbered.

    Args:
        file_path: The annotations.json file. Created if it does not exist.
        file_name: Image file name, stored in "images".
        annotations: Annotations in original image pixels, already clipped to the image.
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
    coco_annotations = [annot for annot in data["annotations"]
                        if annot["image_id"] != old_image_id and annot["image_id"] in id_mapping]
    for annot in coco_annotations:
        annot["image_id"] = id_mapping[annot["image_id"]]
    for idx, img in enumerate(images):
        img["id"] = idx

    for ann in annotations:
        x1, y1, x2, y2 = ann.box()
        coco_annotations.append({
            "iscrowd": 0,
            "ignore": 0,
            "image_id": image["id"],
            "bbox": [round(x1, 2), round(y1, 2), round(x2 - x1, 2), round(y2 - y1, 2)],
            "area": round(ann.area(), 2),
            "segmentation": [[round(v, 2) for x, y in part for v in (x, y)] for part in ann.parts],
            "category_id": classes.index(ann.classes),
            "id": None,
        })

    for idx, annot in enumerate(coco_annotations):
        annot["id"] = idx

    data = {
        "images": images,
        "annotations": coco_annotations,
        "categories": [{"supercategory": "none", "id": idx, "name": name} for idx, name in enumerate(classes)],
    }
    file_path.write_text(json.dumps(data, indent=4))
