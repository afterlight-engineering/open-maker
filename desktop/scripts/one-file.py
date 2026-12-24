"""Puts libraries that are nothing but Python into one file, `libraries.zip`, which Python imports from as it is. bring-windows.mjs
calls it:  one-file.py <the folder of the libraries> <name> <name> …"""

import py_compile
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

folder, names = Path(sys.argv[1]), sys.argv[2:]
with zipfile.ZipFile(folder / "libraries.zip", "w", zipfile.ZIP_DEFLATED) as together, tempfile.TemporaryDirectory() as held:
    compiled = Path(held, "one.pyc")
    for name in names:
        for file in sorted((folder / name).rglob("*")):
            inside = file.relative_to(folder)
            if file.suffix in (".pyd", ".dll"):
                raise SystemExit(f"{inside} can't be started out of a file like this. Leave {name} as it is.")
            if file.is_dir() or "__pycache__" in inside.parts:
                continue
            together.write(file, inside.as_posix())
            if file.suffix == ".py":  # beside it, and by what is in it: that is where Python looks in a file like this
                try:
                    py_compile.compile(str(file), str(compiled), inside.as_posix(), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                except py_compile.PyCompileError:
                    continue  # a library may bring an example that is wrong on purpose
                together.write(compiled, inside.with_suffix(".pyc").as_posix())
for name in names:
    shutil.rmtree(folder / name)
