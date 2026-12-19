# AutoLabel
A simple box annotation tool for object detection, built with PyQt.
It works like [LabelImg](https://github.com/heartexlabs/labelImg), and uses [SAM 2.1](https://github.com/facebookresearch/sam2) to draw boxes from a few clicks.

## Features

### Draw a box
Drag on the image to draw a box, then pick a class.
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/annotate.gif" alt="Annotate" width="600" height="402">

### Draw a box with SAM
1. Left click on the object to add a green point (part of the object).
2. Right click to add a red point (not part of the object).
3. Press `Space` to get the box.

<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_1.gif" alt="Automated annotations" width="600" height="402">
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_2.gif" alt="Automated annotations" width="600" height="402">
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/sam_3.gif" alt="Automated annotations" width="600" height="402">

### Save
Three formats: `YOLO`, `Pascal VOC` and `COCO`. The default is `YOLO`.
- YOLO: `image_name.txt`
- Pascal VOC: `image_name.xml`
- COCO: `annotations.json`, shared by all images in the folder.

### Load
Put the label files in the same folder as the images. They are loaded when you open an image.
<img src="https://github.com/qpal147147/AutoLabel/blob/main/samples/visualization.gif" alt="Visualization" width="600" height="402">

### Hotkeys
| Hotkey | Description |
| :--: | :--: |
| D | Next image |
| A | Previous image |
| Space | Get a box from the points (SAM) |
| Del | Delete the selected item |
| Ctrl + S | Save |
| ↑→↓← | Move the selected box |

## Install
```bash
conda create -n autolabel python=3.14
conda activate autolabel
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install --no-build-isolation -r requirements.txt
```
The SAM 2.1 model is downloaded the first time you run the program.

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
