"""Draw designs of ours in all the sizes that one can choose on our website, for the window that runs there without a server.

    uv run python tools/try_out.py ~/website/public/open-maker/designs web/try ~/website/public/open-maker/try/shapes

The first folder is what `tools/our_designs.py` has packed. The second one gets the list of what there is, and the pictures: it
belongs to the window (`npm run build:try`). The third one gets the shapes and nothing else, each named after what is in it.

A slider stops only where a shape was drawn, so nobody sees one that doesn't belong to its numbers. The shape that a design opens
with is as fine as a version. The others are as fine as those that the app shows while a slider moves: nowhere more than 0.06 mm
beside the real surface. Each has to pass what a version has to pass, and is left out when it isn't whole, doesn't stand or can't
be printed.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

from open_maker import checks
from open_maker.engine import Rough
from open_maker.engine.errors import MakerError
from open_maker.engine.geometry import binary_stl, size_mm
from open_maker.engine.native import Native
from open_maker.engine.solid import proven
from open_maker.engine.stl import Triangle
from open_maker.ours import KINDS, PICTURES, read_list
from open_maker.parts import look, named, page
from open_maker.parts.measure import measured
from open_maker.parts.proven import together
from open_maker.steps.order import placed, worked_out

# The sizes that show the most, and where their sliders stop. Every stop is as far from the next one, and one of them is where the design begins.
SHOWN: dict[str, dict[str, tuple[float, ...]]] = {
    "marble-run": {"tower": (30, 40, 50, 60, 70), "turns": (2, 2.5, 3, 3.5, 4)},
    "cactus": {"height": (90, 100, 110, 120, 130), "pot": (28, 32, 36, 40, 44)},
    "lantern": {"height": (48, 56, 64, 72, 80), "star": (5, 6, 7, 8, 9, 10)},
    "house": {"width": (50, 57, 64, 71, 78, 85), "rock": (31, 38, 45, 52, 59, 66)},
    "castle": {"castle": (36, 42, 48, 54, 60, 66), "hill": (26, 31, 36, 41, 46)},
    "clock-tower": {"width": (66, 76, 86, 96, 106), "height": (92, 102, 112, 122, 132)},
    "stepwell": {"width": (114, 120, 126, 132, 138), "height": (98, 104, 110, 116, 122)},
    "wave": {"lean": (55, 60, 65, 70, 75), "height": (65, 75, 85, 95, 105), "width": (55, 65, 75, 85, 95, 105)},
}
GRID_MM = 0.005  # each corner lies on this grid, so that it takes two bytes for each side. Finer than any printer
AT_ONCE = 4


def main() -> int:
    source, window, shapes = (Path(folder).expanduser() for folder in sys.argv[1:4])
    for folder, before in ((window, "*.webp"), (shapes, "*.bin")):
        folder.mkdir(parents=True, exist_ok=True)
        for file in folder.glob(before):
            file.unlink()
    ours = [one for one in read_list((source / "list.json").read_bytes()) if one["name"] in SHOWN]
    with ThreadPoolExecutor(AT_ONCE) as several:
        listed = list(several.map(lambda one: _drawn(one, source, window, shapes), ours))
    (window / "designs.json").write_text(json.dumps({"designs": listed}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    sizes = [file.stat().st_size for file in shapes.iterdir()]
    print(f"{len(listed)} designs, {len(sizes)} shapes, {sum(sizes) / 1e6:.1f} MB, the largest {max(sizes) / 1e3:.0f} KB")
    return 0


def _drawn(one: dict[str, Any], source: Path, window: Path, shapes: Path) -> dict[str, Any]:
    name, stops = one["name"], SHOWN[one["name"]]
    program = (source / f"{one['files']['program']}.{KINDS['program']}").read_text(encoding="utf-8")
    engine, found, about, left_out = Native(), {}, {}, []
    try:
        first = engine.draw(program)
        usual = {size: first.sizes[size] for size in stops}
        if any(value not in stops[size] for size, value in usual.items()):
            raise SystemExit(f"{name} begins with {usual}, and no slider stops there.")
        for number, values in enumerate(itertools.product(*stops.values()), 1):
            sizes = dict(zip(stops, values, strict=True))
            begins = sizes == usual
            try:
                triangles, parts = (first.triangles, first.parts) if begins else _proven(engine.rough(program, {**first.sizes, **sizes}))
                rows = look.rows(parts, measured(name, number, parts)) if parts else checks.look(triangles)
                wrong = [row["says"] for row in rows if row["status"] != "good"]
            except MakerError as exc:
                wrong = [str(exc)]
            at = " ".join(f"{value:g}" for value in values)
            if wrong:
                left_out.append(f"{name} {at}: {' '.join(wrong)}")
                if begins:
                    raise SystemExit(left_out[-1])
                continue
            mesh = named.mesh(triangles, named.kept(parts))
            found[at] = {"file": _kept(shapes, name, "bin", packed(mesh)), "size_mm": size_mm(triangles)}
            if parts:
                found[at]["parts"] = mesh["parts"]
            if parts and begins:
                how = measured(name, number, parts)
                about = {"about": page._about(name, SimpleNamespace(number=number), parts), "steps": placed(worked_out(parts, how), parts, how)}
    finally:
        engine.close()
    print(f"{name}: {len(found)} shapes", *left_out, sep="\n  ", flush=True)
    pictures = {kind: _kept(window, name, KINDS[kind], (source / f"{one['files'][kind]}.{KINDS[kind]}").read_bytes()) for kind in PICTURES}
    schema = {size: {**first.schema[size], "min": at[0], "max": at[-1], "step": at[1] - at[0]} for size, at in stops.items()}
    return {"name": name, "title": one["title"], "colour": one["colour"], "pictures": pictures, "sizes": schema, "shapes": found, **about}


def _proven(rough: Rough) -> tuple[list[Triangle], tuple[named.Part, ...]]:
    """The proof that a version needs, too: each solid is closed, and corners that belong together are one."""

    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "shape.stl")
        file.write_bytes(binary_stl(rough.triangles))
        built, parts = together(file, rough.parts) if rough.parts else (proven(file), ())
    return built.triangles, parts


def _kept(folder: Path, name: str, kind: str, content: bytes) -> str:
    """Named after its content, so a browser may keep it for ever."""

    file = f"{name}-{hashlib.sha256(content).hexdigest()[:12]}.{kind}"
    (folder / file).write_bytes(content)
    return file


def packed(mesh: dict[str, list[Any]]) -> bytes:
    """What `web/src/try/shape.ts` reads. Neighbours are alike, so of each number only the step from the one before is kept: that packs well.

    Where the corner of the design lies and how wide the grid is, as four 32-bit floats. How many corners and triangles there are, as
    two 32-bit integers. Then all x, all y and all z, and for each corner of a triangle how long ago its corner was new, or 0 for the
    next new one: 16-bit integers, first the low halves of all of them and then the high ones.
    """

    corners, triangles = np.array(mesh["vertices"], dtype=np.float64).reshape(-1, 3), np.array(mesh["indices"], dtype=np.int64)
    low = corners.min(axis=0)
    on_grid = np.rint((corners - low) / GRID_MM).astype(np.int64)
    if len(corners) > 0xFFFF or on_grid.max() > 0xFFFF:
        raise SystemExit("This shape is too large for two bytes.")
    steps = (np.diff(on_grid, axis=0, prepend=0).T.ravel() + 0x8000) % 0x10000 - 0x8000
    newest = np.maximum.accumulate(np.concatenate([[-1], triangles[:-1]])) + 1
    numbers = np.concatenate([np.where(steps < 0, -2 * steps - 1, 2 * steps), newest - triangles]).astype("<u2")
    halves = np.frombuffer(numbers.tobytes(), np.uint8).reshape(-1, 2).T
    head = np.array([*low, GRID_MM], dtype="<f4").tobytes() + np.array([len(corners), len(triangles) // 3], dtype="<u4").tobytes()
    return zlib.compress(head + halves.tobytes(), 9)


if __name__ == "__main__":
    raise SystemExit(main())
