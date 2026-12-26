![A night watch desk overlooking a lighthouse](assets/vigil-banner.png)

# Vigil · 双全手

**English** · [简体中文](README.zh-CN.md)

This repository is the public snapshot for **Vigil 2.0.2**. It contains only the offline terminal-event parser, strict timestamp validation, synthetic tests, and the file integrity manifest. It does **not** include the full Windows watchdog, recovery queue, notifications, network access, or automatic recovery permissions.

The full Vigil 2.0.2 edition uses direct queuing and requires explicit authorization for recovery.

## Terminal-event parser criteria

The parser reads two UTF-8 JSON lines—`session_meta` and `event_msg/task_complete`—and validates them against caller-supplied `expected_thread_id`, `expected_cwd`, `expected_turn_id`, and strict timestamp checks. It recognizes four structured terminal errors: `429`, `502`, `server_overloaded`, and `max_output_tokens`, where `max_output_tokens` matches only its exact error shape bound to the failed turn.

Check the result's `reason` first. A match returns `observed` and an `observation`. The caller still needs to verify the source and decide whether recovery is authorized. Both `source_verified` and `recovery_eligible` remain `false`.

| Example | Outcome |
| --- | --- |
| Valid `session_meta` + `event_msg/task_complete` matching `expected_thread_id`, `expected_cwd`, `expected_turn_id`, and strict timestamps, with structured `429`, `502`, `server_overloaded`, or exact-shape turn-bound `max_output_tokens` | Returns an `observation` (`source_verified` and `recovery_eligible` both `false`) |
| Plain message text mentioning `429`, `502`, `server_overloaded`, or a loose / unbound `max_output_tokens` mention | Rejected; does not count as a structured fault |
| Wrong `expected_thread_id`, `expected_cwd`, or `expected_turn_id`, malformed JSON, failed timestamp validation, or unsupported error | Rejected; wrong target or turn cannot be recovered |

Read the [terminal-event parser](vigil/rollout_terminal.py) alongside the [synthetic test cases](tests/test_rollout_terminal.py) for the exact implementation and fixtures.

## Full-edition operations changes (not in this snapshot)

The full watchdog can queue a recovery message directly under explicit authorization. It no longer needs a Scout to review each fault. A session can still be unloaded while its log is being followed. Queue acceptance alone provides no evidence of a reply.

If recovery fails, Vigil can alert the operator independently. When available, an authorized operations agent can claim the incident and ask the project lead to check the original task. Only the authorized lead may send one wake-up message to the original session. Check for a substantive reply and never retry an uncertain delivery.

Record when monitoring actually started and stopped. A notification window may remain open after monitoring ends.

## Run the synthetic tests

Requires **Python 3.13** and uses only the Python standard library, with no third-party dependencies or network access.

From the repository root, run:

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

Every public snapshot includes an explicit file list and per-file SHA-256 digests in [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json).

## License

Vigil is licensed under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). [License text](LICENSE)
