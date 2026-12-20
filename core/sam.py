from typing import List, Optional

import cv2
import numpy as np
import torch
from sam2.sam2_image_predictor import SAM2ImagePredictor

from core.shapes import Annotation, mask_to_polygon


class SA():
    def __init__(self, size: str = "small", gpu: bool = True):
        self.device = "cuda" if torch.cuda.is_available() and gpu else "cpu"
        # downloaded from Hugging Face on first use, then cached
        self.predictor = SAM2ImagePredictor.from_pretrained(f"facebook/sam2.1-hiera-{size}", device=self.device)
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
