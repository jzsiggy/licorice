from app.services.redline import redline


def _joined(spans, op):
    return "".join(s["text"] for s in spans if s["op"] == op)


def test_redline_detects_insert_and_delete():
    old = "The Seller shall indemnify the Buyer up to a cap of $1,000,000."
    new = "The Seller shall indemnify the Buyer up to a cap of $2,500,000."
    spans = redline(old, new)

    # Reconstructing equal+delete must give the old text; equal+insert the new.
    assert "".join(s["text"] for s in spans if s["op"] in ("equal", "delete")) == old
    assert "".join(s["text"] for s in spans if s["op"] in ("equal", "insert")) == new
    assert "1,0" in _joined(spans, "delete")
    assert "2,5" in _joined(spans, "insert")


def test_redline_identical_is_all_equal():
    text = "No changes here."
    spans = redline(text, text)
    assert all(s["op"] == "equal" for s in spans)
    assert "".join(s["text"] for s in spans) == text


def test_redline_handles_empty_predecessor():
    spans = redline("", "Brand new clause.")
    assert _joined(spans, "insert") == "Brand new clause."
    assert _joined(spans, "delete") == ""
