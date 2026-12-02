![A night watch desk overlooking a lighthouse](assets/vigil-banner.png)

# Vigil · 双全手

**English** · [简体中文](README.zh-CN.md)

When a Codex chat ends a turn with a `429` or `502`, someone usually has to notice the interruption, find the right window, and ask it to continue. Vigil runs locally on Windows and watches an explicit list of chats.

When recovery is enabled for a target, a dedicated Scout in Codex verifies the fault first. Vigil then queues one bounded recovery request within the active shift deadline and remaining budget, and follows the target's own records to confirm whether the message was consumed and the turn completed.

## Two model-driven seats

| Seat | Status | Responsibility |
| --- | --- | --- |
| **Scout** | In use | A dedicated chat kept open in its own Codex window inspects a named target when the watchdog requests an observation, and separate project groups can maintain their own Scouts. |
| **Vigil operations chat** | In service | The operator uses this Codex chat to take over a shift, check targets and budgets, and publish the close for each project. |

## Model independence and selection

**Both model-driven seats must use a non-GPT model served by an upstream inference service independent of GPT.** A different model name alone does not prove independence; verify which upstream provider and inference route your local Codex installation actually connects to. Otherwise, a GPT service interruption can take the observer and controller offline at the same moment as the chats they watch. The Windows host, Codex GUI, and local network remain shared dependencies.

In the current deployment, Scouts use DeepSeek 4.1 Flash with `low` reasoning effort. The operations chat uses the same model with `max` effort. Choose among independent upstream models supported by your Codex installation according to cost, then verify the chosen model in a live session for its role.

## Try the public preview

This public snapshot accompanies Vigil 1.1.3. The offline terminal-event parser is unchanged from 1.1.2 and ships with synthetic tests and a SHA-256 manifest. The private Windows edition observes repeated capacity errors for 15 seconds, follows the next turn if the host resumes, and staggers recovery for seats assigned to the same pool. Scouts use a bundled action to observe incidents.

From the repository root with Python 3.13, run:

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

The parser takes two UTF-8 JSON records along with the expected thread, working directory, and turn. Only a matching structured terminal error can produce a fault observation; a mismatched thread or turn, an unsupported error, or ordinary message text that happens to mention `429` does not authorize recovery. Read the [terminal-event parser](vigil/rollout_terminal.py) alongside the [synthetic test cases](tests/test_rollout_terminal.py).

Every public snapshot includes an explicit file list and per-file SHA-256 digests in [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json).

## License

Vigil is licensed under the GNU Affero General Public License, version 3 only (`AGPL-3.0-only`). [License text](LICENSE)
