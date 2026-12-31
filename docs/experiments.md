# 通过 MCP 或脚本运行实验

把 Windows 便携包放在固定位置。在设置里选择 Codex 确认方式，打开新会话。移动应用目录后需要重新注册。

| 操作 | 工具和参数 |
| --- | --- |
| 查账户和模型 | `catalog(query)` 返回匹配的账户、模型、历史估价和确认方式。必要时用 `refresh_models(account_id)` 刷新 |
| 查余额 | `get_balance(account_id)` 优先查官方余额，查不到时读取手填估算。无需实验额度，命令行可用 `app/agent.py balance ACCOUNT_ID` |
| 核对范围 | `request_budget` 接收账户、实验名、阶段、总额度、价格、最大输出、有效期、运行位置和保存策略 |
| 转达决定 | 仅对话模式有 `confirm_budget`。在用户明确同意本方案后使用一次方案编号和 `user_approved`，拒绝用 `user_declined` |
| 提交 | `submit_batch(grant_id, batch_name, tasks)` 返回批次编号。同一授权内批次名唯一 |
| 查询 | `list_runs` 查进度，`get_result(job_id, start, limit)` 从 0 开始分页，每页最多 200 条 |
| 结束 | `usage` 汇总用量，`stop_experiment(grant_id)` 关闭额度并要求停止后续请求 |

`status=ok` 表示平台返回的实时余额。`balances` 中的 `available` 是可用金额，`cash` 是现金或充值余额，`grant` 和 `voucher` 分别表示赠送余额和代金券。

`status=estimated` 表示本机预估值。请注明估算来源，列出填写时间 `as_of`、手填金额 `initial`、此后人民币预估费用 `spent_cny` 和未计价请求数 `unpriced`。可用余额按 `initial − spent_cny / cny_per_unit` 计算，保留六位小数。充值或其他渠道的消费需到桌面端校准。其他状态表示无可用读数。不要跨币种、跨 Key 累加，也不要将余额当作实验授权。

在对话确认模式下，`request_budget` 只生成 10 分钟有效的方案。用户同意后按原范围执行，不能把模型输出当成用户授权。表单确认模式使用客户端表单。任一模式遇到不明确的结果都应先查询记录，不能重复提交。

单价 `rates` 按模型 ID 映射至两个十进制字符串，依次为每百万输入和输出 Token 的人民币价格。历史估价只供参考。一个授权对应一个账户，可包含多个模型。分阶段共享总预算时沿用同一个授权，把阶段或随机种子写入批次名。

## 任务示例

把 `MODEL_ID` 替换为已授权的模型 ID。每条任务用 `prompt` 或 `messages` 之一。

```json
[
  {
    "id": "graph-01-order-01",
    "model": "MODEL_ID",
    "prompt": "无向无权图的边为 AB、AC、BD、CD、DE、EF。A 到 F 的最短距离是多少？只输出一个整数。",
    "max_tokens": 256
  }
]
```

用脚本提交时，运行 `runtime\python.exe -I app\agent.py submit GRANT_ID BATCH_NAME`，将上面的 UTF-8 JSON 数组通过标准输入传入。命令行也支持 `catalog`、`list`、`status JOB_ID START` 和 `stop GRANT_ID`。脚本复用已有授权，无需在参数中填写 API Key。

记录批次编号，检查 `summary.state` 和样本状态。结果落盘并核验后才用 `acknowledge=true` 清除对应页的临时回复。行内 `cost` 和 `hold` 单位为微元，除以一百万得到元。出现 `review`、用量缺失或超时请先核对服务商账单。

## 单次验账

对话模式下使用 `billing_test=true`，指定一个模型、Windows 本机、`keep_content=false`、至多 256 个输出 Token 和不超过 0.01 元的额度。预留超出上限时不发送。确认后直接返回 `job_id`，固定请求「只回复 OK」，不再调用 `submit_batch`。
