# AutoLabel
A simple annotation tool for object detection and instance segmentation, built with PyQt.
It works like [LabelImg](https://github.com/heartexlabs/labelImg), and uses [SAM 2.1](https://github.com/facebookresearch/sam2) to outline objects from a few clicks.

## What's New
- **2026-12-20**: Polygon and rotated box support, for instance segmentation and rotated object detection.
- **2026-12-20**: Bug fixes and upgrade to SAM 2.1. Faster and more accurate labeling.
- **2023-06-21**: First release. Quick object labeling with SAM.

## Features

### Draw a box
Drag on the image to draw a box, then pick a class.
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/annotate.gif" alt="Annotate" width="600" height="402">

### Outline an object with SAM
1. Left click on the object to add a green point (part of the object).
2. Right click to add a red point (not part of the object).
3. Press `Space`. The result is shown as the shape of the chosen format: box, rotated box, or polygon.

- Box and rotated box: drag a corner to resize.
- Polygon: click it to show its points, then drag a point to fix the outline.

Changing the format keeps the SAM outline, so you can label once and save in every format.

<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_1.gif" alt="Automated annotations" width="600" height="402">
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_2.gif" alt="Automated annotations" width="600" height="402">
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_3.gif" alt="Automated annotations" width="600" height="402">
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_4.gif" alt="Automated annotations" width="600" height="402">

### Save
Click the format button to choose a format. Labels are saved in a folder next to the images.

| Format | Saves | File |
| :-- | :-- | :-- |
| YOLO | Box | `yolo/image_name.txt` |
| Pascal VOC | Box | `voc/image_name.xml` |
| YOLO-seg | Polygon | `yolo_seg/image_name.txt` |
| COCO | Box and polygon | `coco/annotations.json` |
| YOLO-OBB | Rotated box | `yolo_obb/image_name.txt` |

Box formats save the box around each polygon. YOLO folders also get a `classes.txt`.

In the file list, a green check means the image is saved in the chosen format. A red cross means it is not saved, or has unsaved changes.

### Load
When you open an image, its labels are loaded from the folder of the chosen format.
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/visualization.gif" alt="Visualization" width="600" height="402">

### Hotkeys
| Hotkey | Description |
| :--: | :--: |
| D | Next image |
| A | Previous image |
| Space | Get the outline from the points (SAM) |
| Del | Delete the selected item |
| Ctrl + S | Save |
| Ctrl + Z | Undo |
| Ctrl + Y | Redo |
| ↑→↓← | Move the selected item |
| Ctrl + Wheel | Zoom in or out (only for the current image) |

## Install
```bash
conda create -n autolabel python=3.14
conda activate autolabel
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install --no-build-isolation -r requirements.txt
```
The SAM 2.1 model is downloaded to `checkpoints/` the first time you run the program.

Without internet, download the model yourself and put it in `checkpoints/`:

| `--model` | File |
| :-- | :-- |
| tiny | [sam2.1_hiera_tiny.pt](https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_tiny.pt) |
| small | [sam2.1_hiera_small.pt](https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_small.pt) |
| base-plus | [sam2.1_hiera_base_plus.pt](https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_base_plus.pt) |
| large | [sam2.1_hiera_large.pt](https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_large.pt) |

## Usage
1. Edit `classes.txt`, one class per line.
   ```txt
   dog
   person
   cat
   ```
2. Run
   ```bash
   python autoLabel.py
   ```
   Options:
   - `--model`: `tiny`, `small` (default), `base-plus` or `large`. Bigger is more accurate but slower.
   - `--classes`: path to the class file. Default is `classes.txt`.

## Test
```bash
pytest tests/
```

## Reference
- [sam2](https://github.com/facebookresearch/sam2)
- [labelImg](https://github.com/heartexlabs/labelImg)
