from pathlib import Path
from typing import List, Optional
import sys
import urllib.request

import cv2
import numpy as np
import torch
from sam2.build_sam import build_sam2
from sam2.sam2_image_predictor import SAM2ImagePredictor

from core.shapes import Annotation, mask_to_polygon

# model size: (config inside the sam2 package, checkpoint file name)
MODELS = {
    "tiny": ("configs/sam2.1/sam2.1_hiera_t.yaml", "sam2.1_hiera_tiny.pt"),
    "small": ("configs/sam2.1/sam2.1_hiera_s.yaml", "sam2.1_hiera_small.pt"),
    "base-plus": ("configs/sam2.1/sam2.1_hiera_b+.yaml", "sam2.1_hiera_base_plus.pt"),
    "large": ("configs/sam2.1/sam2.1_hiera_l.yaml", "sam2.1_hiera_large.pt"),
}
CHECKPOINT_DIR = Path(__file__).resolve().parents[1] / "checkpoints"
DOWNLOAD_URL = "https://dl.fbaipublicfiles.com/segment_anything_2/092824/"


def get_checkpoint(size: str) -> Path:
    """Return the local checkpoint of a model size, downloading it first if it is missing.

    Models live in the checkpoints/ folder of the project. Without a network connection the user
    can download the file and put it there by hand.

    Args:
        size: One of MODELS.

    Returns:
        Path to the checkpoint file.

    Raises:
        SystemExit: The file is missing and cannot be downloaded.
    """
    path = CHECKPOINT_DIR / MODELS[size][1]
    if path.exists():
        return path

    url = DOWNLOAD_URL + path.name
    part = path.with_suffix(".part")    # renamed only when complete, so a broken download is never used

    shown = [-1]

    def progress(blocks, block_size, total):
        percent = min(blocks * block_size * 100 // total, 100) if total > 0 else 0
        if percent != shown[0]:
            shown[0] = percent
            print(f"\rDownloading {path.name}: {percent}%", end="", flush=True)

    try:
        CHECKPOINT_DIR.mkdir(exist_ok=True)
        urllib.request.urlretrieve(url, part, reporthook=progress)
        print()
    except OSError as e:
        part.unlink(missing_ok=True)
        sys.exit(f"\nCannot download the SAM 2.1 model ({e}).\nDownload it from:\n  {url}\nand put it at:\n  {path}")

    part.rename(path)
    return path


class SA():
    def __init__(self, size: str = "small", gpu: bool = True):
        self.device = "cuda" if torch.cuda.is_available() and gpu else "cpu"
        config, _ = MODELS[size]
        model = build_sam2(config, str(get_checkpoint(size)), device=self.device)
        self.predictor = SAM2ImagePredictor(model)
        self.image_path = None      # the image whose embedding is cached in the predictor

    def set_image(self, img_path: str) -> None:
        """Encode the image, only if it is not the one already encoded."""
        if img_path == self.image_path:
            return

        image = cv2.imread(img_path)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        with torch.inference_mode():
            self.predictor.set_image(image)
        self.image_path = img_path

    def predict(self, img_path: str, input_point_list: List[List[float]], input_label_list: List[int]) -> Optional[Annotation]:
        """Predict the outline of one object from prompt points.

        With a single point SAM cannot tell the part from the whole (shirt or person), so it
        returns several masks and the one with the best score is used.

        Args:
            img_path: The image to segment.
            input_point_list: [[x, y], ...] in original image pixels.
            input_label_list: 1 for a positive point, 0 for a negative point.

        Returns:
            The object's polygon in original image pixels, or None if nothing was segmented.
        """
        self.set_image(img_path)

        with torch.inference_mode():
            masks, scores, logits = self.predictor.predict(
                point_coords=np.array(input_point_list),
                point_labels=np.array(input_label_list),
                multimask_output=len(input_point_list) == 1,
            )
        return mask_to_polygon(masks[np.argmax(scores)])
