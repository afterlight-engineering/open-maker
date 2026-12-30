"""The optional local command uses a normal turn's events and never escalates to a model."""

import re
from collections.abc import Callable
from dataclasses import replace

from ..engine.errors import MakerError
from ..parts import named
from ..turn import Turn, describe, may_run
from . import dialogue, features, planning, reuse, search
from .edit import Revision, _results, capture, edit, evaluate
from .intent import Request, parse, previous


def _prior(turn: Turn, shown: int) -> str | None:
    """Only the most recent locally authored question on this exact design revision."""
    talk = turn.designs.talk(turn.design)
    if len(talk) < 2:
        return None
    prompt, answer = talk[-2:]
    questions = answer.get("questions")
    text = prompt.get("text")
    if (
        prompt.get("who") == "you"
        and isinstance(text, str)
        and text.startswith("/verify ")
        and answer.get("who") == "ai"
        and answer.get("ai") == "local"
        and not answer.get("trouble")
        and not answer.get("versions")
        and isinstance(questions, list)
        and len(questions) == 1
        and isinstance(questions[0], dict)
        and questions[0].get("why") == f"Version {shown}. Send a new /verify command to stay local."
        and turn.designs.is_ours(turn.design)
    ):
        return text.removeprefix("/verify ").strip()
    return None


def _request(turn: Turn, base: Revision, message: str) -> Request:
    match = re.fullmatch(r"/verify (\w+) from ([1-9]\d{0,7}) ([xyz])", message)
    if not match:
        exact = parse(message, base.before)
        if not exact.unresolved:
            return exact
        try:
            text = message.removeprefix("/verify").strip()
            mesh = turn.designs.triangles(turn.design, base.before)
            if measured := search.plan(text, base.before, mesh):
                return measured
            if derived := reuse.plan(text, turn, base, mesh) or features.plan(text, base.before, mesh):
                program, request = derived
                return replace(request, program=program if program != base.before.code else None)
            actions = dialogue.extract(text, _prior(turn, base.before.number))
            return planning.plan(base.before, mesh, actions)
        except MakerError:
            raise
        except ValueError as exc:
            return Request({}, [], unresolved=(str(exc),))
    name, number, axis = match.groups()
    old = may_run(turn.designs.version(turn.design, int(number)))
    if (
        old.code != base.before.code
        or name not in old.sizes
        or name not in base.before.sizes
        or old.schema.get(name, {}).get("kind", "length") != "length"
        or getattr(old, "damaged_parts", False)
    ):
        raise MakerError(422, "history", "Choose a length from a saved version of this same program.")
    triangles = turn.designs.triangles(turn.design, old)
    parts = named.of(old.posed, triangles)
    metric = "size_" + axis
    value = _results([{"metric": metric, "min": 0}], [] if old.parts and not parts else triangles, parts)[0]["measured"]
    return Request(
        {name: old.sizes[name]}, [{"metric": metric, "min": value, "max": value}], source=f"user from version {number}"
    )


def prepare(turn: Turn, shown: object) -> Callable[[], None]:
    """Bind before scheduling the worker. Never switch to an older version on a stale UI request."""
    base = capture(turn)
    if type(shown) is not int or base.before.number != shown:
        raise MakerError(409, "stale", "Refresh the design and choose the shown version.")

    def run() -> None:
        try:
            prefix = re.match(r"/verify\s+(?i:preview)(?:\s+|$)", turn.message)
            message = "/verify " + turn.message[prefix.end() :] if prefix else turn.message
            request = _request(turn, base, message)
        except MakerError as exc:
            turn.text(str(exc))
            return
        if request.unresolved:
            if prefix:
                turn.text("Preview only. " + " ".join(request.unresolved) + " Send the full /verify preview request again.")
                return
            turn.use(
                "ask",
                {
                    "questions": [
                        {"question": question, "why": f"Version {shown}. Send a new /verify command to stay local."}
                        for question in request.unresolved
                    ]
                },
            )
            return
        turn.line("Checking the final drawing", "now")
        try:
            if prefix:
                result = evaluate(turn, base, request)
                measured = result.record["measured"]
                changes = ", ".join(f"{key} {result.drawn.sizes[key]:g} mm" for key in request.sizes)
                observations = []
                for row in measured:
                    if row["metric"].startswith("size_") or row["metric"] == "clear_diameter_z":
                        label = "vertical clearance" if row["metric"] == "clear_diameter_z" else row["metric"][-1].upper()
                        part = row.get("part", "")
                        observations.append(f"{part} {label} {row['measured']:.8g} mm".strip())
                detail = "Measured " + ", ".join(observations) + ". " if observations else ""
                turn.line("Preview checked", "done")
                turn.text(
                    f"Preview checked, not saved. Proposed sliders are {changes}. "
                    f"{detail}Passed {len(measured)} mesh {'check' if len(measured) == 1 else 'checks'}. "
                    "Send the command without preview to rebuild and save."
                )
                return
            saved = edit(turn, base, request)
        except MakerError as exc:
            detail = " ".join(f"{key} {value}" for key, value in (exc.fields or {}).items())
            turn.line("Kept the current version", "failed")
            turn.text(f"{exc} {detail}".strip())
            return
        turn.made.append(saved.number)
        turn.tell("version", design=turn.design.describe(), version=describe(turn.designs, turn.design, saved))
        turn.line(f"Saved version {saved.number}", "done")
        if request.operations:
            labels = {"bore": "bore diameter", "port": "port X", "pitch": "mount spacing", "gap": "lid gap"}
            changes = ", ".join(
                f"{labels.get(op['feature'], op['feature'])} {op['target_mm']:g} mm"
                for op in request.operations
                if op["mode"] != "keep"
            )
            turn.text(f"Updated {changes}. The sampled mesh checks passed.")
            return
        name = next(iter(request.sizes))
        record = previous(turn.design, saved)
        if record:
            if trials := record["requested"].get("volume_trials"):
                volume = min(t["volume_mm3"] for t in trials)
                turn.text(f"Width {saved.sizes[name]:g} mm used the least material among {len(trials)} trials ({volume:g} mm³).")
                return
            result = record["measured"][0]
            label = "Clear vertical diameter" if result["metric"] == "clear_diameter_z" else result["metric"][-1].upper()
            turn.text(f"{label} measured {result['measured']:.8g} mm. Set {name} to {saved.sizes[name]:g} mm.")

    return run
