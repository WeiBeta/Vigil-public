"""Parse a bounded pair of caller-supplied rollout records without I/O."""

import json
import math
import re
from json.decoder import scanstring
from typing import Literal, TypedDict

from .rollout_time import validate_rollout_timestamp


_MAX_LINE_BYTES = 256 * 1024
_MAX_LARGE_LINE_BYTES = 4 * 1024 * 1024
_LARGE_NON_EVENTS = ("compacted", "response_item", "turn_context")
_MAX_DEPTH = 16
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
_JSON_STRUCTURE = re.compile(r'["\\{}\[\]]')
_JSON_WS = re.compile(r"[ \t\r\n]*")
_JSON_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_NO_KEY = object()
_OBJ_KEY_OR_END = 0
_OBJ_KEY = 1
_ARR_VAL_OR_END = 2
_EXPECT_VAL = 3
_AFTER_VAL = 4
CAPACITY_CLASSIFICATION = "model_service_capacity"
_CAPACITY_VARIANT = "server_overloaded"
OUTPUT_LIMIT_CLASSIFICATION = "model_output_limit"
_OUTPUT_LIMIT_VARIANT = "max_output_tokens"
_OUTPUT_LIMIT_ERROR = {
    "message": "Incomplete response returned, reason: max_output_tokens",
    "codex_error_info": "other",
}
_HTTP_ERROR_VARIANTS = ("response_too_many_failed_attempts", "http_connection_failed")
TerminalFaultClassification = Literal[
    "model_service_429", "model_service_502", "model_service_capacity", "model_output_limit",
]
TerminalErrorVariant = Literal[
    "response_too_many_failed_attempts", "http_connection_failed", "server_overloaded", "max_output_tokens",
]
_HTTP_CLASSIFICATION: dict[int, TerminalFaultClassification] = {429: "model_service_429", 502: "model_service_502"}
_UNSUPPORTED_INTEGER = object()


class TerminalFaultObservation(TypedDict):
    classification: TerminalFaultClassification
    thread_id: str
    turn_id: str
    observed_at: str
    http_status: int | None
    error_variant: TerminalErrorVariant
    coverage: Literal["unknown"]
    ordering: Literal["unknown"]
    will_retry: None
    recovery_eligible: Literal[False]
    source_verified: Literal[False]


class RolloutTerminalResult(TypedDict):
    reason: Literal[
        "observed", "invalid_arguments", "invalid_session_json", "session_mismatch",
        "invalid_event_json", "unsupported_event", "turn_mismatch",
        "invalid_timestamp", "no_error", "unsupported_error",
    ]
    observation: TerminalFaultObservation | None


def _terminal_observation(
    classification: TerminalFaultClassification, variant: TerminalErrorVariant, status: int | None,
    thread_id: str, turn_id: str, observed_at: str,
) -> TerminalFaultObservation:
    return {
        "classification": classification, "thread_id": thread_id, "turn_id": turn_id, "observed_at": observed_at,
        "http_status": status, "error_variant": variant, "coverage": "unknown", "ordering": "unknown",
        "will_retry": None, "recovery_eligible": False, "source_verified": False,
    }


def _http_fault_classification(status: object) -> TerminalFaultClassification | None:
    return _HTTP_CLASSIFICATION.get(status) if type(status) is int else None


def _valid_terminal_error(classification: object, status: object, variant: object) -> bool:
    if classification == CAPACITY_CLASSIFICATION:
        return status is None and variant == _CAPACITY_VARIANT
    if classification == OUTPUT_LIMIT_CLASSIFICATION:
        return status is None and variant == _OUTPUT_LIMIT_VARIANT
    expected = _http_fault_classification(status)
    return expected is not None and classification == expected and variant in _HTTP_ERROR_VARIANTS


def _refault_kind(fault: TerminalFaultObservation) -> Literal["new_429_502", "new_capacity", "output_limit"]:
    if fault["classification"] == OUTPUT_LIMIT_CLASSIFICATION:
        return "output_limit"
    return "new_capacity" if fault["classification"] == CAPACITY_CLASSIFICATION else "new_429_502"


def _identifier(value: object) -> bool:
    return type(value) is str and _ID.fullmatch(value) is not None


def _cwd(value: object) -> str | None:
    if type(value) is not str or not value or any(char in value for char in "\x00\r\n"):
        return None
    return value.replace("\\", "/")


def _timestamp(value: object) -> str | None:
    return validate_rollout_timestamp(value)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError
        fields[key] = value
    return fields


def _reject_constant(_token: str) -> None:
    raise ValueError


def _finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        raise ValueError
    return value


def _bounded_integer(token: str) -> object:
    # Only three-digit HTTP codes are consumed. Keep other finite integer
    # literals unsupported without invoking process-wide big-int conversion.
    return int(token) if len(token) <= 3 else _UNSUPPORTED_INTEGER


def _check_depth(text: str) -> bool:
    """Bound container nesting before decoding JSON, excluding string contents."""
    # Two C-level scans settle the common case: nesting can never exceed the
    # number of opening delimiters, and delimiters inside strings only inflate
    # that count. Text skipped here is still decoded strictly by the caller, so
    # unbalanced or otherwise invalid records are rejected exactly as before.
    if text.count("{") + text.count("[") <= _MAX_DEPTH:
        return False
    depth = 0
    position = 0
    while True:
        match = _JSON_STRUCTURE.search(text, position)
        if match is None:
            return False
        char = match[0]
        position = match.end()
        if char == '"':
            # Jump to the real end of the string with the json module's own
            # scanner, so \" and \\uXXXX escapes cannot expose delimiters to
            # the counter. Malformed or unterminated strings raise ValueError,
            # which callers already treat as a rejected record.
            _, position = scanstring(text, position)
        elif char in "{[":
            depth += 1
            if depth > _MAX_DEPTH:
                raise ValueError
        elif char in "}]":
            depth -= 1
            if depth < 0:
                raise ValueError


def _object_line(raw: object, *, max_bytes: int = _MAX_LINE_BYTES) -> dict[str, object] | None:
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        return None
    if raw.endswith(b"\r\n"):
        body = raw[:-2]
    elif raw.endswith(b"\n"):
        body = raw[:-1]
    else:
        body = raw
    if b"\n" in body or b"\r" in body:
        return None
    try:
        text = body.decode("utf-8", "strict")
        _check_depth(text)
        value = json.loads(
            text, object_pairs_hook=_unique_fields,
            parse_constant=_reject_constant, parse_float=_finite_float,
            parse_int=_bounded_integer,
        )
    except ValueError:
        return None
    if type(value) is not dict:
        return None
    return value


def _is_deep_response_line(raw: object, *, max_bytes: int = _MAX_LINE_BYTES) -> bool:
    """Strictly validate a byte-bounded deep JSON object whose root type is response_item.

    Uses an explicit heap stack with O(n) time and O(n) space (n <= max_bytes) and
    O(1) call-stack depth without altering the global recursion limit or relaxing
    the control-path parser.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        return False
    if raw.endswith(b"\r\n"):
        body = raw[:-2]
    elif raw.endswith(b"\n"):
        body = raw[:-1]
    else:
        body = raw
    if b"\n" in body or b"\r" in body:
        return False
    if body.count(b"{") + body.count(b"[") <= _MAX_DEPTH:
        return False
    try:
        text = body.decode("utf-8", "strict")
    except ValueError:
        return False

    length = len(text)
    ws_match = _JSON_WS.match
    num_match = _JSON_NUMBER.match
    pos = ws_match(text, 0).end() if text and text[0] in " \t\r\n" else 0
    if pos >= length or text[pos] != "{":
        return False
    pos += 1
    kinds = [True]
    keys: list[object] = [_NO_KEY]
    max_depth = 1
    root_type: str | None = None
    capturing_root_type = False
    state = _OBJ_KEY_OR_END

    try:
        while True:
            if pos < length and text[pos] in " \t\r\n":
                pos = ws_match(text, pos).end()
            if state == _AFTER_VAL:
                if not kinds:
                    return pos == length and max_depth > _MAX_DEPTH and root_type == "response_item"
                if pos >= length:
                    return False
                ch = text[pos]
                if kinds[-1]:
                    if ch == ",":
                        pos += 1
                        state = _OBJ_KEY
                    elif ch == "}":
                        pos += 1
                        kinds.pop()
                        keys.pop()
                    else:
                        return False
                else:
                    if ch == ",":
                        pos += 1
                        state = _EXPECT_VAL
                    elif ch == "]":
                        pos += 1
                        kinds.pop()
                        keys.pop()
                    else:
                        return False
                continue

            if pos >= length:
                return False
            ch = text[pos]

            if state <= _OBJ_KEY:
                if ch == "}":
                    if state == _OBJ_KEY:
                        return False
                    pos += 1
                    kinds.pop()
                    keys.pop()
                    state = _AFTER_VAL
                    continue
                if ch != '"':
                    return False
                key, pos = scanstring(text, pos + 1, True)
                seen = keys[-1]
                if seen is _NO_KEY:
                    keys[-1] = key
                elif type(seen) is str:
                    if key == seen:
                        return False
                    keys[-1] = {seen, key}
                else:
                    if key in seen:
                        return False
                    seen.add(key)
                if pos < length and text[pos] in " \t\r\n":
                    pos = ws_match(text, pos).end()
                if pos >= length or text[pos] != ":":
                    return False
                pos += 1
                capturing_root_type = len(kinds) == 1 and key == "type"
                state = _EXPECT_VAL
                continue

            if ch == "]":
                if state == _EXPECT_VAL:
                    return False
                pos += 1
                kinds.pop()
                keys.pop()
                state = _AFTER_VAL
                continue

            if capturing_root_type:
                capturing_root_type = False
                if ch != '"':
                    return False
                val, pos = scanstring(text, pos + 1, True)
                if val != "response_item":
                    return False
                root_type = val
                state = _AFTER_VAL
                continue

            if ch == '"':
                _, pos = scanstring(text, pos + 1, True)
                state = _AFTER_VAL
            elif ch == "{":
                pos += 1
                kinds.append(True)
                keys.append(_NO_KEY)
                if len(kinds) > max_depth:
                    max_depth = len(kinds)
                state = _OBJ_KEY_OR_END
            elif ch == "[":
                pos += 1
                kinds.append(False)
                keys.append(None)
                if len(kinds) > max_depth:
                    max_depth = len(kinds)
                state = _ARR_VAL_OR_END
            elif ch == "t":
                if not text.startswith("true", pos):
                    return False
                pos += 4
                state = _AFTER_VAL
            elif ch == "f":
                if not text.startswith("false", pos):
                    return False
                pos += 5
                state = _AFTER_VAL
            elif ch == "n":
                if not text.startswith("null", pos):
                    return False
                pos += 4
                state = _AFTER_VAL
            elif ch == "-" or "0" <= ch <= "9":
                matched = num_match(text, pos)
                if matched is None:
                    return False
                token = matched[0]
                if ("." in token or "e" in token or "E" in token) and not math.isfinite(float(token)):
                    return False
                pos = matched.end()
                state = _AFTER_VAL
            else:
                return False
    except ValueError:
        return False


def _large_pm_host_record(row: dict, thread_id: str) -> bool:
    """Recognize wide PM tool records for coverage, without granting an origin."""
    payload = row.get("payload")
    if type(payload) is not dict or row.get("thread_id", thread_id) != thread_id:
        return False
    if row.get("type") == "response_item":
        metadata = payload.get("internal_chat_message_metadata_passthrough")
        host = row.get("metadata")
        return (
            payload.get("type") == "function_call_output"
            and payload.get("thread_id", thread_id) == thread_id
            and _identifier(payload.get("id")) and type(payload.get("output")) is str
            and payload.get("namespace") == "codex_app" and payload.get("name") == "send_message_to_thread"
            and type(metadata) is dict and _identifier(metadata.get("turn_id"))
            and type(host) is dict and host.get("client_authored") is False
        )
    if (row.get("type") != "event_msg" or payload.get("type") != "item_completed"
            or payload.get("thread_id") != thread_id or not _identifier(payload.get("turn_id"))):
        return False
    item = payload.get("item")
    # Receipt consumers also look for a known recovery client ID on completed
    # items. An item bearing that field cannot be skipped as an opaque tool row.
    if (type(item) is not dict or not _identifier(item.get("id"))
            or "client_id" in item or "clientId" in item or "content" in item):
        return False
    if item.get("type") == "FunctionCallOutput":
        return (
            item.get("namespace") == "codex_app" and item.get("name") == "send_message_to_thread"
            and type(item.get("output")) is str
        )
    args, result = item.get("arguments"), item.get("result")
    return (
        item.get("type") == "McpToolCall" and item.get("server") == "codex_app"
        and item.get("tool") == "send_message_to_thread" and item.get("environmentId") == "local"
        and item.get("pluginId") == "codex-app-tools@openai-bundled" and item.get("status") == "completed"
        and type(args) is dict and _identifier(args.get("threadId")) and type(args.get("prompt")) is str
        and type(result) is dict and type(result.get("isError")) is bool and type(result.get("content")) is list
    )


def parse_rollout_terminal(
    session_meta_line: bytes,
    event_line: bytes,
    *,
    expected_thread_id: str,
    expected_turn_id: str,
    expected_cwd: str,
) -> RolloutTerminalResult:
    """Recognize a supported terminal fault without verifying its source."""
    cwd = _cwd(expected_cwd)
    if not _identifier(expected_thread_id) or not _identifier(expected_turn_id) or cwd is None:
        return {"reason": "invalid_arguments", "observation": None}

    session = _object_line(session_meta_line)
    if session is None:
        return {"reason": "invalid_session_json", "observation": None}
    session_payload = session.get("payload")
    if (session.get("type") != "session_meta" or type(session_payload) is not dict
            or session_payload.get("id") != expected_thread_id
            or _cwd(session_payload.get("cwd")) != cwd):
        return {"reason": "session_mismatch", "observation": None}

    event = _object_line(event_line)
    if event is None:
        return {"reason": "invalid_event_json", "observation": None}
    payload = event.get("payload")
    if (event.get("type") != "event_msg" or type(payload) is not dict
            or payload.get("type") != "task_complete"):
        return {"reason": "unsupported_event", "observation": None}
    if payload.get("turn_id") != expected_turn_id:
        return {"reason": "turn_mismatch", "observation": None}
    observed_at = _timestamp(event.get("timestamp"))
    if observed_at is None:
        return {"reason": "invalid_timestamp", "observation": None}

    error = payload.get("error")
    if error is None:
        return {"reason": "no_error", "observation": None}
    info = error.get("codex_error_info") if type(error) is dict else None
    if error == _OUTPUT_LIMIT_ERROR:
        if (event.get("thread_id", expected_thread_id) != expected_thread_id
                or payload.get("thread_id", expected_thread_id) != expected_thread_id):
            return {"reason": "session_mismatch", "observation": None}
        error_variant, status, classification = _OUTPUT_LIMIT_VARIANT, None, OUTPUT_LIMIT_CLASSIFICATION
    elif info == _CAPACITY_VARIANT:
        # The host writes a string variant at task_complete with no HTTP code. A non-null HTTP
        # status beside it contradicts the variant, so only these two observed keys are read.
        if any(error.get(key) is not None for key in ("http_status_code", "http_status")):
            return {"reason": "unsupported_error", "observation": None}
        error_variant, status, classification = _CAPACITY_VARIANT, None, CAPACITY_CLASSIFICATION
    elif type(info) is dict and len(info) == 1:
        error_variant, details = next(iter(info.items()))
        status = details.get("http_status_code") if type(details) is dict else None
        classification = _http_fault_classification(status)
        if classification is None or error_variant not in _HTTP_ERROR_VARIANTS:
            return {"reason": "unsupported_error", "observation": None}
    else:
        return {"reason": "unsupported_error", "observation": None}

    return {
        "reason": "observed",
        "observation": _terminal_observation(
            classification, error_variant, status, expected_thread_id, expected_turn_id, observed_at,
        ),
    }
