from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class Box:
    """An axis-aligned box in original image pixels."""
    x1: float
    y1: float
    x2: float
    y2: float
    classes: Optional[str] = None

    def fixed(self, width: int, height: int) -> "Box":
        """Return a copy with sorted corners, clipped to the image.

        Args:
            width: Image width in pixels.
            height: Image height in pixels.

        Returns:
            A box with x1 <= x2 and y1 <= y2, inside [0, width] x [0, height].
        """
        x1, x2 = sorted((self.x1, self.x2))
        y1, y2 = sorted((self.y1, self.y2))
        x1, x2 = [min(max(val, 0), width) for val in (x1, x2)]
        y1, y2 = [min(max(val, 0), height) for val in (y1, y2)]
        return Box(x1, y1, x2, y2, self.classes)


def mask_to_box(mask: np.ndarray, min_ratio: float = 0.1) -> Optional[Box]:
    """Convert a segmentation mask to the box that encloses the object.

    Every connected region at least `min_ratio` the size of the largest region is kept,
    so an object split by an occluder still gets one complete box, while small noise is ignored.

    Args:
        mask: 2D array, non-zero where the object is.
        min_ratio: Regions smaller than this fraction of the largest region are ignored.

    Returns:
        The enclosing box in mask pixels, or None if the mask is empty.
    """
    count, _, stats, _ = cv2.connectedComponentsWithStats(np.uint8(mask > 0))
    regions = stats[1:]     # row 0 is the background
    if len(regions) == 0:
        return None

    areas = regions[:, cv2.CC_STAT_AREA]
    kept = regions[areas >= areas.max() * min_ratio]

    x1 = kept[:, cv2.CC_STAT_LEFT].min()
    y1 = kept[:, cv2.CC_STAT_TOP].min()
    x2 = (kept[:, cv2.CC_STAT_LEFT] + kept[:, cv2.CC_STAT_WIDTH]).max()
    y2 = (kept[:, cv2.CC_STAT_TOP] + kept[:, cv2.CC_STAT_HEIGHT]).max()
    return Box(int(x1), int(y1), int(x2), int(y2))
