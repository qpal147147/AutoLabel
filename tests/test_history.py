from core.history import History, same_state
from core.shapes import Annotation

A = [Annotation.from_box(0, 0, 10, 10, "dog")]
B = A + [Annotation([[(20, 20), (40, 20), (30, 40)]], "cat")]
C = [Annotation.from_box(5, 5, 10, 10, "dog")]


def test_undo_and_redo():
    history = History()
    history.reset([])
    assert history.push(A) and history.push(B)

    assert same_state(history.undo(), A)
    assert same_state(history.undo(), [])
    assert history.undo() is None
    assert same_state(history.redo(), A)
    assert same_state(history.redo(), B)
    assert history.redo() is None


def test_new_edit_drops_undone_steps():
    history = History()
    history.push(A)
    history.push(B)
    history.undo()
    history.push(C)
    assert not history.can_redo()
    assert same_state(history.undo(), A)


def test_no_change_is_not_recorded():
    history = History()
    history.push(A)
    nearly_a = [Annotation.from_box(0, 0, 10.0000001, 10, "dog")]     # float noise from scaling
    assert not history.push(nearly_a)
    assert not history.push([Annotation.from_box(0, 0, 10, 10, "dog")])
    assert history.push([Annotation.from_box(0, 0, 10, 10, "cat")])     # class change counts


def test_limit_keeps_the_latest_steps():
    history = History(limit=3)
    for x in range(1, 6):
        history.push([Annotation.from_box(0, 0, x, x, "dog")])
    assert history.undo() is not None and history.undo() is not None
    assert history.undo() is None
