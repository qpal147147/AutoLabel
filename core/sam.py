from typing import List, Optional

import cv2
import numpy as np
import torch
from segment_anything import SamPredictor, sam_model_registry

from core.shapes import Box, mask_to_box


class SA():
    def __init__(self, model_name="vit_b", model_path=None, gpu=True):
        assert model_path is not None, "Missing \"model_path\" parameter!"
        self.device = "cuda" if torch.cuda.is_available() and gpu else "cpu"

        sam = sam_model_registry[model_name](checkpoint=model_path)
        sam.to(device=self.device)
        self.predictor = SamPredictor(sam)

    def predict_box(self, img_path: str, input_point_list: List[List[float]], input_label_list: List[int]) -> Optional[Box]:
        """Predict the box of one object from prompt points.

        Args:
            img_path: The image to segment.
            input_point_list: [[x, y], ...] in original image pixels.
            input_label_list: 1 for a positive point, 0 for a negative point.

        Returns:
            The object's box in original image pixels, or None if nothing was segmented.
        """
        image = cv2.imread(img_path)
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        self.predictor.set_image(image)

        masks, scores, logits = self.predictor.predict(
            point_coords=np.array(input_point_list),
            point_labels=np.array(input_label_list),
            multimask_output=False,
        )
        return mask_to_box(masks[0])
