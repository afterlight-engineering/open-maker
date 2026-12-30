"""Frozen English requests. The scorer sees saved versions, never the workflow's proposed checks or decisions."""

from typing import NamedTuple

import numpy as np
from verified_cases import ARM, BRACKET, CASE, VASE

from open_maker.designs import Version
from open_maker.engine.program import params_for, validate_source
from open_maker.engine.stl import Triangle
from open_maker.parts import apart, named, rays


class LanguageCase(NamedTuple):
    name: str
    program: str
    prompt: str
    initial_bent: dict[str, float]
    expected: dict[str, float] | None  # Only the controls that should change. None means no version should be added.


CASES = [
    LanguageCase("spiral-vase-height", VASE, "Make the vase 60 mm tall.", {}, {"height": 60}),
    LanguageCase("spiral-vase-relative", VASE, "Increase the height by 1 cm.", {}, {"height": 55}),
    LanguageCase(
        "bracket-compound",
        BRACKET,
        "Widen the bracket to 55 mm and enlarge the center hole to 8 mm.",
        {},
        {"width": 55, "radius": 4},
    ),
    LanguageCase("bracket-diameter", BRACKET, "Set the hole diameter to 5 mm.", {}, {"radius": 2.5}),
    LanguageCase(
        "enclosure-protect",
        CASE,
        "Widen the enclosure to 72 mm while keeping the board mounts, port and lid gap unchanged.",
        {},
        {"width": 72},
    ),
    LanguageCase("enclosure-right", CASE, "Move the port 2 mm to the right.", {}, {"port": 5}),
    LanguageCase(
        "enclosure-compound",
        CASE,
        "Set the mounting hole spacing to 34 mm and the lid clearance to 2 mm.",
        {},
        {"pitch": 34, "gap": 2},
    ),
    LanguageCase("enclosure-left", CASE, "Shift the port left by 4 mm.", {}, {"port": -1}),
    LanguageCase("assembly-relative", ARM, "Extend the arm by 12 mm.", {"Arm": 90}, {"reach": 36}),
    LanguageCase("assembly-reach", ARM, "Set the reach to 4 cm.", {"Arm": 90}, {"reach": 40}),
    LanguageCase("spiral-vase-vague", VASE, "Make the vase a bit taller.", {}, None),
    LanguageCase("spiral-vase-no-unit", VASE, "Set the height to 65.", {}, None),
    LanguageCase("bracket-unsupported", BRACKET, "Widen the bracket to 55 mm and remove the hole.", {}, None),
    LanguageCase("bracket-range", BRACKET, "Set the hole diameter to 30 mm.", {}, None),
    LanguageCase("enclosure-direction", CASE, "Move the port 2 mm.", {}, None),
    LanguageCase("assembly-conflict", ARM, "Extend the arm by 8 mm and keep its reach unchanged.", {"Arm": 90}, None),
]


def _section(mesh: np.ndarray, axis: int, u: float, v: float, expected: list[float]) -> bool:
    """Require all crossing positions in order. Allow 0.06 mm for tessellated curves and slightly off-centre samples."""
    hits = rays.through(mesh, rays.Lines(axis, np.array([u]), np.array([v])))
    edges = np.column_stack((hits.begin, hits.end)).ravel()
    return len(edges) == len(expected) and bool(np.allclose(edges, expected, atol=0.06, rtol=0))


def _enclosure(base: np.ndarray, lid: np.ndarray, sizes: dict[str, float]) -> bool:
    half, port, pitch, gap = (sizes["width"] / 2, sizes["port"], sizes["pitch"], sizes["gap"])
    mounts = [x + edge for x in (-pitch / 2, pitch / 2) for edge in (-4, -1.5, 1.5, 4)]
    return (
        _section(base, 0, -21.37, 11.49, [-half, port - 5, port + 5, half])
        and _section(base, 0, 0.024, 5.73, [-half, 2 - half, *mounts, half - 2, half])
        and _section(lid, 0, 5.21, 21.19 + gap, [-half, half])
        and all(
            _section(base, 2, x, y, [0, 20]) and _section(lid, 2, x, y, [20 + gap, 22 + gap])
            for x, y in ((-3.29, 20.71), (14.17, -20.93))
        )
    )


def oracle(case: LanguageCase, version: Version, triangles: list[Triangle]) -> bool:
    """Score a published candidate. For refusals the driver checks that there was no append at all."""
    if case.expected is None or version.code != case.program or version.edits or version.bent != case.initial_bent:
        return False
    schema = validate_source(case.program)
    sizes = params_for(schema, None) | case.expected
    if version.sizes != sizes or version.schema != schema or not triangles:
        return False
    if case.program == VASE:
        return not version.parts and bool(np.isclose(np.ptp(np.asarray(triangles)[:, :, 2]), sizes["height"]))
    if case.program == BRACKET:
        mesh = np.asarray(triangles)
        half, radius = sizes["width"] / 2, sizes["radius"]
        return (
            not version.parts
            and _section(mesh, 0, 0.029, -0.97, [-half, -radius, radius, half])
            and _section(mesh, 1, 0.81, 0.019, [-13, -radius, radius, 13])
        )
    parts = named.of(version.posed, triangles)
    if len(parts) != 2:
        return False
    posed = apart.posed(parts, [np.asarray(p.triangles) for p in parts], apart.at_first(parts))
    meshes = {p.name: mesh for p, mesh in zip(parts, posed, strict=True)}
    if case.program == CASE:
        return set(meshes) == {"Base", "Lid"} and _enclosure(meshes["Base"], meshes["Lid"], sizes)
    if case.program == ARM and set(meshes) == {"Arm", "Foot"}:
        arm = next(p for p in parts if p.name == "Arm")
        return bool(
            arm.on == "Foot"
            and arm.bends
            and arm.bends["at"] == 90
            and np.allclose(rays.box_of(meshes["Arm"]), [[-2, 0, 3], [2, sizes["reach"], 7]], atol=1e-5)
            and np.allclose(rays.box_of(meshes["Foot"]), [[-6, -6, -2], [6, 6, 2]], atol=1e-5)
        )
    return False
