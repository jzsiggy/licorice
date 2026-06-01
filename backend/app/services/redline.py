"""In-app redline: diff two versions' extracted text into inline spans."""

from diff_match_patch import diff_match_patch

# diff_match_patch op codes
_DELETE = -1
_INSERT = 1
_EQUAL = 0

_OP_NAME = {_DELETE: "delete", _INSERT: "insert", _EQUAL: "equal"}


def redline(old_text: str, new_text: str) -> list[dict]:
    """Return an ordered list of spans describing the change from old to new.

    Each span is ``{"op": "equal"|"insert"|"delete", "text": str}``. A semantic
    cleanup pass makes the diff read naturally for humans rather than character
    by character.
    """
    dmp = diff_match_patch()
    diffs = dmp.diff_main(old_text or "", new_text or "")
    dmp.diff_cleanupSemantic(diffs)
    return [{"op": _OP_NAME[op], "text": text} for op, text in diffs]
