"""Parse public benchmark directives while preserving their payload contracts."""

import json
import re


DIRECTIVE = re.compile(
    r"^[ \t]*(?P<heading>#{1,6}[ \t]+)?(?P<open>\*\*|__|\*|_|`)?"
    r"(?P<tag>FINAL(?:[ \t]+ANSWER)?|PLAN|INDEX|CALL|REVIEW)"
    r"(?P<close>\*\*|__|\*|_|`)?[ \t]*(?:(?P<colon>:)[ \t]*|(?=\r?$))",
    re.IGNORECASE | re.MULTILINE,
)
FENCE = re.compile(r"^(?P<fence>`{3,}|~{3,})[^\n]*\n")
NAMED_CALL = re.compile(r"(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)"
                        r"[ \t]*(?P<separator>\(|\r?\n)")
DECODER = json.JSONDecoder()
TOOL_FORMAT = (
    'End with exactly one directive. To run a tool, write CALL: {"name": "tool", "args": {...}}. '
    'To submit your answer, write FINAL: "your answer" or FINAL: your answer. '
    'Once submitting an answer, stop. Do not follow FINAL with a tool call.'
)


def unwrapped(payload):
    payload = payload.strip()
    if fence := FENCE.match(payload):
        closing = re.search(r"^" + re.escape(fence["fence"]) + r"[ \t]*$", payload[fence.end():], re.MULTILINE)
        if closing:
            return payload[fence.end():fence.end() + closing.start()].strip()
    # A tag itself can be inside the fence, leaving just the closing line here.
    payload = re.sub(r"(?:^|\n)(?:`{3,}|~{3,})[ \t]*$", "", payload).strip()
    if payload.startswith("`") and payload.endswith("`"):
        payload = payload[1:-1].strip()
    return payload


def directives(text, include_review=False):
    matches = [marker for marker in DIRECTIVE.finditer(text)
               if (marker["colon"] or marker["heading"])
               and (include_review or marker["tag"].upper() != "REVIEW")]
    for index, marker in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        payload = text[marker.end():end].strip()
        if marker["open"] and not marker["close"]:
            emphasis = marker["open"]
            if not payload.startswith("```"):
                payload = (payload.removeprefix(emphasis) if payload.startswith(emphasis)
                           else payload.removesuffix(emphasis))
        tag = marker["tag"].upper().split()[0]
        yield tag, unwrapped(payload)


def parse_json(payload, *, tagged=False):
    try:
        if not tagged:
            return DECODER.decode(payload)
        value, end = DECODER.raw_decode(payload)
        suffix = payload[end:].lstrip(" \t")
        # A complete tagged payload can precede an explanation on a separate line.
        return value if not suffix or suffix.startswith(("\r", "\n")) else None
    except ValueError:
        return None


def json_output(text, tag):
    blocks = list(directives(text, include_review=tag == "REVIEW"))
    if not blocks:
        return parse_json(unwrapped(text))
    found, payload = blocks[-1]
    return parse_json(payload, tagged=True) if found == tag else None


def output_index(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]", value.strip()):
        return int(value)
    return None


def call_payload(payload):
    value = parse_json(payload, tagged=True)
    if isinstance(value, dict):
        return value
    if not (named := NAMED_CALL.match(payload)):
        return None
    arguments = payload[named.end():]
    if named["separator"] == "(":
        if not arguments.endswith(")"):
            return None
        arguments = arguments[:-1]
    args = parse_json(arguments.strip())
    return {"name": named["name"], "args": args} if isinstance(args, dict) else None


def tool_output(text, *, allow_plain_final=True):
    blocks = list(directives(text))
    for tag, payload in reversed(blocks):
        if tag != "FINAL":
            continue
        decoded = parse_json(payload, tagged=True)
        if isinstance(decoded, str):
            return ("FINAL", decoded) if decoded.strip() else (None, None)
        if allow_plain_final and payload and not payload.startswith(('"', "{", "[")):
            return "FINAL", payload
        return None, None
    if blocks and blocks[-1][0] == "CALL":
        if (call := call_payload(blocks[-1][1])) is not None:
            return "CALL", call
    return None, None


def repair_tool_output(history, step):
    step["format_error"] = True
    if history and "format_repair" in history[-1]:
        return False
    history.append({"format_repair": TOOL_FORMAT + " Reformat the previous reply without changing its content.",
                    "previous_reply": step["text"][-3000:]})
    return True
