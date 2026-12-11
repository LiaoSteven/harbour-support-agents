# Harbour Support Agents 学习手册

用一个客服问题演练图编排、MCP 工具、鉴权、短期记忆、超时、SSE 和审计。业务数据来自固定的虚构客户与订单。默认使用规则路由，启动不需要外部模型。

```mermaid
flowchart TD
    A[FastAPI 验证令牌并绑定账户] --> M[读取账户下的会话记忆]
    M --> R[路由 Agent]
    R --> O[订单专员]
    R --> P[政策专员]
    O --> OM[只读 MCP 订单工具]
    P --> PM[只读 MCP 政策工具]
    OM --> G[证据审查]
    PM --> G
    G --> S[通过 SSE 送回回答和状态]
```

## 1. 跑通一条复合请求

按 [README](../README.md) 启动。选 Alice 和 **Order + refund**。右侧 trace 应显示 Router、两个 MCP 回执和 Evidence review。两个专员并行，谁先返回可以不同。订单状态和退款政策有各自的来源。

读 [api.py](../support_agents/api.py) 的 `POST /api/runs`。浏览器提交客户话术和会话 UUID。服务端通过已签名令牌确定账户。SSE 用 `started → routed → receipt → reviewed → done` 传递状态，超时与异常有明确事件类型。

## 2. 明确 LangGraph 节点职责和合流规则

读 [workflow.py](../support_agents/workflow.py) 的 `State` 和 `build_graph`。Router 识别所需角色，两个节点分别验证各自的输入和回执。没有被选中的专员跳过工具调用。显式 join 等两条分支完成之后进入 review，避免一个专员先完成就提前出最终回复。

可选模型只分类为订单查询、退款政策或配送政策。规则能在模型错误时接管，模型输出无法任意指定工具名、账户或执行动作。练习时构造一个只问政策的案例，确认订单专员没有工具回执。 [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/use-graph-api)

## 3. 跟进一笔实际工具调用

读 [tools.py](../support_agents/tools.py)。客户端经 stdio 启动固定模块，初始化 MCP session，调用已知工具，并用 [contracts.py](../support_agents/contracts.py) 的结果模型校验结构。读 [mcp_server.py](../support_agents/mcp_server.py) 中的账户和订单联合查找。

以 Alice 查询 HBR-2099，再查询随手写的不存在单号，比较两个结果。工具返回统一的未找到，浏览器看不到其他账户的订单状态。流程只有只读权限。若未来增加写操作，需要服务端权限检查、明确确认、幂等键和审计，不能依赖模型拒绝执行。 [MCP 服务端开发文档](https://modelcontextprotocol.io/docs/develop/build-server)

## 4. 记忆按账户和会话一起隔离

连续播放 **Order + refund**、**Follow-up**。点 **New session** 再试一次。读 [memory.py](../support_agents/memory.py)。Redis key 由账户和会话 UUID 组成，只存最近一条已验证的订单，30 分钟过期。单进程模式另有一个最多 256 条的本地缓存；进程重启后该缓存消失。

完成一次验证后用看似订单号的无效编号询问。系统会要求提供正确编号。只有无显式编号的回指才读会话记忆。后端对同账户同会话限制为一个在途请求，并在发送订单回执前存储验证结果，防止响应顺序覆盖记忆。

## 5. 验证失败与流式观察

原生运行前在 PowerShell 设置 `$env:SUPPORT_TOOL_TIMEOUT = '0.01'`，启动后重跑复合请求。确认超时提示、降级状态、人工转介提示及 run ID。用默认的 8 秒设置恢复正常测试。若一个专员失败，证据审查仍保留另一个专员的已校验结果。转介提示由界面展示，业务团队可以按自己的流程接入工单。

读 `data/audit.jsonl` 中对应的 run ID，核对事件类型、时间和耗时。审计不存完整消息、订单号或回执正文。服务限制每个进程同时四个运行，并给满额的客户端返回 429。如果要多进程部署，需要将准入与会话串行化迁移到共享层。

## 6. 复验和面试复述

- 运行 `python -m unittest discover -s tests -v`。测试走真实 API、LangGraph、MCP 子进程和 SSE。设置 `SUPPORT_TEST_REDIS_URL` 后另测重建应用实例后的 Redis 回忆。
- 默认部署监听本机。设置 `SUPPORT_DEMO=0` 和两个强密码可替换演示凭据，`SUPPORT_SIGNING_KEY` 可配置固定签名。线上仍需 SSO、全局限流、集中日志和可观测性。
- 首轮讲「为什么用工作流约束模型」，再用复合案例讲「路由、工具边界和证据门禁」。如果面试官向下追问，把流式输出和 MCP stdio 区分开，前者发给浏览器，后者连接本地工具。
- 日志指标可直接从 run trace 核对。若要描述延迟改善，先定义负载、并发量和比较基线，再做真实测量。
