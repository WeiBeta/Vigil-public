![夜间值班桌与海上灯塔](assets/vigil-banner.png)

# 双全手 · Vigil

[English](README.md) · **简体中文**

本仓库是 **Vigil 2.0.2** 的公开快照，仅包含离线终态解析器、严格时间校验、合成测试与文件校验清单，**不包含**完整的 Windows 守护程序、队列、通知、联网能力或自动恢复权限。

完整的 Vigil 2.0.2 已采用直接队列，且恢复动作需要显式授权。

## 终态解析判据

解析器读取 `session_meta` 与 `event_msg/task_complete` 两行 UTF-8 JSON，结合调用方提供的 `expected_thread_id`、`expected_cwd`、`expected_turn_id` 与严格时间校验作出判定。受支持的结构化终态共四类：`429`、`502`、`server_overloaded` 与 `max_output_tokens`，其中 `max_output_tokens` 只认精确错误形状并绑定失败回合。

先看返回值中的 `reason`。匹配时它为 `observed`，同时返回 `observation`。来源和恢复权限仍需调用方核实，`source_verified` 与 `recovery_eligible` 均为 `false`。

| 示例 | 判定结果 |
| --- | --- |
| 合法的 `session_meta` 与 `event_msg/task_complete` 两行记录，精确匹配 `expected_thread_id`、`expected_cwd`、`expected_turn_id` 与严格时间，且为结构化 `429`、`502`、`server_overloaded` 或精确形状并绑定失败回合的 `max_output_tokens` | 输出 `observation`（`source_verified` 与 `recovery_eligible` 均为 `false`） |
| 普通正文出现 `429`、`502`、`server_overloaded` 文字，或非精确形状、未绑定失败回合的 `max_output_tokens` 提及 | 拒绝；不算结构化故障 |
| `expected_thread_id`、`expected_cwd`、`expected_turn_id` 不匹配，或 JSON 格式错误、严格时间校验失败、错误类型未支持 | 拒绝；错误目标或回合不能恢复 |

具体实现与样例可对照阅读 [终态解析器](vigil/rollout_terminal.py) 与 [合成测试样例](tests/test_rollout_terminal.py)。

## 完整版运维变化（不含在公开包）

完整版获授权后可以直接向原会话排队发送恢复消息，无需 Scout 逐次复核。即使日志仍在跟读，会话也可能尚未加载。队列受理后，还要看原会话是否真的回复。

自动恢复失败时，Vigil 可独立提醒值班人。获授权的运维席在线时可以认领事故，请项目负责人先核对原任务。只有取得许可的项目负责人才能向原会话发送一次唤醒消息。随后要跟读一轮，确认有实质回复。投递结果不明时不要重发。

交班时分别记录实际开守和停守时间。停守后仍可继续处理通知，这段时间不计入守护时长。

## 运行合成测试

仅使用 **Python 3.13** 标准库，无需安装第三方依赖或联网。

在仓库根目录运行：

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

每份公开快照均附带显式文件清单与逐文件 SHA-256 摘要，见 [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)。

## 许可证

Vigil 采用 GNU Affero 通用公共许可证第 3 版（仅此版本，`AGPL-3.0-only`）。[许可证全文](LICENSE)
