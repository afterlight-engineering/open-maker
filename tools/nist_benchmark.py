"""Read the June 2024 NIST PMI STEP files through the ordinary isolated reader.

Run python -m tools.nist_benchmark NIST-PMI-STEP-Files.zip in each checkout.
Add --native for a separate check of imported topology before meshing.
Tessellated geometry can give a closed mesh without usable CAD surfaces.
Compare the JSON lines by file. The volume is a mesh estimate.
The checks cover geometry only, without interpreting annotations or tolerances.
"""

import argparse
import hashlib
import io
import json
import shutil
import tempfile
import time
import zipfile
from importlib.metadata import version
from pathlib import Path

import numpy as np

from open_maker.engine import reading
from open_maker.engine.closed import is_closed
from open_maker.engine.errors import MakerError
from open_maker.words import understood

# https://www.nist.gov/system/files/documents/noindex/2024/06/19/NIST-PMI-STEP-Files.zip
DIGEST = "8fa78429e6d8d9b0d7681d223b6aa9ec98c3772185c55b1a0e3679b21c181911"


def measure(data: bytes) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        # The previous reader accepts only a path. Never use a name from the archive.
        source = Path(folder) / "case.step"
        source.write_bytes(data)
        start = time.monotonic()
        shape = reading.model(source, "step")
    faces = shape.triangles
    if faces is None or not len(faces) or len(faces) != shape.count:
        return {"error": "no usable triangles"}
    a, b, c = faces.astype(np.float64).transpose(1, 0, 2)
    volume = float(np.sum(a * np.cross(b, c)) / 6)
    span = np.ptp(faces.reshape(-1, 3).astype(np.float64), axis=0)
    if not (np.isfinite(volume) and volume > 0 and np.isfinite(span).all() and (span > 0).all()):
        return {"error": "invalid dimensions or volume"}
    result = {
        "span_mm": span.tolist(), "signed_volume_mm3": volume, "faces": len(faces),
        "mesh_sha256": hashlib.sha256(faces.tobytes()).hexdigest(),
        "ms": round(1000 * (time.monotonic() - start), 2),
    }
    if not is_closed(faces):
        result["error"] = "mesh did not pass the closed-solid check"
    return result


def native(data: bytes) -> dict:
    with reading._job(data, "step") as (root, source):
        script = shutil.copy(Path(__file__).with_name("nist_topology.py"), root / "check.py")
        reading._run_in_python([str(script), str(source)], root, reading.MODEL_SECONDS)
        try:
            result = understood(reading._left(root / "answer"))
        except ValueError:
            return {"error": "no native check result"}
    if not isinstance(result, dict) or type(result.get("native_valid")) is not bool:
        return {"error": "invalid native check result"}
    if result["native_valid"] and not all(type(result.get(key)) is int and result[key] > 0 for key in ("solids", "faces")):
        return {"error": "missing native geometry"}
    return result


def run(path: Path, *, check_native: bool = False) -> int:
    with path.open("rb") as stream:
        data = stream.read(13_976_599 + 1)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected the June 2024 NIST PMI STEP archive.")
    failed = False
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            if not name.lower().endswith((".step", ".stp")):
                continue
            try:
                sample = archive.read(name)
                result = native(sample) if check_native else measure(sample)
            except MakerError as error:
                result = {"error": error.code}
            failed |= "error" in result or (check_native and result.get("native_valid") is not True)
            print(json.dumps({"file": name, "build123d": version("build123d"), **result}, allow_nan=False), flush=True)
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--native", action="store_true", help="Check STEP topology separately from mesh closure.")
    args = parser.parse_args()
    raise SystemExit(run(args.archive, check_native=args.native))
