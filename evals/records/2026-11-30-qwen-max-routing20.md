# 20 题多智能体路由评测 · qwen-max

2026-11-30 13:19（UTC+09:00）完成。**精确命中率 95%（19/20），覆盖率 100%（20/20）**。多派 1 题，漏派 0 题，执行错误 0 题。数据库 5/6，知识库 5/5，联网 5/5，混合来源 4/4。

全批共派单 31 次，平均每题 1.55 次。单题中位耗时 35.5 秒，最长 120.0 秒。逐题的题目原文、派单描述与机器判分见 [原始 JSON](2026-11-30-qwen-max-routing20.json)。

## 错因

- **多派 · db5**。题目问芬必得的生产厂家和规格，标注为数据库。主智能体给数据库的指令是“请查询芬必得的生产厂家和规格”，随后又要求网络搜索“芬必得的生产厂家和规格信息”。两条指令查的是同一组字段。题面未指定数据来源，而厂家和规格也能公开查询。由派单内容可推断，模型把公开查询也纳入了任务。主提示词里的“如果边界并不明确，则全部使用”可能助长了这种重复取数。
- **漏派 0 题**。各题标注的助手都被调用，4 道混合题均覆盖各自要求的数据来源。
- **重复调用 3 题**。`db4` 共调用数据库 4 次，`web3` 调用网络搜索 2 次，`mix1` 调用数据库 2 次。这些记录共包含 5 次同助手的追加调用。

## 逐题结果

DB 为数据库查询助手，KB 为 RAGFlow 助手，Web 为网络搜索助手。

| 题号 | 标注 | 实际派单顺序 | 命中 | 多派 | 漏派 | 耗时（秒） |
| --- | --- | --- | --- | --- | --- | ---: |
| db1 | DB | DB | 是 | — | — | 40.1 |
| db2 | DB | DB | 是 | — | — | 46.3 |
| db3 | DB | DB | 是 | — | — | 50.7 |
| db4 | DB | DB → DB → DB → DB | 是 | — | — | 120.0 |
| db5 | DB | DB → Web | 否 | Web | — | 29.5 |
| db6 | DB | DB | 是 | — | — | 35.3 |
| kb1 | KB | KB | 是 | — | — | 17.7 |
| kb2 | KB | KB | 是 | — | — | 25.9 |
| kb3 | KB | KB | 是 | — | — | 17.6 |
| kb4 | KB | KB | 是 | — | — | 27.7 |
| kb5 | KB | KB | 是 | — | — | 20.8 |
| web1 | Web | Web | 是 | — | — | 17.6 |
| web2 | Web | Web | 是 | — | — | 11.4 |
| web3 | Web | Web → Web | 是 | — | — | 35.7 |
| web4 | Web | Web | 是 | — | — | 17.3 |
| web5 | Web | Web | 是 | — | — | 37.4 |
| mix1 | Web、DB | Web → DB → DB | 是 | — | — | 100.2 |
| mix2 | KB、Web | KB → Web | 是 | — | — | 47.6 |
| mix3 | KB、DB | KB → DB | 是 | — | — | 72.0 |
| mix4 | KB、Web、DB | Web → KB → DB | 是 | — | — | 90.8 |

## 测试条件

- 本地 Windows、Python 3.12.14。主智能体及三个子智能体调用阿里云百炼 DashScope 的 OpenAI 兼容接口，模型别名为 `qwen-max`。
- 评测脚本使用 DeepAgents 0.5.7、LangChain 1.2.17、LangGraph 1.1.10 和 langchain-openai 1.2.1。
- 沿用 `4c8e9424a0d36fd2cc8a6b96c71f6185ee8d3b21` 的[原题与标注](../routing_questions.json)及[主、子智能体提示词](../../app/prompt/prompts.yml)。Git 中两文件的 SHA-256 分别为 `7836a009a67154d3604410f2b0350dfdb507f64184723c64c7c2cc7b1369f851` 和 `b93a9118ff9dbb01b63b67d054111b7432302e56beca24b790a446ab3ac4d6a5`。
- 原顺序串行运行 20 个独立对话，每题限时 180 秒，图递归上限 40。联网、MySQL 和 RAGFlow 工具使用固定规则返回的评测桩。评分读取主智能体的 `task` 调用，报告保留调用顺序、任务描述和耗时。运行前单独验证的 `db1` 冒烟题独立计数。
- 精确命中要求实际助手集合与标注相等。覆盖率要求实际助手集合包含所有标注。多派和漏派分别按出现对应集合差异的题数统计。同一助手重复派发只影响调用次数，不重复计入多派。

## 复现

使用预先配置的 DashScope 密钥。在仓库根目录运行以下 PowerShell 命令。输出写入 `evals/results/`。本报告是一轮运行的观测值。

```powershell
$env:OPENAI_API_KEY = $env:DASHSCOPE_API_KEY
$env:OPENAI_BASE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
$env:LLM_QWEN_MAX = 'qwen-max'
$env:PYTHONUTF8 = '1'
python -m evals.routing_eval --tag qwen-max-routing20-repro --recursion-limit 40 --timeout 180
```
