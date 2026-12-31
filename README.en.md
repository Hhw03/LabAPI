# LabAPI

[简体中文](./README.md) · **English**

**Manage multiple APIs in one place and switch models without copying keys back and forth.**

Running a batch with Kimi today and comparing it with DeepSeek tomorrow? Enter each account’s API key once on your computer. Select an account to see its endpoint and model list. The home screen also shows live balances for DeepSeek and Kimi accounts in mainland China.

Tell Codex, “Run the same experiment again with DeepSeek.” Confirm the models, sample size, and budget, then start the run. Open **Call history (调用记录)** to see token counts and estimated costs for each sample.

**[Download LabAPI 3.2.0 for Windows x64 (portable)](https://github.com/Hhw03/LabAPI/releases/download/v3.2.0/LabAPI-3.2.0-Windows-x64.zip)** · [Release notes and checksums](https://github.com/Hhw03/LabAPI/releases/tag/v3.2.0) · [User guide in Chinese](使用说明.txt)

![Switch between Kimi, DeepSeek, OpenAI, Alibaba Cloud Model Studio, and Gemini to see balances, endpoints, and available models](docs/overview.gif)

*The demo uses simulated accounts, balances, and costs. Your account list starts empty.*

## Get started

Extract the entire archive and double-click `LabAPI.exe`. The portable app includes Python. Keep the `app` and `runtime` folders next to the launcher.

Click **Add API (添加 API)**, choose a provider, and enter your key locally. When you save the account, LabAPI retrieves its model list and checks the balance where supported. These checks send no inference requests. For other OpenAI-compatible services, select **Custom (自定义)** and enter the provider’s HTTPS endpoint.

- **Remember the model but forgot the provider?** Search for the model on the home screen to find matching accounts. Give each account its own name and icon, even if several use the same provider.
- **Need the details in another app?** Select an account to copy its endpoint or a model ID. Viewing or copying a key requires your key access password.
- **Which account costs the most?** Each card shows the estimated cost of requests made through LabAPI on this computer during the current month.

## Check your balance before the next batch

Since version 3.1.0, the home screen has shown live balances for [DeepSeek](https://api-docs.deepseek.com/zh-cn/api/get-user-balance/) and [Kimi in mainland China](https://platform.kimi.com/docs/api/balance). Click **Balance details (余额明细)** to see the breakdown by currency, including paid credit, promotional credit or vouchers, and the time of the last check. Several keys may share a single account balance. Avoid adding them together.

LabAPI checks balances when the app starts, when you update an account, and when a batch finishes. To check again, click **Refresh balances (刷新余额)**. Requests go only to the provider’s official endpoint and do not follow redirects. The desktop app keeps no history of official balances.

**If a balance is unavailable**, select the account and click **Enter balance (填写余额)**. Enter the current available balance in CNY or USD. For USD, also enter the exchange rate in CNY per dollar. If you enter ¥100 and LabAPI subsequently records ¥2.35 in costs for that account, the card shows an estimated ¥97.65 remaining. Earlier costs are excluded.

After a top-up, spending outside LabAPI, or an exchange rate change, click **Update balance (校准余额)** and enter the new total. You can also clear your entry. An asterisk marks costs that have yet to be deducted. Live balances take precedence when available. The default low-balance threshold is ¥10. LabAPI converts manual USD balances at the rate you entered. Set the threshold to zero in Settings to turn off alerts.

You can also ask Codex, “Use LabAPI to check my Kimi balance. Show cash and vouchers separately.” Checking a balance requires no experiment approval and leaves existing budgets unchanged.

## Connect Codex and try a shortest-path problem

Open **Settings → Connect Codex (设置 → 连接 Codex)**, choose an approval method, and start a new Codex chat.

| Approval method | How to start an experiment |
| --- | --- |
| Chat (对话确认) | Confirm the plan in chat. Codex relays your decision. LabAPI cannot independently verify the chat, so use this option only with a trusted client. |
| Form (表单确认) | Review the models, prices, and budget in a client that supports approval forms, then submit your decision. |

Try sending this prompt to Codex.

```text
Use LabAPI to list my available models for graph reasoning. Choose one for a
single-question test. Show me the model, input and output rates, and estimated
cost. Wait for my approval before sending the question.

An undirected, unweighted graph has edges AB, AC, BD, CD, DE, EF.
What is the shortest-path distance from A to F? Answer with one integer.

Send exactly one request, with no retries. Verify the answer using
breadth-first search and report token usage and cost.
```

Starting from A, breadth-first search reaches B and C at distance 1, D at distance 2, E at distance 3, and F at distance 4. **The correct answer is 4.**

To compare two models’ sensitivity to edge order, follow up with this prompt.

```text
Keep the graph and endpoints fixed. Randomly generate 20 distinct orderings
of the edge list. Give both models the same set of questions. Use a fresh
conversation for each request and matching ordering IDs across models.
List the available models, estimated cost per model, and total budget.
Wait for my approval before running the experiment.
Pair the results by ordering ID and report which orderings only one model
answered correctly.
```

All 20 orderings describe the same graph. They test sensitivity to input order. To assess shortest-path performance more broadly, vary the graph and the endpoints as well.

## Track the cost of a batch

Open **Call history (调用记录)** and search by experiment name, model, or sample ID. The totals at the top reflect the current filters. Double-click a row to see the requested and returned models, latency, token counts, and reserved amount. CSV exports include only the filtered transaction details and omit keys and conversation text.

![Per-sample call history showing the model, experiment stage, input and output tokens, estimated cost, and request status](docs/history.png)

| Question | Where to look |
| --- | --- |
| How much budget remains? | Open **Call history → Grants and batches (调用记录 → 授权与批次)** to see the approved limit, reserved amount, and spending. |
| Did a request succeed? | Double-click the sample row. If a request timed out or usage is missing, check the provider’s records before retrying to avoid duplicate charges. |

Before sending a request, LabAPI reserves funds based on request size and the output limit. Once usage arrives, it calculates the cost at the agreed rates. You can reuse one grant across batches. Each new grant adds to the available budget. Caching, reasoning charges, and tiered pricing can affect the final bill. Set spending limits with your provider too. A model listing or a previous estimate cannot establish current inference access or pricing.

<details>
<summary><strong>How can I check that a request appears in the ledger?</strong></summary>

In chat approval mode, ask Codex, “Run a single billing check with LabAPI. Cap the budget at ¥0.01 and tell me which model you’ll use first.” This sends one fixed prompt, “只回复 OK” (“Reply only with OK”), limits output to 256 tokens, and closes the test grant on submission. The shortest-path example above uses the regular experiment workflow.

</details>

<details>
<summary><strong>Where are keys and experiment records stored?</strong></summary>

![Settings for Codex approval, key access passwords, and account backups](docs/settings.png)

Set a password under **Settings → Key access password (设置 → 密钥访问密码)**. LabAPI asks for it each time you view or copy a key or export a backup. It masks a revealed key after 15 seconds and attempts to clear the clipboard after 30 seconds if its contents are unchanged. This password protects desktop actions. Other programs running under the same Windows user account can still access the account store.

Windows DPAPI protects account data and temporary responses. LabAPI stores billing metadata in `%LOCALAPPDATA%\LabAPI3\lab.sqlite`. By default, LabAPI does not retain full requests. It clears responses after you acknowledge receipt and expires unclaimed responses during cleanup after 24 hours. You can opt into long-term retention when approving an experiment. Keep real configurations, logs, billing records, and keys out of GitHub issues.

</details>

<details>
<summary><strong>Which APIs work with LabAPI? Can I run batches on Linux?</strong></summary>

The desktop app runs on Windows x64 and supports OpenAI-compatible, non-streaming text requests to `chat/completions`. Each batch processes up to 10,000 requests sequentially. Supported parameters vary by model. Codex connects through a local MCP server. Submitted batches can keep running after you close the desktop window.

Optional Linux batch execution is experimental. Testing has covered simulated transport only. Remote execution sends the batch and selected API key to a remote process over SSH. Users and administrators on that machine may be able to access the key. Use a trusted host and a separate key with its own spending limit. If the connection drops, you cannot immediately revoke tasks already handed off.

</details>

## Run from source

Use Python 3.13 on Windows x64. Open PowerShell in the repository root and run the following commands.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
.\.venv\Scripts\python.exe -I -B -X utf8 app\start.py
```

[Build and test locally](docs/build.md) · [Run experiments via MCP or scripts](docs/experiments.md)

## License

LabAPI’s original code is available under the [MIT License](LICENSE). Third-party icons, Python, Qt, and other components retain their respective licenses. See [NOTICE.txt](NOTICE.txt).
