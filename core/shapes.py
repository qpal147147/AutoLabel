from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

Point = Tuple[float, float]


@dataclass
class Annotation:
    """One labelled object: a class and a polygon in original image pixels.

    The polygon can have several parts, e.g. an object split in two by an occluder.
    """
    parts: List[List[Point]] = field(default_factory=list)
    classes: Optional[str] = None

    @classmethod
    def from_box(cls, x1: float, y1: float, x2: float, y2: float, classes: Optional[str] = None) -> "Annotation":
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        return cls([[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]], classes)

    def points(self) -> np.ndarray:
        return np.array([p for part in self.parts for p in part], dtype=np.float64).reshape(-1, 2)

    def box(self) -> Tuple[float, float, float, float]:
        """Return the enclosing axis-aligned box (x1, y1, x2, y2)."""
        pts = self.points()
        x1, y1 = pts.min(axis=0)
        x2, y2 = pts.max(axis=0)
        return float(x1), float(y1), float(x2), float(y2)

    def rotated_box(self) -> List[Point]:
        """Return the 4 corners of the smallest rotated rectangle enclosing all parts."""
        corners = cv2.boxPoints(cv2.minAreaRect(self.points().astype(np.float32)))
        return [(float(x), float(y)) for x, y in corners]

    def is_box(self) -> bool:
        """True if the polygon is a single axis-aligned rectangle (e.g. drawn by hand)."""
        if len(self.parts) != 1 or len(self.parts[0]) != 4:
            return False
        x1, y1, x2, y2 = self.box()
        return all(x in (x1, x2) and y in (y1, y2) for x, y in self.parts[0])

    def as_shape(self, shape: str) -> "Annotation":
        """Return the shape a save format keeps: "box", "rotated" (rotated box) or "polygon" (unchanged)."""
        if shape == "box":
            return Annotation.from_box(*self.box(), self.classes)
        if shape == "rotated":
            return Annotation([self.rotated_box()], self.classes)
        return self

    def translated(self, dx: float, dy: float) -> "Annotation":
        return Annotation([[(x + dx, y + dy) for x, y in part] for part in self.parts], self.classes)

    def area(self) -> float:
        return float(sum(cv2.contourArea(np.array(part, dtype=np.float32)) for part in self.parts))

    def fixed(self, width: int, height: int) -> Optional["Annotation"]:
        """Return a copy with every point clipped to the image, or None if nothing usable is left.

        Args:
            width: Image width in pixels.
            height: Image height in pixels.

        Returns:
            The clipped annotation. Parts with fewer than 3 points are dropped, and None is
            returned if no part is left or the shape has no area.
        """
        parts = [[(min(max(x, 0), width), min(max(y, 0), height)) for x, y in part] for part in self.parts]
        parts = [part for part in parts if len(part) >= 3]
        if not parts:
            return None

        annotation = Annotation(parts, self.classes)
        x1, y1, x2, y2 = annotation.box()
        return annotation if x2 > x1 and y2 > y1 else None


def mask_to_polygon(mask: np.ndarray, min_ratio: float = 0.1, epsilon_ratio: float = 0.002) -> Optional[Annotation]:
    """Convert a segmentation mask to a simplified polygon.

    Every connected region at least `min_ratio` the size of the largest region becomes one part,
    so an object split by an occluder keeps all its pieces while small noise is ignored. Each
    outline is simplified with approxPolyDP, allowing an error of `epsilon_ratio` of its perimeter.

    Args:
        mask: 2D array, non-zero where the object is.
        min_ratio: Regions smaller than this fraction of the largest region are ignored.
        epsilon_ratio: Simplification tolerance as a fraction of each outline's perimeter.

    Returns:
        The polygon in mask pixels, or None if the mask is empty.
    """
    count, labels, stats, _ = cv2.connectedComponentsWithStats(np.uint8(mask > 0))
    areas = stats[1:, cv2.CC_STAT_AREA]     # label 0 is the background
    if len(areas) == 0:
        return None

    parts = []
    for label in np.flatnonzero(areas >= areas.max() * min_ratio) + 1:
        contours, _ = cv2.findContours(np.uint8(labels == label), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        contour = max(contours, key=cv2.contourArea)
        approx = cv2.approxPolyDP(contour, epsilon_ratio * cv2.arcLength(contour, True), True).reshape(-1, 2)
        if len(approx) >= 3:
            parts.append([(float(x), float(y)) for x, y in approx])

    return Annotation(parts) if parts else None


def merge_parts(parts: List[List[Point]]) -> List[Point]:
    """Join several outlines into one, for formats that allow one outline per object (YOLO-seg).

    Each next part is attached at the closest pair of points: the outline goes out to the part,
    around it, and back the same way, so the filled shape still covers every part.

    Args:
        parts: Outlines as lists of (x, y).

    Returns:
        One outline as a list of (x, y).
    """
    merged = list(parts[0])
    for part in parts[1:]:
        a = np.array(merged)
        b = np.array(part)
        dist = ((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2)
        i, j = np.unravel_index(dist.argmin(), dist.shape)
        loop = list(part[j:]) + list(part[:j + 1])
        merged = merged[:i + 1] + loop + merged[i:]
    return merged
