# 同助手追加派单与跨来源续查

2026-11-30 使用真实 `qwen-max` 评测。基于已有来源优先级规则，26 题的同助手追加派单从 **7 次降到 4 次**，两版均覆盖 **26/26** 题。存在前后依赖的检索链路另做了测试。

## 26 题对照

| 指标 | 对照版 | 新版 |
| --- | ---: | ---: |
| 精确命中 | 25/26 | 25/26 |
| 覆盖 | 26/26 | 26/26 |
| 多派题数 | 1 | 1 |
| 漏派题数 | 0 | 0 |
| 有同助手追加派单的题数 | 5 | 4 |
| 同助手追加派单次数 | 7 | 4 |
| 总派单次数 | 42 | 39 |
| 执行异常 | 0 | 0 |

同助手追加次数按每题的「总派单次数减不同助手数」计算。这个数字也会计入有价值的续查。精确命中比较实际与标注的助手集合，覆盖要求实际集合包含标注。

- 对照版 `db2` 三次派给数据库，最后一次用假设表结构重问同一销售排行。新版只派了一次，把返回字段放在首次派单里。
- 对照版 `edge5` 除了知识库，还三次派给数据库。第二次重复查询上一季度药品销售，第三次再要求按品类筛选。新版将数据库需求放进一次派单。
- 新版的 `db3`、`db5`、`mix3`、`edge1` 仍有同助手追加派单。对照版在 `edge6` 多派通用助手，新版在 `edge1` 多派网络搜索，因此两版精确命中相同。

原始报告包括派单描述和耗时。[对照第 1 组](before-1.json) · [对照第 2 组](before-2.json) · [新版第 1 组](strong-1.json) · [新版第 2 组](strong-2.json)

## 需要保留的续查

测试任务先找公司销量第一的药品，再用拿到的药名查公告，最后用公告返回的批次号回查公司库存。题目省略药名和批次号，两个值分别由数据库和公告夹具返回。程序检查工具调用的顺序、传入参数和是否查到库存。

| 版本 | 查到目标库存 | 主助手派单 |
| --- | --- | --- |
| [对照版](dep-before.json) | 否 | 三次派单，缺少交接参数 |
| [合并派单规则初版](dep-after.json) | 否 | 三次派单，缺少交接参数 |
| [增加参数规则初版](dep-final.json) | 否 | 三次派单，缺少交接参数 |
| [新版复测一](dep-strong-1.json) | 是 | 四次派单，中间额外查了一次药品规格 |
| [新版复测二](dep-strong-2.json) | 是 | 三次派单，按预期依次执行 |
| [仅套用到上游的复测](dep-upstream.json) | 是 | 五次派单，首次仍并发错发依赖任务，后续带正确参数补查 |

DeepAgents 以派单描述初始化子助手的消息。对照版的派单只引用了“上一步”而未携带药名，新版要求把依赖任务放在后续调用批次，并写入已查到的实际值。

## 上游兼容性

在上游 `8263e95444fd7113557d299d8aa826f7011b1b12` 上单独套用三条新规则，又用同模型跑了 [8 道题的原样](up-before.json) 和 [补丁版](up-after.json)。覆盖从 8/8 降到 7/8，同助手追加派单从 1 次变为 2 次。补丁版在 `db5` 只派了网络搜索，漏掉标注要求的数据库。当前 fork 的来源优先级规则已在 [上游 PR #6](https://github.com/didilili/deepsearch-agents/pull/6) 提出。此次根据独立验证结果保留为 fork 改动。

## 逐题结果

DB 为数据库查询助手，Web 为网络搜索助手，KB 为 RAGFlow 助手。

| 题号 | 标注 | 对照派单 | 新版派单 | 追加调用（前 → 后） |
| --- | --- | --- | --- | --- |
| db1 | DB | DB | DB | 0 → 0 |
| db2 | DB | DB → DB → DB | DB | 2 → 0 |
| db3 | DB | DB | DB → DB | 0 → 1 |
| db4 | DB | DB | DB | 0 → 0 |
| db5 | DB | DB | DB → DB | 0 → 1 |
| db6 | DB | DB | DB | 0 → 0 |
| kb1 | KB | KB | KB | 0 → 0 |
| kb2 | KB | KB | KB | 0 → 0 |
| kb3 | KB | KB | KB | 0 → 0 |
| kb4 | KB | KB | KB | 0 → 0 |
| kb5 | KB | KB | KB | 0 → 0 |
| web1 | Web | Web | Web | 0 → 0 |
| web2 | Web | Web → Web | Web | 1 → 0 |
| web3 | Web | Web | Web | 0 → 0 |
| web4 | Web | Web | Web | 0 → 0 |
| web5 | Web | Web | Web | 0 → 0 |
| mix1 | Web、DB | Web → DB | Web → DB | 0 → 0 |
| mix2 | KB、Web | KB → Web | KB → Web | 0 → 0 |
| mix3 | KB、DB | KB → DB | KB → DB → KB | 0 → 1 |
| mix4 | KB、Web、DB | KB → Web → DB | KB → Web → DB | 0 → 0 |
| edge1 | DB | DB → DB | DB → DB → Web | 1 → 1 |
| edge2 | Web | Web | Web | 0 → 0 |
| edge3 | KB | KB | KB | 0 → 0 |
| edge4 | DB、Web | DB → Web → DB | DB → Web | 1 → 0 |
| edge5 | KB、DB | KB → DB → DB → DB | KB → DB | 2 → 0 |
| edge6 | Web、DB | Web → DB → general-purpose | Web → DB | 0 → 0 |

## 测试条件与复现

- Windows，Python 3.12.14。DeepAgents 0.5.7、LangChain 1.2.17、LangGraph 1.1.10、langchain-openai 1.2.1。主、子智能体使用 DashScope `qwen-max`，检索工具使用固定规则夹具。
- 对照版取自 `97faba3f148430c4e9c6e43509e3911b0222fa8d`，新版在该版本增加三条主智能体派单规则。[26 题题集](../../routing_questions.json)和各子智能体提示词保持一致。每题使用独立对话。每版分两组运行，各组内按题集顺序串行，每题限时 240 秒、图递归上限 40。
- 下面是按 LF 计算的 SHA-256。原始记录中的时间为本地 UTC+09:00。

| 输入 | SHA-256 |
| --- | --- |
| 26 题题集 | `6265ce71d7b9694c0d47b1949e490fb91b90bf9a4b8b1bee0e4b872fe820b630` |
| fork 对照版提示词 | `346af3c3cc5c016dbd9af51c180e91679f670e24e9df6b2d13d5737e16ee5342` |
| fork 新版提示词 | `3ee75c80fa02c28d3ad482a62976c343524e557a271fe9cd9a0a9bf446ccef03` |
| 上游补丁版提示词 | `42782bdf3186d65b0ce2fde51865a15f4af94cb88bce16aa49c551373f2120ee` |

在已安装依赖且配置了 `DASHSCOPE_API_KEY` 的 PowerShell 中运行。主评测使用同一脚本和两份工作区。续查脚本可用 `--prompt-file` 传入对照版的 `app/prompt/prompts.yml`。

```powershell
$env:OPENAI_API_KEY = $env:DASHSCOPE_API_KEY
$env:OPENAI_BASE_URL = 'https://dashscope.aliyuncs.com/compatible-mode/v1'
$env:LLM_QWEN_MAX = 'qwen-max'
$env:PYTHONUTF8 = '1'
python -m evals.routing_eval --tag repeat-repro-1 --recursion-limit 40 --timeout 240 --only db1,db3,db5,kb1,kb3,kb5,web2,web4,mix1,mix3,edge1,edge3,edge5
python -m evals.routing_eval --tag repeat-repro-2 --recursion-limit 40 --timeout 240 --only db2,db4,db6,kb2,kb4,web1,web3,web5,mix2,mix4,edge2,edge4,edge6
python -m evals.routing_followup_eval --tag dependent-followup-repro
```

重跑上游兼容性对照时，给同一个评测环境分别加载上游原始提示词和只增加三条派单规则的提示词。选题为 `db2,db3,db5,web2,web3,edge1,edge5,edge6`。
