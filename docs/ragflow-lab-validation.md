# RAGFlow 远端联调记录

2026-11-30。Windows 上编辑和运行深度研搜的 LangChain 工具，实验室 Linux 服务器用独立的 rootless Docker Compose 项目运行 RAGFlow 1.0.0。MySQL、Elasticsearch、S3 兼容对象存储、Kvrocks 和 NATS 使用独立容器及数据卷。仅 RAGFlow 的入口发布到服务器回环地址，本机用 SSH 本地转发访问。开发机上的模型网关接入百炼，只转发本次联调需要的问答和向量请求。

## 测试条件

| 项目 | 条件 |
| --- | --- |
| 入口 | Python 3.12.14、ragflow-sdk 0.25.2，经 `create_ask_delete.invoke` 调用 |
| 知识库 | 仓库内《2026数字人电商直播白皮书》第 3 页的提取文本，RAGFlow 通用解析器生成 2 个可检索文本块 |
| 模型 | 百炼 `qwen-max` 生成，`text-embedding-v3` 向量检索 |
| 问题 | 根据知识库白皮书第 3 页，京东推出的全新一代数字人大模型叫什么？只答模型名称。 |
| 判定 | 预期答案为 `JoyStreamer`，检查 SSE 是否含知识库引用。提问前确认临时会话存在，工具返回后按同一 ID 在 RAGFlow 中复查 |

## 结果

| 场景 | 观察 | 临时会话余留 |
| --- | --- | ---: |
| PR 初版对接 RAGFlow 1.0 | 旧的补全路径返回 HTTP 404，无法生成回答 | 0 |
| 兼容修复后正常提问 | 旧路径返回 HTTP 404 后复用同一会话调用统一补全路径。HTTP 200，返回 `JoyStreamer` 和引用 | 0 |
| 首个有效回答片段后注入客户端流中断 | 同样使用真实知识库、模型和会话 API。工具关闭响应，返回注入的流中断错误 | 0 |

RAGFlow 1.0 的 SSE 响应省略字符集。Python requests 按 Latin-1 读取时，含特定中文字符的帧会被拆坏。工具显式按 UTF-8 读取，并在旧端点返回 HTTP 404 时回退到统一会话端点。

本记录验证知识库工具的问答、引用和清理。完整的多智能体路由分数另见[二次开发说明](二次开发说明.md)。兼容修复和测试见[上游 PR #5](https://github.com/didilili/deepsearch-agents/pull/5)。
