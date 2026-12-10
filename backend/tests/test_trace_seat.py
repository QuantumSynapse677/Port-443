"""M5 + M6: a leak copied from one seat's printed order points to that seat."""

import pytest

from app.modules.printing import service as printing
from app.modules.trace import index, service, synth
from tests.world import open_main_exam


@pytest.fixture(autouse=True)
def embeddings_off(monkeypatch):
    monkeypatch.setenv("GHOST_TRACE_EMBEDDINGS", "off")


def test_leak_in_seat_order_points_to_the_seat():
    open_main_exam([1], [1])
    index.reload()
    order = printing.seat_order(1, 7)[:30]
    result = service.trace_text(synth.render_text([synth.render_question(q, 1) for q in order]))
    assert result["verdict"] == "SINGLE_SOURCE" and result["hypotheses"][0]["centres"] == [1]
    assert result["seat_hint"] is not None and result["seat_hint"]["seat_no"] == 7
    assert any("seat 7" in line for line in result["evidence"])
