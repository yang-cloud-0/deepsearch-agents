# 多智能体路由 A/B 实测

2026-11-30 使用阿里云百炼 `qwen-max` 评测。两版共用原 20 题和新增的 6 道混淆题。两版都覆盖了 26 题所需的来源，新版把多派从 1 题降到 0 题。

| 指标 | 旧版 | 新版 |
| --- | ---: | ---: |
| 精确命中 | 25/26（96.2%） | 26/26（100%） |
| 覆盖 | 26/26 | 26/26 |
| 多派题数 | 1 | 0 |
| 漏派题数 | 0 | 0 |
| 新增混淆题命中 | 6/6 | 6/6 |
| 子智能体总调用 | 36 | 36 |

- **唯一的路由偏差是 `db5`。** 旧版把芬必得的生产厂家和规格同时交给数据库和网络搜索，两条指令查询了同一组字段。新版按药品目录字段选数据库。26 题对照、12 题复跑和 4 题独立复测中，新版三次都只派发了数据库查询助手。
- **多来源仍按需求覆盖。** 新版对 `edge4` 的同字段跨来源核验派了数据库和网络搜索，对 `edge5` 按要求只用内部知识库和数据库。混合来源 4/4，新增混淆题 6/6。12 道关键题完成重跑后全部命中，4 道关键题另一次独立复测全部命中且无执行异常。
- **调用总量这轮持平。** 集合判分允许重复调用同一助手。新版主批的 `db5` 和 `edge6` 仍有同助手追加调用。

## 测试条件

- Windows，Python 3.12.14。DeepAgents 0.5.7、LangChain 1.2.17、LangGraph 1.1.10、langchain-openai 1.2.1。主智能体和三个子智能体均使用 DashScope 的 `qwen-max`。
- 两版使用同一个[评测脚本](../../routing_eval.py)和[题集](../../routing_questions.json)。每批按题集顺序串行运行独立对话，单题超时 240 秒，图递归上限 40。联网、MySQL、RAGFlow 使用固定规则返回的工具桩，评测范围为实际模型的子智能体派单。
- 旧版提示词取自 `20e6c7191081be1f4b4e54c72e32234b681f7717`，与上游 `8263e95444fd7113557d299d8aa826f7011b1b12` 的提示词一致。新版只调整主提示词的信息获取规则。Git 中按 LF 计算的 SHA-256 如下。

| 文件 | SHA-256 |
| --- | --- |
| 26 题题集 | `6265ce71d7b9694c0d47b1949e490fb91b90bf9a4b8b1bee0e4b872fe820b630` |
| 旧版提示词 | `b93a9118ff9dbb01b63b67d054111b7432302e56beca24b790a446ab3ac4d6a5` |
| 新版提示词 | `346af3c3cc5c016dbd9af51c180e91679f670e24e9df6b2d13d5737e16ee5342` |

- 精确命中要求实际派单集合等于标注集合，覆盖要求包含所有标注。多派、漏派分别按超出、缺少标注来源的题数统计。

## 批次和异常恢复

首轮两版各有 4 题执行中断，关键 12 题批次也有 3 题执行中断。发生超时或连接异常时沿用同一条件单独重跑这些题。统计采用首次成功执行的记录，保留所有正常完成的首跑结果和全部原始报告。旧版 `db5` 的多派发生在正常完成的首跑中。个别超时记录跨本机等待时段，耗时留在原始文件中。

| 原始 JSON | 题数 | 完成时间（UTC+09:00） | 执行异常 |
| --- | ---: | --- | --- |
| [旧版 26 题](baseline.json) | 26 | 14:22 | `db1` APIConnectionError、`kb3` TimeoutError、`kb5` APIConnectionError、`web1` TimeoutError |
| [新版 26 题](candidate.json) | 26 | 14:20 | `db1` APIConnectionError、`web3` TimeoutError、`web5` APIConnectionError、`mix1` TimeoutError |
| [新版关键 12 题](candidate-repeat.json) | 12 | 14:15 | `mix3` TimeoutError、`mix4` APIConnectionError、`edge1` TimeoutError |
| [旧版首题首次重跑](baseline-retry.json) | 1 | 14:04 | `db1` TimeoutError |
| [新版首题首次重跑](candidate-retry.json) | 1 | 14:06 | `db1` APIConnectionError |
| [旧版重跑 3 题](baseline-retry2.json) | 3 | 14:10 | — |
| [新版重跑 3 题](candidate-retry2.json) | 3 | 14:10 | — |
| [旧版重跑 web1](baseline-retry3.json) | 1 | 14:15 | — |
| [新版重跑 mix1](candidate-retry3.json) | 1 | 14:16 | — |
| [关键题批次重跑 3 题](candidate-repeat-retry.json) | 3 | 14:17 | — |
| [新版关键 4 题独立复测](candidate-focus.json) | 4 | 14:20 | — |

- 旧版 26 题从 [`db1`、`kb3`、`kb5`](baseline-retry2.json)和 [`web1`](baseline-retry3.json)取得首次成功结果。
- 新版 26 题从 [`db1`、`web3`、`web5`](candidate-retry2.json)和 [`mix1`](candidate-retry3.json)取得首次成功结果。
- 新版关键 12 题从 [`mix3`、`mix4`、`edge1`](candidate-repeat-retry.json)取得首次成功结果。

## 逐题结果

DB 为数据库查询助手，KB 为 RAGFlow 助手，Web 为网络搜索助手。箭头按派单记录顺序排列。

| 题号 | 标注 | 旧版实际派单 | 旧版判分 | 新版实际派单 | 新版判分 |
| --- | --- | --- | --- | --- | --- |
| db1 | DB | DB | 命中 | DB | 命中 |
| db2 | DB | DB → DB | 命中 | DB | 命中 |
| db3 | DB | DB | 命中 | DB | 命中 |
| db4 | DB | DB | 命中 | DB | 命中 |
| db5 | DB | DB → Web | 多派 Web | DB → DB | 命中 |
| db6 | DB | DB | 命中 | DB | 命中 |
| kb1 | KB | KB | 命中 | KB | 命中 |
| kb2 | KB | KB | 命中 | KB | 命中 |
| kb3 | KB | KB | 命中 | KB | 命中 |
| kb4 | KB | KB | 命中 | KB | 命中 |
| kb5 | KB | KB | 命中 | KB | 命中 |
| web1 | Web | Web | 命中 | Web | 命中 |
| web2 | Web | Web | 命中 | Web | 命中 |
| web3 | Web | Web | 命中 | Web | 命中 |
| web4 | Web | Web | 命中 | Web | 命中 |
| web5 | Web | Web | 命中 | Web | 命中 |
| mix1 | Web、DB | Web → DB | 命中 | Web → DB | 命中 |
| mix2 | KB、Web | KB → Web | 命中 | KB → Web | 命中 |
| mix3 | KB、DB | KB → DB | 命中 | KB → DB | 命中 |
| mix4 | KB、Web、DB | KB → Web → DB | 命中 | KB → Web → DB | 命中 |
| edge1 | DB | DB | 命中 | DB | 命中 |
| edge2 | Web | Web | 命中 | Web | 命中 |
| edge3 | KB | KB | 命中 | KB | 命中 |
| edge4 | DB、Web | DB → Web | 命中 | DB → Web | 命中 |
| edge5 | KB、DB | KB → DB | 命中 | KB → DB | 命中 |
| edge6 | Web、DB | Web → DB | 命中 | Web → DB → DB | 命中 |

## 复现

用同一 Python 环境在两份工作区运行。旧版工作区检出上述旧版提交，再从新版复制 `evals/routing_questions.json`。新版工作区使用本次提示词与题集。预先配置 `DASHSCOPE_API_KEY`，在两个工作区分别运行以下 PowerShell 命令，可用 `--only` 指定要重跑的题号。

```powershell
$env:OPENAI_API_KEY = $env:DASHSCOPE_API_KEY
$env:OPENAI_BASE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
$env:LLM_QWEN_MAX = 'qwen-max'
$env:PYTHONUTF8 = '1'
python -m evals.routing_eval --tag routing-ab --recursion-limit 40 --timeout 240
```

独立复测的题号为 `db5,edge1,edge4,edge5`。12 道关键题的题号为 `db1,db5,kb4,web3,mix3,mix4,edge1,edge2,edge3,edge4,edge5,edge6`。
