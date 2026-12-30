"""Local rephrasing and single-answer clarification. The caller must bind prior to the shown revision."""

import re

from . import language
from .language import Action

_FRACTION = re.compile(r'(?<!\S)(?:([0-9]{1,5}) )?([0-9]{1,2})/([0-9]{1,2}) *(?:inches|inch|in|")(?= |,|$)')
_MISSING = re.compile(rf"make {language._BODY}(?:a bit )?(taller|shorter|wider|narrower|deeper)")
_DIRECTION = {
    "taller": ("height", 1),
    "shorter": ("height", -1),
    "wider": ("width", 1),
    "narrower": ("width", -1),
    "deeper": ("depth", 1),
}
_PORT = rf"(?:move|shift) (?:the )?port (?:by )?{language._LENGTH}"


def _inches(match: re.Match[str]) -> str:
    whole, numerator, denominator = match.groups()
    top, bottom = int(numerator), int(denominator)
    if bottom not in (2, 4, 8, 16, 32, 64) or not 0 < top < bottom:
        raise ValueError("What exact length do you want? Use decimal inches or a fraction such as 3/8 inch.")
    return f"{int(whole or 0) + top / bottom:.6f} inches"


def _words(text: str) -> str:
    if not isinstance(text, str) or len(text) > 512 or not text.isascii():
        raise ValueError(language._ASK)
    words = " ".join(text.lower().split())
    words = re.sub(r"^(?:(?:could|would|can) you |i'd like you to )?(?:please )?", "", words)
    words = re.sub(r"(?:,? please)?[?.!]?$", "", words)
    words = _FRACTION.sub(_inches, words)
    return words


def _reply(prior: str, answer: str) -> Action | None:
    if answer in ("left", "right") and re.fullmatch(_PORT, prior):
        return language.extract(f"{prior} {answer}")[0]
    size = re.fullmatch(rf"(to |by )?{language._LENGTH}", answer)
    missing = _MISSING.fullmatch(prior)
    if size and missing:
        feature, direction = _DIRECTION[missing[1]]
        length = language._mm(size[2], size[3])
        if length <= 0:
            raise ValueError(f"What positive {feature} should I use?")
        if size[1] == "by ":
            return Action(feature, "by", direction * length)
        return Action(feature, "set", length, direction)
    return None


def extract(text: str, prior: str | None = None) -> tuple[Action, ...]:
    """Exact V5 input takes priority. Only an unambiguous short answer consults the previous question."""
    try:
        return language.extract(text)
    except ValueError:
        pass
    words = _words(text)
    short = words in ("left", "right") or re.fullmatch(rf"(?:to |by )?{language._LENGTH}", words)
    if prior and short and (reply := _reply(_words(prior), words)):
        return (reply,)
    if missing := _MISSING.fullmatch(words):
        feature, _ = _DIRECTION[missing[1]]
        raise ValueError(f"What final {feature} should I use? Reply with a size such as 60 mm or a change such as by 5 mm.")
    if re.fullmatch(_PORT, words):
        raise ValueError("Which way should the port move? Reply left or right.")

    words = re.sub(rf"^(?:i want|i'd like) ({language._BODY})to be ", r"make \1", words)
    words = words.replace(" without changing ", " while keeping ")
    adjust = re.fullmatch(rf"(add|take) {language._LENGTH} (to|off) ([a-z ]{{1,64}})", words)
    if adjust and (adjust[1], adjust[4]) in (("add", "to"), ("take", "off")):
        verb = "increase" if adjust[1] == "add" else "decrease"
        words = f"{verb} {adjust[5]} by {adjust[2]} {adjust[3]}"
    # Reuse the existing directional grammar only for one change with optional protections.
    percentage = re.fullmatch(r"([a-z ]+ )([0-9]{1,3}(?:\.[0-9]{1,3})?) *(?:%|percent)([a-z ,]*)", words)
    if percentage:
        actions = language.extract(f"{percentage[1]}{percentage[2]} mm{percentage[3]}")
        changes = [a for a in actions if a.mode != "keep"]
        if len(changes) != 1 or changes[0].mode != "by" or changes[0].feature == "port":
            raise ValueError("Which length should increase or decrease by that percentage?")
        return tuple(Action(a.feature, "percent", a.value) if a.mode == "by" else a for a in actions)
    return language.extract(words)
