from copy import deepcopy
from typing import List, Optional

import numpy as np

from core.shapes import Annotation


def same_state(a: List[Annotation], b: List[Annotation], tol: float = 1e-3) -> bool:
    """True if two snapshots have the same classes and shapes, ignoring tiny float differences.

    Converting between the shown pixmap and original pixels can add such differences, so a plain
    == would see an undone state as changed.
    """
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x.classes != y.classes or [len(p) for p in x.parts] != [len(p) for p in y.parts]:
            return False
        if not np.allclose(x.points(), y.points(), atol=tol):
            return False
    return True


class History:
    """Undo/redo stack of annotation snapshots, one snapshot per finished edit."""

    def __init__(self, limit: int = 100) -> None:
        self.limit = limit
        self.states = [[]]
        self.index = 0

    def reset(self, state: List[Annotation]) -> None:
        self.states = [deepcopy(state)]
        self.index = 0

    def current(self) -> List[Annotation]:
        return deepcopy(self.states[self.index])

    def push(self, state: List[Annotation]) -> bool:
        """Record a new snapshot after an edit.

        Snapshots after the current one (undone edits) are dropped, and only the last `limit`
        snapshots are kept.

        Args:
            state: All annotations of the image after the edit.

        Returns:
            False if nothing changed since the current snapshot (e.g. a click without a move).
        """
        if same_state(state, self.states[self.index]):
            return False

        del self.states[self.index + 1:]
        self.states.append(deepcopy(state))
        self.states = self.states[-self.limit:]
        self.index = len(self.states) - 1
        return True

    def can_undo(self) -> bool:
        return self.index > 0

    def can_redo(self) -> bool:
        return self.index < len(self.states) - 1

    def undo(self) -> Optional[List[Annotation]]:
        if not self.can_undo():
            return None
        self.index -= 1
        return self.current()

    def redo(self) -> Optional[List[Annotation]]:
        if not self.can_redo():
            return None
        self.index += 1
        return self.current()
