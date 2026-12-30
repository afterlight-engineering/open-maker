"""The window should display the exact set of slices another agent prepared."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import Ask

from open_maker.engine.errors import MakerError
from open_maker.outside import Outside
from open_maker.server import Maker


def test_only_one_window_can_claim_a_review_and_it_must_answer_for_that_request() -> None:
    outside = Outside()
    with ThreadPoolExecutor(3) as pool:
        went = pool.submit(outside.show, "tray", "Tray", "Codex", 2, review="ready")
        wish = outside.hear({"after": 0})["wish"]
        number = wish["number"]
        assert wish["review"] == "ready"
        outside.hear({"number": number, "went": True})
        assert not went.done()
        assert not outside.hear({"claim": True})["claimed"]
        replies = pool.map(outside.hear, [{"claim": number}] * 2)
        assert sorted(row["claimed"] for row in replies) == [False, True]
        outside.hear({"number": number - 1, "went": True})
        assert not went.done()
        outside.hear({"number": number, "went": False})
        assert went.result() is False
        assert not outside.hear({"claim": number})["claimed"]
        assert outside.show("tray", "Tray", "Codex", 0, review="other") is None
        assert not outside.hear({"claim": number + 1})["claimed"]


@pytest.mark.parametrize("batch", [True, False])
def test_only_offered_plates_are_visible_and_rechecked(maker: Maker, ask: Ask, monkeypatch: pytest.MonkeyPatch, batch: bool) -> None:
    first = {"plate": 1, "job": "one"}
    second = {"plate": 2, "job": "two", "saved": "previous", "retained": [1, 2]}
    expired = False

    def read() -> dict:
        if expired:
            raise MakerError(404, "unknown_slice", "Expired.")
        return {"setup": {"design": "tray", "number": 7, "nozzle": 0.4, "stamp": "private"},
                "arrangement": {"size": [256, 256, 256]}, "plates": [{"plate": 1}, {"plate": 2}],
                "result": {"batch": "both", "filename": "both.3mf", "files": [first, second]} if batch else second}

    path = "/api/printing/review"
    query = {"design": "tray", "review": maker.outside.offer("tray", read)}
    status, response = ask(path, query)
    assert status == 200
    data = response["data"]
    assert data["number"] == 7 and data["nozzle"] == 0.4 and "private" not in str(data)
    assert [row["plate"] for row in data["files"]] == ([1, 2] if batch else [2])
    row = data["files"][-1]
    assert "retained" not in row and "saved" not in row and row["job"] == "two"
    assert row.get("bundle") == ({"id": "both", "filename": "both.3mf"} if batch else None)
    assert ask(path, {**query, "design": "other"})[0] == 404
    assert ask(path, {**query, "review": []})[0] == 404
    with monkeypatch.context() as host:
        host.setenv("OPEN_MAKER_HOSTED", "1")
        assert ask(path, query)[0] == 404
    expired = True
    assert ask(path, query)[0] == 404
