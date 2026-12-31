"""The STEP reader always runs in its box, including on benchmark files."""

import hashlib
import zipfile
from contextlib import nullcontext
from pathlib import Path

import nist_benchmark as bench
import numpy as np
import pytest
from conftest import TRAY, draws

from open_maker.engine import reading
from open_maker.engine.native import Native


def test_rejects_other_archives_before_unpacking(tmp_path: Path) -> None:
    path = tmp_path / "test.zip"
    path.write_bytes(b"a different file")
    with pytest.raises(ValueError, match="NIST"):
        bench.run(path)


def test_missing_and_flat_meshes_do_not_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    shape = reading.Shape([], [], 1, None, "")
    monkeypatch.setattr(reading, "model", lambda data, kind: shape)
    assert "error" in bench.measure(b"")
    shape = shape._replace(triangles=np.zeros((1, 3, 3)))
    assert "error" in bench.measure(b"")


def test_reports_geometry_in_mm(monkeypatch: pytest.MonkeyPatch) -> None:
    origin, x, y, z = (0, 0, 0), (2, 0, 0), (0, 3, 0), (0, 0, 4)
    faces = np.array([(origin, y, x), (origin, x, z), (origin, z, y), (x, y, z)], dtype=np.float32)
    monkeypatch.setattr(reading, "model", lambda data, kind: reading.Shape([], [], 4, faces, ""))
    report = bench.measure(b"")
    assert report["span_mm"] == [2, 3, 4]
    assert report["signed_volume_mm3"] == 4
    assert report["faces"] == 4 and "error" not in report
    # The sloped face alone still has the same spans and signed volume.
    monkeypatch.setattr(reading, "model", lambda data, kind: reading.Shape([], [], 1, faces[-1:], ""))
    assert "closed" in bench.measure(b"")["error"]


@draws
def test_native_solid_is_checked_in_the_reader(engine: Native) -> None:
    result = bench.native(engine.step(TRAY, {}, "Tray"))
    assert result["native_valid"] is True
    assert result["solids"] == 1 and result["faces"] == 6
    assert result["triangulated_only"] == 0 and result["issues"] == {}


@pytest.mark.parametrize("answer", [b'{"native_valid":false,"solids":1,"faces":10}', b'{"native_valid":true}', b"{}", b""])
def test_failed_or_missing_native_checks_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: bytes,
) -> None:
    path = tmp_path / "case.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("case.stp", b"example")
    monkeypatch.setattr(bench, "DIGEST", hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(reading, "_job", lambda *_: nullcontext((tmp_path, path)))
    monkeypatch.setattr(reading, "_run_in_python", lambda *_: (tmp_path / "answer").write_bytes(answer))
    assert bench.run(path, check_native=True) == 1
