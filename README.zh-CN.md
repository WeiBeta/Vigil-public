![夜间值班桌与海上灯塔](assets/vigil-banner.png)

# 双全手 · Vigil

[English](README.md) · **简体中文**

Codex 会话以 `429` 或 `502` 结束回合后，通常需要有人留意到中断、找到对应窗口，再催促它继续。Vigil 在 Windows 本机运行，只跟随显式名单中的会话。

为某个目标开启恢复后，专用 Scout 先在 Codex 内复核故障；随后 Vigil 按当前班次的截止与剩余额度排队发起一笔有界恢复，并回到目标自己的记录里核对消息是否被消费、本轮是否完成。

## 两种由模型驱动的席位

| 席位 | 状态 | 职责 |
| --- | --- | --- |
| **Scout 观察席** | 现用 | 在独立的 Codex 窗口待命，按守护请求复核指定目标的故障，不同项目组可各自维护专用 Scout。 |
| **Vigil 运维控制会话** | 已投入值班 | 值班人可直接在 Codex 中交班、核对名单和额度、收班并发布项目结算。 |

## 模型异源要求与选型建议

**两种由模型驱动的席位都必须使用非 GPT 模型，且其上游推理服务与 GPT 独立。** 仅凭模型名称不同不足以证明独立，部署前需要核实本机 Codex 实际接入的上游服务与推理通道。否则，GPT 服务一旦波动，被守护的会话、观察席与控制端可能同时失联。异源隔离的是这类上游故障，三者仍共用 Windows 本机、Codex GUI 与本地网络。

当前部署中，Scout 采用 DeepSeek 4.1 Flash / `low`，独立运维席采用同一模型的 `max` 档。满足异源条件的模型均可按本机 Codex 的实际支持情况和成本选用，换模型后用真实会话核对相应岗位的探活结果。

## 试用公开预览

这份公开快照对应 Vigil 1.1.1，包含可离线运行的终态解析器、合成测试和文件清单。解析器行为与 1.1.0 相同。私有 Windows 版更新了 Scout 启动探活，运维席可独立核查 Scout 窗口。

在仓库根目录使用 Python 3.13 运行：

```console
python -B -m unittest discover -s tests -p test_rollout_terminal.py -v
```

解析器接收两条 UTF-8 JSON 记录，以及预期的目标线程、工作目录和回合。只有匹配的结构化终态错误才会产生观测；错线程、错回合、未支持的错误，或普通正文中偶现的 `429`，均不构成恢复授权。可对照阅读 [终态解析器](vigil/rollout_terminal.py) 与 [合成测试样例](tests/test_rollout_terminal.py)。

每份公开快照都附带显式文件清单与逐件 SHA-256 摘要，见 [PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)。

## 许可证

Vigil 采用 GNU Affero 通用公共许可证第 3 版（仅此版本，`AGPL-3.0-only`）。[许可证全文](LICENSE)
