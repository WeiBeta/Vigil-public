![夜间值班桌与海上灯塔](assets/vigil-banner.png)

# 双全手 · Vigil

[English](README.md) · **简体中文**

本仓库是 **Vigil 2.1.10** 独立离线终态解析器的公开只读快照。按公开导出白名单，本仓库仅包含离线终态解析器、严格时间校验、合成测试、包版本元数据、许可证、题图资源与文件校验清单，**不包含** Windows 班控、冷切、实机守护程序、恢复队列、值班台、通知告警、登录监督、联网能力、自动恢复权限或 Windows 发行包。

**较 `2.0.2`、`2.1.0`、`2.1.3`、`2.1.4`、`2.1.5`、`2.1.6`、`2.1.7` 、`2.1.8` 与 `2.1.9` 的变化**：离线终态解析器（`vigil/rollout_terminal.py`）、严格时间校验（`vigil/rollout_time.py`）与合成测试（`tests/test_rollout_terminal.py`）较 `2.0.2`、`2.1.0`、`2.1.3`、`2.1.4`、`2.1.5`、`2.1.6`、`2.1.7` 、`2.1.8` 与 `2.1.9` 均**无行为差异**（解析语义保持不变，本次仅更新 `2.1.10` 快照元数据与说明文档）。

## 终态解析判据

`parse_rollout_terminal` 仅在内存中读取调用方传入的两条 UTF-8 JSON 字节串（`bytes`）——`session_meta_line`（`session_meta`）与 `event_line`（`event_msg/task_complete`），不执行文件或网络 I/O；结合调用方提供的 `expected_thread_id`、`expected_turn_id` 与 `expected_cwd`（仅统一 `\` 与 `/` 方向后比较）作出判定，并对事件 `timestamp` 执行严格 UTC 时间校验。受支持的结构化终态共四类：`429`、`502`、`server_overloaded` 与 `max_output_tokens`，其中 `max_output_tokens` 只认精确错误形状并绑定失败回合。

返回的 Python `dict` 顶层仅含 `"reason"` 与 `"observation"` 两个键。**先看 `result["reason"]`**：

- 仅当 `result["reason"] == "observed"` 时，`result["observation"]` 为 `dict`，其内部包含解析字段及 `"coverage": "unknown"`、`"ordering": "unknown"`、`"source_verified": False`、`"recovery_eligible": False`。
- 任何拒绝分支（`result["reason"] != "observed"`）下，`result["observation"]` 均为 `None`（上述四项仅存在于匹配时的 `observation` 字典内，不在顶层）。

```python
# 匹配时的 Python 返回结构示例（仅示意，解析器不执行恢复）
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

# 拒绝时的 Python 返回结构示例（如 "no_error"、"session_mismatch"、"invalid_timestamp"）
{"reason": "no_error", "observation": None}
```

来源核实、顺序与覆盖判断以及任何授权或签准决定仍由调用方负责，解析输出绝不赋予或触发恢复。

| 示例 | 判定结果 |
| --- | --- |
| 合法的 `session_meta` 与 `event_msg/task_complete` 两行 `bytes` 记录，精确匹配 `expected_thread_id`、统一斜杠后的 `expected_cwd`、`expected_turn_id` 与严格 UTC 事件 `timestamp`，且为结构化 `429`、`502`、`server_overloaded` 或精确形状并绑定失败回合的 `max_output_tokens` | `result["reason"] == "observed"`，返回 `result["observation"]` 字典（其内 `source_verified` 与 `recovery_eligible` 为 `False`，`coverage` 与 `ordering` 为 `"unknown"`） |
| 普通正文出现 `429`、`502`、`server_overloaded` 文字，或非精确形状、未绑定失败回合的 `max_output_tokens` 提及 | 拒绝（`result["observation"] is None`）；不算结构化故障 |
| `expected_thread_id`、`expected_cwd`、`expected_turn_id` 不匹配，或 JSON 格式错误、事件时间校验失败、错误类型未支持 | 拒绝（`result["observation"] is None`）；错误目标或回合不匹配 |

具体实现与样例可对照阅读 [终态解析器](vigil/rollout_terminal.py)、[严格时间校验](vigil/rollout_time.py) 与 [合成测试样例](tests/test_rollout_terminal.py)。

## 导出白名单与范围边界

本公开快照仅包含显式白名单文件：

- `vigil/rollout_terminal.py`、`vigil/rollout_time.py`、`vigil/__init__.py`
- `tests/test_rollout_terminal.py`
- `README.md`、`README.zh-CN.md`、`assets/vigil-banner.png`、`LICENSE`、`.gitattributes`、`.gitignore` 以及导出时生成的 [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)

本仓库仅提供独立离线解析器，不提供也不暗示提供 Windows 班控、实机守护、恢复执行或可下载的 Windows 发行包；解析结果绝不赋予恢复权限，也不能绕过调用方的核验与签准流程。

## 运行合成测试

仅使用 **Python 3.13** 标准库，无需安装第三方依赖或联网。

在仓库根目录运行：

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

每份公开快照均附带显式文件清单与逐文件 SHA-256 摘要，见 [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)。

## 许可证

Vigil 采用 GNU Affero 通用公共许可证第 3 版（仅此版本，`AGPL-3.0-only`）。[许可证全文](LICENSE)
