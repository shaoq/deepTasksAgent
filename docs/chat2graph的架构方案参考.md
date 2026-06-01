Reasoning Engine 设计方案

1. 问题与动机

deepTasks 的基础框架（LangGraph + FastAPI + MCP + HITL）已搭建完成，但核心推理能力存在 7 个缺口：

# 缺口 现状 影响
1 意图识别无置信度分支 IntentResult.confidence 字段存在但从未检查 低质量输入直接进入规划，导致错误分解
2 任务分解 prompt 过于简单 15 行泛化指令，缺少推理链 分解质量不稳定，缺少意图推断→工具分配→拆分的思维过程
3 执行器仅单轮 ReAct 一次 LLM 调用 + 一次工具调用 + 一次总结 无法处理需要多轮观察-行动的复杂任务
4 任务失败无重试 max_retries 字段存在但未使用 临时性工具错误直接导致任务失败
5 任务无超时保护 timeout_seconds 字段存在但未强制执行 任务可能无限挂起
6 并行执行未实现 parallel_groups 字段存在但顺序遍历 独立任务无法并发，浪费时间
7 无质量评估 任务执行后直接 success/failed 无法区分"执行出错"、"输入有误"、"任务过复杂"三种不同失败原因
chat2graph 项目中有价值的设计思路可以解决上述问题，但其代码不可直接依赖（POC 已证实：包名冲突、强制 dbgpt 依赖、缺失模块）。因此采用借鉴思路、自研实现的策略。

2. 核心设计决策

2.1 单模型架构，不做模型分层

chat2graph 的 Thinker-Actor 双模型是为执行阶段的迭代工具调用设计的。但：

分解阶段是一次性推理（输入意图→输出子任务列表），不需要多轮对话
评估阶段是一次性判断（输入结果→输出状态），也不需要多轮对话
执行阶段需要迭代，但单模型 while 循环即可——Claude 本身具备"先思考再行动"的能力

全程一个模型，三种角色靠 prompt 区分，不需要模型分层。

2.2 结构化输出替代正则提取

chat2graph 使用 <decomposition>JSON</decomposition> 标签 + 正则提取 LLM 输出，在输出格式偏差时容易失败。改用 with_structured_output(Pydantic) 利用 API 的 tool_use 强制结构化输出，可靠性更高，且无需手写解析逻辑。

2.3 4 级状态评估替代二值判断

当前 success/failed 过于简单。引入 chat2graph 的 4 级状态机，每种状态对应不同的路由决策：

状态 含义 路由
SUCCESS 任务完成且质量可接受 继续下一个任务
EXECUTION_ERROR 执行过程有缺陷（幻觉、逻辑矛盾、工具失败） 重试当前任务，附加 lesson
INPUT_DATA_ERROR 上游输入有问题（缺失、格式错、不完整） 回溯重跑当前任务+前驱任务
JOB_TOO_COMPLICATED_ERROR 任务超出 LLM 能力，需拆得更细 重新分解当前任务为更小子任务
优先级从高到低：EXECUTION_ERROR > INPUT_DATA_ERROR > JOB_TOO_COMPLICATED_ERROR > SUCCESS。评估 prompt 要求 LLM 按优先级从高到低判断，只有确认没有更高优先级问题时才赋值低优先级状态。

2.4 迭代 ReAct 循环

当前执行器只做一轮工具调用。改为 while 循环：

for round in range(max_rounds):
    response = LLM(messages)
    if 无工具调用:
        break  # LLM 认为任务完成
    执行工具, 追加 ToolMessage
    # 继续下一轮

不需要 chat2graph 的 Thinker-Actor 角色分离，单模型在每轮看到工具结果后自主决定下一步。

2.5 评估作为独立节点

评估是独立的决策步骤，有 4 种路由出口。作为独立 LangGraph 节点：
与执行逻辑解耦，可独立测试
路由逻辑清晰可见
可通过配置开关跳过（enable_evaluator: false 时直接走 success 路径）

2.6 重分解通过回到 planning 节点实现

JOB_TOO_COMPLICATED 时不新建节点，复用现有 planning 节点。将 lesson 注入 state，planning prompt 中加入教训信息。max_redecompose_cycles（默认 3）防止无限循环。

2.7 INPUT_DATA_ERROR 回溯限制 1 次

chat2graph 的实现中，I NPUT_DATA_ERROR 回溯可能导致死循环。限制为 1 次，回溯后仍为 INPUT_DATA_ERROR 则降级为 EXECUTION_ERROR 处理。

3. 从 chat2graph 借鉴什么

chat2graph 资产 借鉴方式 说明
JOB_DECOMPOSITION_PROMPT（94 行） 移植 prompt 结构，适配字段名 保留"意图推断→工具分配→子任务拆分"三步推理链，assigned_expert → tool_hints，移除 language
EVAL_OPERATION_INSTRUCTION_PROMPT（71 行） 移植 4 级状态定义和优先级规则 输出格式从 <deliverable> 改为 Pydantic schema
WorkflowStatus 4 状态机 直接采用枚举定义 SUCCESS / EXECUTION_ERROR / INPUT_DATA_ERROR / JOB_TOO_COMPLICATED_ERROR
life_cycle 重分解机制 重新实现，适配 LangGraph JOB_TOO_COMPLICATED → 回到 planning 节点，附 lesson
INPUT_DATA_ERROR 回溯机制 重新实现，限制 1 次 回溯前驱 + 当前任务，附 lesson
Thinker-Actor 双模型对话 不借鉴 分解和评估是一次性推理，不需要多轮对话
parse_jsons() 正则提取 不借鉴 用 with_structured_output 替代
DualModelReasoner 20 轮循环 不借鉴 执行阶段用单模型迭代 ReAct 循环
DIKW 记忆体系 不在范围 当前不需要
Toolkit 图推荐 不需要 deepTasks 已有 MCP ToolManager
自动 workflow 生成 不需要 chat2graph 自己也是 alpha
4. 改造后的图结构

[START] → [intent_recognition] → [intent_approval] ─┐
                                                     │
         ┌──(reject)── END ◄────────────────────────┤
         │                                           │
         │  (retry w/ clarification)                 │ (approve)
         │      当 confidence < 0.6                  │
         └──────┘                                    v
                                    ┌──────────────────────────┐
                         ┌──(3)─────│      task_planning       │◄── JOB_TOO_COMPLICATED
                         │          │  (TaskDecomposer)        │    (重分解, max 3 次)
                         │          └──────────┬───────────────┘
                         │                     v
                         │            [plan_approval] ─┐
                         │                           │
                         │  (reject) ── END ◄────────┤
                         │                           │ (approve)
                         │                     ┌─────┘
                         │                     v
                         │     ┌──────────────────────────────┐
                         │     │    execution_supervisor      │
                         │     │  (parallel_groups 并行调度)   │
                         │     └──────────┬───────────────────┘
                         │                v
                         │     ┌──────────────────────────────┐
                         │     │       task_executor          │
                         │     │  (迭代 ReAct 循环)           │
                         │     └──────────┬───────────────────┘
                         │                v
                         │     ┌──────────────────────────────┐
                         │     │         evaluator            │
                         │     │  (4 级状态 LLM 评估)         │
                         │     └──────────┬───────────────────┘
                         │                │
              ┌──────────┼───────┬────────┤
              v          v       v        v
          SUCCESS   EXECUTION  INPUT    JOB_TOO
                     _ERROR    _DATA    COMPLICATED
                                _ERROR     _ERROR
              │          │       │        │
              │       (重试,    (回溯     (3)
              │       max N)   前驱,     重分解
              │          │     max 1)      │
              v          v       │        │
         next_task   task_     重新执行   │
                     executor  前驱任务   │

5. 补全的 6 个缺失功能

功能 实现方式 对应 chat2graph 机制
confidence 阈值分支 intent 节点检查 confidence < 0.6，生成澄清问题路由回 intent chat2graph 无对应，deepTasks 独有
任务重试 evaluator 判定 EXECUTION_ERROR 后重试，受 max_retries 限制 Expert 重试（MAX_RETRY_COUNT = 3）
超时强制 asyncio.wait_for 包裹任务执行 chat2graph 无对应，deepTasks 独有
并行执行 asyncio.gather 按 parallel_groups 并发 Leader.execute_job_graph 的 ThreadPoolExecutor
完整 ReAct 循环 while 循环直到无工具调用或达上限 DualModelReasoner 的 Thinker-Actor 循环
质量评估 evaluator 节点 4 级状态判断 EvalOperator 的 4 级评估
6. 风险与缓解

风险 缓解措施
Prompt 移植后质量下降 with_structured_output 比正则提取更可靠；保留推理链结构仅适配字段名
4 级评估误判 评估 prompt 定义了优先级顺序；重试机制兜底；可配置关闭评估
迭代 ReAct token 消耗增加 max_reasoning_rounds 上限（默认 20）+ timeout_seconds 强制超时
重分解无改善 max_redecompose_cycles = 3 上限 + lesson 累积；最终降级为失败
INPUT_DATA_ERROR 回溯死循环 限制 1 次回溯；降级为 EXECUTION_ERROR
并行执行并发 bug parallel_groups 在分解时预定义；使用 asyncio.TaskGroup
7. 不做什么

不引入 chat2graph 代码依赖
不实现双模型 Actor/Thinker 架构
不实现 DIKW 四层记忆体系
不实现 Toolkit 图推荐
不实现自动 workflow 生成
不改变 LangGraph StateGraph 整体架构
不改变 API 接口契约（仅扩展 TaskResult.status 枚举值）
