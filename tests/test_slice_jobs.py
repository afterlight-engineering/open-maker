"""A set of plates enters and leaves the slice history together."""

import pytest

from open_maker.engine.errors import MakerError
from open_maker.printing import jobs


def plate(job: str) -> jobs.Artifact:
    return jobs.Artifact(job, b"ab", {"job": job, "supports": False}, {}, "state")


def test_a_batch_too_large_to_retain_leaves_the_last_review_intact(monkeypatch: pytest.MonkeyPatch) -> None:
    history = jobs.Artifacts()
    monkeypatch.setattr(jobs, "MAX_RETAINED", 3)
    history.publish(plate("first"))
    with pytest.raises(MakerError, match="256 MiB"):
        history.publish(jobs.Review([plate("left"), plate("right")], "set.zip"))
    assert history.reviewed("first").data == b"ab"
    for job in ("left", "right"):
        with pytest.raises(MakerError, match="expired"):
            history.reviewed(job)


def test_reviewing_a_cached_plate_refreshes_the_whole_set(monkeypatch: pytest.MonkeyPatch) -> None:
    history = jobs.Artifacts()
    monkeypatch.setattr(jobs, "MAX_RETAINED", 6)
    batch = history.publish(jobs.Review([plate("left"), plate("right")], "set.zip"))["batch"]
    history.publish(plate("older"))
    cached = history.lookup("right", False)
    assert cached and history.publish(cached) == cached.result
    history.publish(plate("newer"))
    assert history.batch(batch).filename == "set.zip"
    with pytest.raises(MakerError, match="expired"):
        history.reviewed("older")
    history.publish(plate("last"))
    with pytest.raises(MakerError, match="expired"):
        history.batch(batch)
    for job in ("left", "right"):
        with pytest.raises(MakerError, match="expired"):
            history.reviewed(job)
