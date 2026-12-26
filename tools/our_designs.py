"""Pack designs of ours for our server: each program drawn, its pictures, and one list of it all, ready to be signed.

    uv run python tools/our_designs.py ~/designs ~/website/public/open-maker/designs

The first folder holds `programs/<name>.py`, `pictures/<name>.webp`, `<name>-night.webp` and `<name>-shade.webp`, and
`order.txt`: a name and its colour in each line, in the order of the start page. A program that says
`PRODUCT_LINE = True` is listed as a product line, and its tile says so. The program checks each design as it goes:
it has to be whole, stand, fit and print without supports, and its parts have to go together. Designs in several parts stand
in a list of their own, because an Open Maker that doesn't know parts can't draw them. Then sign the list, with the key of our releases:

    ssh-keygen -Y sign -f <key> -n open-maker-designs <second folder>/list.json
"""

from __future__ import annotations

import hashlib
import json
import lzma
import sys
import tempfile
from pathlib import Path

from open_maker import checks
from open_maker.engine.native import Native
from open_maker.lithophanes import Lithophanes
from open_maker.moving import slopes
from open_maker.ours import KINDS, kind_of, read_list
from open_maker.parts import look, named
from open_maker.parts.measure import measure


def main() -> int:
    source, target = Path(sys.argv[1]).expanduser(), Path(sys.argv[2]).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    engine, listed, in_parts, wrong = Native(), [], [], 0
    held = tempfile.TemporaryDirectory()
    engine.photos = Lithophanes(Path(held.name), None).grey  # type: ignore[arg-type]  # so a design may start with our sample lithophane; nothing is added to it
    try:
        for line in (source / "order.txt").read_text(encoding="utf-8").splitlines():
            name, colour = line.split()
            program = (source / "programs" / f"{name}.py").read_bytes()
            drawn = engine.draw(program.decode("utf-8"))
            for row in look.rows(drawn.parts, measure(drawn.parts)) if drawn.parts else checks.look(drawn.triangles):
                if row["status"] != "good":
                    print(f"{name}: {row['label']}. {row['says']}")
                    wrong += 1
            pictures = {kind: (source / "pictures" / f"{name}{end}.webp").read_bytes() for kind, end in (("day", ""), ("night", "-night"), ("shade", "-shade"))}
            files = {}
            for kind, content in {**pictures, "program": program, "shape": lzma.compress(drawn.stl, preset=9 | lzma.PRESET_EXTREME)}.items():
                files[kind] = hashlib.sha256(content).hexdigest()
                (target / f"{files[kind]}.{KINDS[kind]}").write_bytes(content)
            title = program.decode("utf-8").split('"""', 2)[1].strip().splitlines()[0]
            about = {"name": name, "title": title, "colour": colour, "files": files, "moves": slopes(engine, program.decode("utf-8"), drawn.schema, drawn.sizes)}
            if kind := kind_of(program.decode("utf-8")):
                about["kind"] = kind  # the page tags it: every option of it was printed and sold
            if drawn.parts:
                in_parts.append({**about, "place": len(listed) + len(in_parts), "parts": named.kept(drawn.parts)})
            else:
                listed.append(about)
            print(f"{name}: {len(drawn.triangles)} triangles")
    finally:
        engine.close()
        held.cleanup()
    text = json.dumps({"format": 1, "by": "Afterlight Engineering", "designs": listed, **({"in_parts": in_parts} if in_parts else {})}, indent=1).encode("utf-8")
    read_list(text)
    (target / "list.json").write_bytes(text)
    used = {f"{one['files'][kind]}.{KINDS[kind]}" for one in [*listed, *in_parts] for kind in KINDS} | {"list.json"}
    for file in target.iterdir():
        if file.name not in used:
            file.unlink()  # of designs that went, and the signature of the list before
    print(f"{len(listed) + len(in_parts)} designs, {sum(file.stat().st_size for file in target.iterdir()) / 1e6:.1f} MB. Now sign {target / 'list.json'}")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
