"""Local slice requests from a connected agent. Only the window can read the output files."""

from __future__ import annotations

import json
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .engine.errors import MakerError
from .printing import agent
from .turn import Answer

if TYPE_CHECKING:
    from collections.abc import Callable

    from .server import Maker

NAMES = ("plan_slice", "slice", "slice_status")
GUIDE = "open-maker://how-to-slice"
PLAN_SECONDS = 600


def handles(name: Any, args: dict[str, Any]) -> bool:
    return name in NAMES or (name == "open_window" and "review" in args)


def invalid() -> MakerError:
    return MakerError(422, "slice_settings", "Check the slice arguments.")


def expired() -> MakerError:
    return MakerError(404, "unknown_slice", "This request expired.")


def problem(code: str) -> dict[str, str]:
    # Errors from native programs or the local bridge can contain paths or command lines.
    messages = {
        "slicer_busy": "Wait for the slicer to finish.",
        "busy": "A design change is in progress. Wait for it to finish.",
        "stopped": "The agent stopped. No further action was taken.",
        "unknown_slice": "The slice is no longer available in this session. Do not retry automatically.",
        "update_required": "Update and restart Open Maker before asking it to slice.",
        "unconfirmed": "Open Maker did not confirm the action. Check the existing request before trying again.",
        "slice_settings": "Check the arguments and choose one plate or all plates when submitting.",
        "slicer_printer": "Choose a filament printer in Open Maker.",
        "choose_slicer": "Install OrcaSlicer or Bambu Studio and check Prepare.",
        "design_changed": "Save the design and plan the slice again.",
        "printer_changed": "Check the selected printer and plan the slice again.",
        "slicing_changed": "The design or setup changed. Check Prepare and plan again.",
        "slice_unreadable": "The slicer did not return usable estimates. Check the setup in Prepare.",
        "too_large": "The design does not fit on this bed with these settings.",
        "excluded_area": "The layout crosses an excluded area. Adjust the layout in Prepare.",
        "mixed_filaments": "These parts need different filaments. Review them in Prepare.",
    }
    return {"code": code, "message": messages.get(code, "Check the design and slicer in Prepare before trying again.")}


def failed(code: str) -> Answer:
    return Answer(json.dumps(problem(code)), failed=True)


def _identifier(value: Any) -> str:
    if not isinstance(value, str) or not value or len(value) > 128:
        raise invalid()
    return value


def validate(name: str, args: dict[str, Any]) -> None:
    if name == "plan_slice":
        _identifier(args.get("design"))
        agent.validate(args)
    elif name == "slice":
        _identifier(args.get("plan"))
        if args.keys() == {"plan", "plate"} and type(args["plate"]) is int and args["plate"] > 0:
            return
        if args.keys() != {"plan", "all_plates"} or args["all_plates"] is not True:
            raise invalid()
    elif name == "slice_status":
        if args.keys() != {"ticket"}:
            raise invalid()
        _identifier(args["ticket"])
    elif name == "open_window":
        if args.keys() != {"design", "review"}:
            raise invalid()
        _identifier(args["review"])
        _identifier(args["design"])


@dataclass
class Plan:
    caller: str
    design: str
    snapshot: dict[str, Any]
    guard: Callable[[], None]
    until: float = field(default_factory=lambda: time.monotonic() + PLAN_SECONDS)
    selection: dict[str, Any] = field(default_factory=dict)
    ticket: str = ""
    native_ticket: str = ""
    review: str = ""


class SliceCalls:
    """An opaque plan can admit at most one job. The native queue owns its lifetime and bytes."""

    def __init__(self, maker: Maker) -> None:
        self.maker = maker
        self.instance = secrets.token_urlsafe(16)
        self._lock = threading.Lock()
        self._plans: OrderedDict[str, Plan] = OrderedDict()
        self._jobs: OrderedDict[str, Plan] = OrderedDict()

    def _key(self) -> str:
        return self.instance + "." + secrets.token_urlsafe(24)

    def plan(self, caller: str, args: dict[str, Any], guard: Callable[[], None]) -> dict[str, Any]:
        guard()
        reply = self.maker.slicing.agent_plan(args)
        guard()
        snapshot = reply.pop("_snapshot", None)
        if reply["state"] == "ready":
            if not snapshot:
                raise invalid()
            with self._lock:
                key = self._key()
                self._plans[key] = Plan(caller, args["design"], snapshot, guard)
                if len(self._plans) > 32:
                    self._plans.popitem(last=False)
                reply["plan"] = key
        return reply

    def submit(self, caller: str, given: dict[str, Any]) -> dict[str, str]:
        key = given["plan"]
        selection = {k: v for k, v in given.items() if k != "plan"}
        with self._lock:
            item = self._plans.get(key) or self._jobs.get(key)
            if not item or item.caller != caller:
                raise expired()
            if item.ticket:
                if item.selection != selection:
                    raise invalid()
                return {"ticket": item.ticket}
            if time.monotonic() >= item.until:
                raise expired()
            if selection.get("plate", 1) > len(item.snapshot["plates"]):
                raise invalid()
            item.guard()
            task = self.maker.slicing.agent_slice(item.snapshot, selection, item.guard)
            item.selection, item.native_ticket = selection, task["ticket"]
            item.ticket = self._key()
            self._jobs[key] = self._plans.pop(key)
            if len(self._jobs) > 32:
                self._jobs.popitem(last=False)
            return {"ticket": item.ticket}

    def status(self, caller: str, ticket: str) -> dict[str, Any]:
        with self._lock:
            item = next((p for p in self._jobs.values() if p.ticket == ticket), None)
        if not item or item.caller != caller:
            raise expired()
        status = self.maker.slicing.status(item.native_ticket)
        if status["state"] == "failed":
            error = status["error"]
            return {"state": "failed", "error": {**problem(error["code"]), **{k: error[k] for k in ("plate", "plates") if type(error.get(k)) is int}}}
        if status["state"] != "done":
            return {k: status[k] for k in ("state", "plate", "plates") if k in status}
        result = status["result"]
        rows = result.get("files", [result])
        summaries = []
        for row in rows:
            summary = {key: row[key] for key in ("plate", "layers", "seconds", "grams", "supports", "brim")}
            # Only share the local check's numeric settings and issue codes, never file contents.
            report = row.get("readback")
            warnings = list(row["warnings"])
            if report:
                summary["readback"] = {key: report[key] for key in ("status", "issues", "settings")}
                if report["status"] == "mismatch":
                    warnings.insert(0, "G-code differs from the requested settings. Check this plate in Preview.")
                elif report["status"] == "incomplete":
                    warnings.insert(0, "Some G-code settings could not be verified. Check this plate in Preview.")
            summary.update(warnings=warnings[:12], warnings_omitted=max(0, len(warnings) - 12))
            if "profile" in row:
                profile = dict(row["profile"])
                if "nozzle" in profile:
                    profile["nozzle"] = float(profile["nozzle"])
                if "plate" in profile:
                    profile["plate_type"] = profile.pop("plate")
                summary["profile"] = profile
            summaries.append(summary)

        def read() -> dict[str, Any]:
            return self.maker.slicing.agent_review(item.snapshot, result)

        with self._lock:
            if not item.review:
                item.review = self.instance + "." + self.maker.outside.offer(item.design, read)
        first = rows[0]
        return {"state": "done", "design": item.design, "number": first["number"], "review": item.review,
                "printer": first["printer"], "slicer": first["slicer"], "engine_version": first["version"],
                "material": first["material"], "use": first["use"], "plates": summaries,
                "seconds": sum(row["seconds"] for row in rows), "grams": round(sum(row["grams"] for row in rows), 3)}

    def review(self, caller: str, given: dict[str, Any]) -> str:
        with self._lock:
            item = next((p for p in self._jobs.values() if p.review == given["review"] and p.caller == caller), None)
        if not item or item.design != given["design"]:
            raise expired()
        item.guard()
        key = given["review"].split(".", 1)[1]
        self.maker.outside.review({"design": item.design, "review": key})
        return key
