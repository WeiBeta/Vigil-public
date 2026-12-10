"""Offline parser contract tests using invented IDs and text."""

import json
import sys
import unittest

from vigil.rollout_terminal import parse_rollout_terminal


TARGET = {
    "expected_thread_id": "fixture-thread",
    "expected_turn_id": "fixture-turn_a",
    "expected_cwd": "C:/Fixture/Workspace",
}
STAMP = "2001-01-02T03:04:05.123456Z"
SENTINEL = "private-fixture-text 429 Too Many Requests / 502 Bad Gateway"
VARIANT = "response_too_many_failed_attempts"
CONNECTION_FAILED = "http_connection_failed"
OMIT = object()


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


def session(**overrides):
    return {"type": "session_meta", "payload": {
        "id": "fixture-thread", "cwd": "C:\\Fixture\\Workspace", **overrides,
    }}


def failure(code=429, variant=VARIANT):
    return {"message": SENTINEL, "codex_error_info": {variant: {"http_status_code": code}}}


def terminal(error=OMIT, **overrides):
    payload = {"type": "task_complete", "turn_id": "fixture-turn_a", "last_agent_message": SENTINEL}
    if error is not OMIT:
        payload["error"] = error
    return {"type": "event_msg", "timestamp": STAMP, "payload": payload | overrides}


class RolloutTerminalTests(unittest.TestCase):
    def parse(self, event, *, meta=None, **overrides):
        return parse_rollout_terminal(
            encode(session() if meta is None else meta), encode(event), **(TARGET | overrides)
        )

    def assert_unknown(self, result, reason):
        self.assertEqual(result, {"reason": reason, "observation": None})

    def test_historical_429_shape_with_redacted_fixture(self):
        result = self.parse(terminal(failure(429)))
        self.assertEqual(result, {
            "reason": "observed",
            "observation": {
                "classification": "model_service_429", "thread_id": "fixture-thread",
                "turn_id": "fixture-turn_a", "observed_at": STAMP, "http_status": 429,
                "error_variant": VARIANT, "coverage": "unknown", "ordering": "unknown",
                "will_retry": None, "recovery_eligible": False, "source_verified": False,
            },
        })

    def test_output_limit_belongs_to_the_failed_turn_only(self):
        message = "Incomplete response returned, reason: max_output_tokens"
        error = {"message": message, "codex_error_info": "other"}
        event = terminal(error, root_turn_id="fixture-root", last_agent_message=None)
        observation = self.parse(event)["observation"]
        self.assertEqual(observation["classification"], "model_output_limit")
        self.assertEqual(observation["turn_id"], TARGET["expected_turn_id"])
        self.assertFalse(observation["recovery_eligible"])
        self.assert_unknown(self.parse(event, expected_turn_id="fixture-root"), "turn_mismatch")
        self.assertIsNone(self.parse(terminal(last_agent_message=message))["observation"])
        self.assertIsNone(self.parse(terminal(error | {"message": message + "."}))["observation"])

    def test_both_structured_variants_and_codes_ignore_prose(self):
        for variant in (VARIANT, CONNECTION_FAILED):
            for code, misleading_code in ((429, 502), (502, 429)):
                with self.subTest(variant=variant, code=code):
                    value = terminal(failure(code, variant))
                    value["payload"]["error"]["message"] = f"unexpected status {misleading_code}: " + SENTINEL
                    result = self.parse(value)
                    self.assertEqual(result["reason"], "observed")
                    fault = result["observation"]
                    self.assertEqual((fault["http_status"], fault["classification"], fault["error_variant"]),
                                     (code, f"model_service_{code}", variant))
                    self.assertNotIn(SENTINEL, repr(result))
                    self.assertIs(fault["recovery_eligible"], False)
                    self.assertIs(fault["source_verified"], False)

    def test_session_identity_allows_only_slash_direction(self):
        event = terminal(failure())
        for meta in (
            session(id="fixture-thread-other"),
            session(id=None),
            session(cwd="C:/Fixture/workspace"),
            session(cwd="C:/Fixture/Workspace/child"),
            session(cwd="C:/Fixture/Workspace/"),
            session(cwd="C:/Fixture/./Workspace"),
            session(cwd="C:/Fixture//Workspace"),
            session(cwd=True),
            {"type": "other", "payload": session()["payload"]},
            {"type": "session_meta", "payload": []},
        ):
            with self.subTest(meta=meta):
                self.assert_unknown(self.parse(event, meta=meta), "session_mismatch")
        for field in ("expected_thread_id", "expected_turn_id"):
            for bad_id in ("", "x" * 81, "_prefix", "x/y", "xé", True, None):
                with self.subTest(field=field, bad_id=bad_id):
                    self.assert_unknown(self.parse(event, **{field: bad_id}), "invalid_arguments")
        self.assert_unknown(self.parse(event, expected_cwd=True), "invalid_arguments")

    def test_wrong_turn_and_non_native_payloads_cannot_observe(self):
        self.assert_unknown(self.parse(terminal(failure(), turn_id="fixture-turn_b")), "turn_mismatch")
        self.assert_unknown(self.parse(terminal(failure(), turn_id=True)), "turn_mismatch")
        for outer, inner in (("response_item", "task_complete"), ("event_msg", "agent_message"),
                             ("event_msg", "user_message"), ("event_msg", "tool_call_output"),
                             ("event_msg", "task_started")):
            with self.subTest(outer=outer, inner=inner):
                self.assert_unknown(self.parse(terminal(failure(), type=inner) | {"type": outer}),
                                    "unsupported_event")
        self.assert_unknown(self.parse(terminal() | {"payload": True}), "unsupported_event")

    def test_unknown_or_non_integer_error_shape_cannot_observe(self):
        for error in (
            SENTINEL, {"message": SENTINEL}, {},
            {"codex_error_info": {VARIANT: {}}},
            {"codex_error_info": {VARIANT: []}},
            {"codex_error_info": {VARIANT: {"http_status_code": 429}, "other": None}},
            {"codex_error_info": {VARIANT: {"http_status_code": 429}, CONNECTION_FAILED: {"http_status_code": 502}}},
            {"codex_error_info": {"unknown_variant": {"http_status_code": 429}}},
            {"codex_error_info": {CONNECTION_FAILED: None}},
            {"codex_error_info": {CONNECTION_FAILED: {"httpStatusCode": 502}}},
            {"codex_error_info": {CONNECTION_FAILED: {}}},
            *(failure(code, variant) for variant in (VARIANT, CONNECTION_FAILED)
              for code in (True, 429.0, 502.0, "502", None, 503)),
        ):
            with self.subTest(error_type=type(error)):
                self.assert_unknown(self.parse(terminal(error)), "unsupported_error")

    def test_no_error_and_later_turn_do_not_claim_recovery(self):
        prior_event = terminal(failure())
        prior = self.parse(prior_event)
        self.assertEqual(prior["reason"], "observed")
        for later_error in (None, OMIT):
            later = terminal(later_error, turn_id="fixture-turn_b")
            self.assert_unknown(self.parse(later), "turn_mismatch")
            self.assert_unknown(self.parse(later, expected_turn_id="fixture-turn_b"), "no_error")
            self.assertEqual(self.parse(prior_event), prior)

    def test_long_finite_integers_do_not_depend_on_global_conversion_limit(self):
        original_limit = sys.get_int_max_str_digits()
        meta = encode(session())
        event = encode(terminal(failure()))
        expected = parse_rollout_terminal(meta, event, **TARGET)
        marker = b'"large-integer-placeholder"'
        for sign in (b"", b"-"):
            number = sign + b"9" * 4301
            with self.subTest(negative=bool(sign)):
                large_meta = encode(session(unused="large-integer-placeholder")).replace(marker, number)
                large_event = encode(terminal(failure()) | {"unused": "large-integer-placeholder"}).replace(marker, number)
                self.assertEqual(parse_rollout_terminal(large_meta, event, **TARGET), expected)
                self.assertEqual(parse_rollout_terminal(meta, large_event, **TARGET), expected)
                large_status = encode(terminal(failure("large-integer-placeholder"))).replace(marker, number)
                self.assert_unknown(parse_rollout_terminal(meta, large_status, **TARGET), "unsupported_error")
        self.assertEqual(sys.get_int_max_str_digits(), original_limit)

    def test_timestamp_is_required_and_valid_utc(self):
        valid = terminal(failure())
        without = {key: value for key, value in valid.items() if key != "timestamp"}
        self.assert_unknown(self.parse(without), "invalid_timestamp")
        for value in (
            None, 978404645, "2001-02-29T03:04:05Z", "2000-02-31T03:04:05Z",
            "2001-01-02T03:04:60Z", "2001-01-02T24:00:00Z", "2001-01-02T03:04:05+00:00",
            "2001-01-02T03:04:05+08:00", "2001-01-02T03:04:05.Z",
            "2001-01-02T03:04:05.1234567890Z", "2001-01-02T03:04:05.0000000000Z",
            "2001-01-02T03:04:05z", "2001-01-02 03:04:05Z", STAMP + "\n",
        ):
            with self.subTest(value=value):
                self.assert_unknown(self.parse(valid | {"timestamp": value}), "invalid_timestamp")
        for value in (
            "2000-02-29T03:04:05Z",
            "2001-01-02T03:04:05.1234567Z",
            "2001-01-02T03:04:05.12345678Z",
            "2001-01-02T03:04:05.123456789Z",
            "2001-01-02T03:04:05.123456700Z",
        ):
            with self.subTest(valid_value=value):
                parsed = self.parse(valid | {"timestamp": value})
                self.assertEqual(parsed["reason"], "observed")
                self.assertEqual(parsed["observation"]["observed_at"], value)

    def test_integer_error_is_distinct_from_absent_or_null_error(self):
        meta = encode(session())
        template = encode(terminal("integer-error-placeholder"))
        for number in (b"-429", b"1000", b"9" * 4301, b"-" + b"9" * 4301):
            with self.subTest(digits=len(number)):
                raw = template.replace(b'"integer-error-placeholder"', number)
                self.assert_unknown(parse_rollout_terminal(meta, raw, **TARGET), "unsupported_error")
        for event in (terminal(), terminal(None)):
            self.assert_unknown(self.parse(event), "no_error")

    def test_malformed_json_does_not_echo_either_line(self):
        meta, event = encode(session()), encode(terminal(failure()))
        for bad in (
            b"", b"[]", b"\xff", b"\xef\xbb\xbf{}", b"{}{}", b"{\n}",
            b'{"a":{"x":1,"\\u0078":2}}', b'{"x":NaN}', b'{"x":Infinity}',
            b'{"x":-Infinity}', b'{"x":1e10000}', bytearray(b"{}"), "{}",
            b'{"private-fixture-text":',
        ):
            with self.subTest(input_type=type(bad)):
                self.assert_unknown(parse_rollout_terminal(bad, event, **TARGET),
                                    "invalid_session_json")
                self.assert_unknown(parse_rollout_terminal(meta, bad, **TARGET),
                                    "invalid_event_json")

    def test_line_and_depth_limits_at_boundary(self):
        event = terminal(failure()) | {"unrelated": "text with escaped \" [ { and \\ braces"}
        raw = encode(event)
        meta = encode(session())
        for line_ending in (b"", b"\n", b"\r\n"):
            line = raw + b" " * (262144 - len(raw) - len(line_ending)) + line_ending
            with self.subTest(line_ending=line_ending):
                self.assertEqual(parse_rollout_terminal(meta, line, **TARGET)["reason"], "observed")
                self.assert_unknown(parse_rollout_terminal(meta, line + b" ", **TARGET),
                                    "invalid_event_json")
        nested = None
        for _ in range(15):
            nested = [nested]
        self.assertEqual(self.parse(event | {"extra": nested})["reason"], "observed")
        self.assert_unknown(self.parse(event | {"extra": [nested]}), "invalid_event_json")


if __name__ == "__main__":
    unittest.main()
