![A night watch desk overlooking a lighthouse](assets/vigil-banner.png)

# Vigil · 双全手

**English** · [简体中文](README.zh-CN.md)

This repository is the public read-only snapshot of **Vigil 2.1.10**'s standalone offline terminal-event parser. Following the public export whitelist, it contains only the offline parser, strict timestamp validation, synthetic tests, package version metadata, license, banner asset, and file integrity manifest. It does **not** include Windows shift control, cold handover, a live watchdog, recovery queuing, Watchdesk, notifications, logon supervision, network access, automatic recovery permissions, or Windows release packages.

**Comparison with `2.0.2`, `2.1.0`, `2.1.3`, `2.1.4`, `2.1.5`, `2.1.6`, `2.1.7`, `2.1.8`, and `2.1.9`**: the offline terminal-event parser (`vigil/rollout_terminal.py`), strict timestamp validation (`vigil/rollout_time.py`), and synthetic tests (`tests/test_rollout_terminal.py`) have **no behavioral differences** from `2.0.2`, `2.1.0`, `2.1.3`, `2.1.4`, `2.1.5`, `2.1.6`, `2.1.7`, or `2.1.9` (parsing semantics are unchanged; only snapshot metadata and documentation are updated for `2.1.10`).

## Terminal-event parser criteria

`parse_rollout_terminal` reads two caller-supplied UTF-8 JSON `bytes` lines—`session_meta_line` (`session_meta`) and `event_line` (`event_msg/task_complete`)—strictly in memory with no file or network I/O, validating them against caller-supplied `expected_thread_id`, `expected_turn_id`, and `expected_cwd` (compared after normalizing `\` to `/`), with strict UTC timestamp validation applied to the event's `timestamp`. It recognizes four structured terminal errors: `429`, `502`, `server_overloaded`, and `max_output_tokens`, where `max_output_tokens` matches only its exact error shape bound to the failed turn.

The returned Python `dict` has only two top-level keys: `"reason"` and `"observation"`. **Check `result["reason"]` first**:

- When `result["reason"] == "observed"`, `result["observation"]` is a `dict` containing the parsed fields alongside `"coverage": "unknown"`, `"ordering": "unknown"`, `"source_verified": False`, and `"recovery_eligible": False`.
- On any rejection (`result["reason"] != "observed"`), `result["observation"]` is `None` (those four fields exist only inside a matched `observation` dict, never at the top level).

```python
# Matched return shape (all values illustrative; parser performs no recovery)
{
    "reason": "observed",
    "observation": {
        "classification": "model_service_429",
        "thread_id": "...",
        "turn_id": "...",
        "observed_at": "...",
        "http_status": 429,
        "error_variant": "response_too_many_failed_attempts",
        "coverage": "unknown",
        "ordering": "unknown",
        "will_retry": None,
        "recovery_eligible": False,
        "source_verified": False,
    },
}

# Rejected return shape (e.g. "no_error", "session_mismatch", "invalid_timestamp")
{"reason": "no_error", "observation": None}
```

The caller remains responsible for source verification, ordering, coverage, and any authorization or sign-off decision; parser output never grants or triggers recovery.

| Example | Outcome |
| --- | --- |
| Valid `session_meta` + `event_msg/task_complete` `bytes` lines matching `expected_thread_id`, `expected_cwd` (slash-normalized), `expected_turn_id`, and strict UTC event `timestamp`, with structured `429`, `502`, `server_overloaded`, or exact-shape turn-bound `max_output_tokens` | `result["reason"] == "observed"` with `result["observation"]` dict (`source_verified` and `recovery_eligible` are `False`, `coverage` and `ordering` are `"unknown"`) |
| Plain message text mentioning `429`, `502`, `server_overloaded`, or a loose / unbound `max_output_tokens` mention | Rejected (`result["observation"] is None`); does not count as a structured fault |
| Wrong `expected_thread_id`, `expected_cwd`, or `expected_turn_id`, malformed JSON, failed event timestamp validation, or unsupported error | Rejected (`result["observation"] is None`); wrong target or turn is not matched |

Read the [terminal-event parser](vigil/rollout_terminal.py), [strict timestamp validation](vigil/rollout_time.py), and [synthetic test cases](tests/test_rollout_terminal.py) for the exact implementation and fixtures.

## Exported scope & boundary

This public snapshot exports only the explicit whitelist files:

- `vigil/rollout_terminal.py`, `vigil/rollout_time.py`, `vigil/__init__.py`
- `tests/test_rollout_terminal.py`
- `README.md`, `README.zh-CN.md`, `assets/vigil-banner.png`, `LICENSE`, `.gitattributes`, `.gitignore`, and the generated [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)

This repository provides the standalone offline parser only. It does not distribute Windows shift control, live monitoring, recovery execution, or downloadable Windows release archives, and parser output never grants recovery authority or bypasses caller verification and sign-off.

## Run the synthetic tests

Requires **Python 3.13** and uses only the Python standard library, with no third-party dependencies or network access.

From the repository root, run:

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

Every public snapshot includes an explicit file list and per-file SHA-256 digests in [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json).

## License

Vigil is licensed under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). [License text](LICENSE)
