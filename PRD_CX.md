# LangGraph Coding Workflow PRD（Alpha 对齐版）

## 1. 文档说明

### 1.1 项目名称

LangGraph Coding Workflow / LangGraph Coding Assistant

### 1.2 本次更新目的

- 更新时间：2026-04-05
- 本文档用于把 PRD 从“目标蓝图”更新为“与当前仓库实现对齐的 Alpha PRD”
- 重点不再是描述缺失的 planner/editor/verifier/router，而是明确：
  - 当前已经落地了什么
  - 当前仍不够强的地方
  - 下一阶段应如何迭代

### 1.3 项目定位

基于 LangGraph 构建本地 coding workflow，在不依赖 Claude Agent SDK 的前提下，为指定仓库提供：

- 仓库上下文扫描
- 结构化计划
- 受控 patch 编辑
- 审批式副作用执行
- 验证与有限恢复
- 结果总结与 trace 记录

### 1.4 当前阶段判断

当前仓库已经达到“workflow alpha”而非“聊天 agent 原型”：

- 主图、状态模型、审批恢复、patch 编辑、验证、诊断、路由均已落地
- 主要矛盾已经从“有没有”转为“规划是否足够智能、上下文是否足够强、验证是否足够安全、回放是否足够完整”

---

## 2. 当前产品快照

### 2.1 当前可运行能力

- 单一 CLI 入口，支持 `analyze`、`plan`、`edit` 三种模式
- 默认安全：`dry_run=True`、`allow_writes=False`、`allow_shell=False`
- 工作区路径边界约束
- 基于 interrupt 的审批与恢复
- 结构化 patch 应用与 diff 预览
- 验证命令 preset / override
- 失败诊断、重试路由与最终摘要
- memory / postgres checkpointer
- trace JSON 输出

### 2.2 当前主工作流

```text
START
  -> bootstrap
  -> context_scan
  -> context_select
       ├─[needs_more_context] -> context_scan
       └─[ready|maxed_out] -> planner
  -> plan_review
       ├─[needs_context] -> context_scan
       ├─[needs_replan] -> planner
       ├─[analyze_only|plan_only|failed] -> finish
       └─[ready|ready_proposal_only] -> policy_check
  -> policy_check
       ├─[awaiting_approval] -> approval_gate
       ├─[policy_denied] -> finish
       └─[policy_ready] -> editor
  -> approval_gate
       ├─[approval_granted] -> policy_check
       └─[cancelled] -> finish
  -> editor
       ├─[edit_failed] -> diagnose
       └─[edit_ready_for_verify] -> verifier
  -> verifier
       ├─[verification_failed] -> diagnose
       └─[verification_passed] -> finish
  -> diagnose
  -> router
       ├─[retry_edit] -> editor
       ├─[replan] -> planner
       ├─[recontext] -> context_scan
       └─[fail] -> finish
```

### 2.3 当前成熟度结论

- 已达成：安全边界、状态机闭环、审批恢复、最小 patch-first、最小验证闭环、最小测试覆盖
- 未达成：模型驱动规划、symbol-level context、严格验证 allowlist、执行回放分析、复杂自然语言改动能力

---

## 3. 当前已落地能力

### 3.1 CLI 与运行配置

当前 CLI 已支持：

- `--workspace-root`
- `--mode analyze|plan|edit`
- `--dry-run / --no-dry-run`
- `--allow-writes`
- `--allow-shell`
- `--verify-preset default|fast|none`
- `--verify-command`
- `--trace-path`
- `--thread-id`
- `--checkpointer memory|postgres`
- `--checkpoint-dsn`
- `--json`

`RunConfig` 已显式建模：

- `task_goal`
- `workspace_root`
- `mode`
- `dry_run`
- `allow_writes`
- `allow_shell`
- `trace_path`
- `verify_preset`
- `verification_profile`
- `verify_commands`
- `max_context_rounds`
- `max_plan_rounds`
- `max_retry_count`

### 3.2 State 与持久化

`GraphState` 已覆盖以下核心维度：

- 任务与运行标识：`run_id`、`thread_id`、`task_goal`、`mode`、`status`
- 执行策略：`dry_run`、`allow_writes`、`allow_shell`
- 上下文：`repo_summary`、`repo_map`、`selected_files`、`selected_file_snippets`
- 规划：`plan`、`plan_hash`、`plan_status`
- 编辑：`proposed_edits`、`applied_edits`
- 验证：`verification_results`
- 控制：`retry_count`、`last_diagnosis`、`last_route`、`failure_signature`
- 审批：`policy_flags`、`pending_approval`
- 输出：`final_summary`、`trace_events`

Checkpointer 已支持：

- `memory`
- `postgres`
- 使用同一 `thread_id` 的 interrupt/resume 恢复

### 3.3 轻量上下文扫描

当前 `context_scan` / `repo_map` 已实现：

- 顶层目录与顶层文件摘要
- 配置文件识别
- 测试目录识别
- 基于关键词、文件角色、文件片段的候选文件召回
- 多轮 context 扩展时提高候选数量上限

当前文件角色识别已支持：

- `source`
- `test`
- `docs`
- `config`
- `other`

### 3.4 结构化规划

当前 planner 已具备两条路径：

- 显式 patch 语法任务：直接产出可执行 patch 计划
- 模糊任务：产出 context-guided 的 proposal-only 计划

当前启发式 patch 语法支持：

- `replace ... with ... in ...`
- `change ... to ... in ...`
- `remove ... from ...`
- `append ... to ...`
- `prepend ... to ...`
- `write/create ... to ...`
- `insert ... before/after ... in ...`

此外已实现：

- 任务意图识别（docs / config / tests / refactor / bugfix / feature）
- 非行动输入过滤（如问候语）
- `edit` 模式中分析类请求的模式冲突识别
- 验证 preset 自动推断：docs 任务偏向 `none`，config/refactor 可走 `fast`

### 3.5 计划审查与收敛

`plan_review` 已实现：

- 非行动任务失败
- 模式冲突失败
- 缺少关键文件角色时回到 `context_scan`
- 非 dry-run 且计划不可执行时回到 `planner`
- dry-run 下允许 proposal-only 计划继续
- 超出 `context_round` / `plan_round` 预算后失败终止

### 3.6 策略检查与审批

`policy_check` 已实现：

- 目标路径与 patch 路径的 workspace 边界校验
- 验证命令风险检查
- 写权限与 shell 权限的显式审批请求
- 审批 payload 中携带：
  - `kind`
  - `message`
  - `requested_flags`
  - `task_goal`
  - `requested_commands`
  - `verification_policy`

`approval_gate` 已实现：

- approve / cancel
- 通过 JSON payload override 审批结果
- 审批后重新回到 `policy_check` 再次评估

### 3.7 Patch-first 编辑

当前编辑链路已实现：

- 按文件聚合 patch operations
- dry-run 生成 diff 预览但不写盘
- 非 dry-run 在允许写入时真正落盘
- 支持操作：
  - `replace_text`
  - `append_text`
  - `prepend_text`
  - `write_file`
  - `insert_before`
  - `insert_after`
- 对 patch context mismatch 做结构化失败返回

### 3.8 验证闭环

当前验证链路已实现：

- 默认命令集：`pytest`、`ruff check .`、`mypy wlanggraph`
- preset：`default` / `fast` / `none`
- CLI override
- dry-run 自动跳过验证并保留结构化结果
- 无 `allow_shell` 时阻断验证并返回结构化 blocked 结果
- 根据命令类型分类为 `test` / `lint` / `typecheck` / `custom`

### 3.9 诊断、路由与收敛

当前 diagnose/router 已实现：

- 基于编辑失败或验证失败的失败分类
- 稳定 failure signature
- repeated same failure 检测
- 路由：
  - 验证失败 -> `retry_edit`
  - patch 计划缺失 -> `replan`
  - patch context mismatch -> `recontext`
  - 其他 -> `fail`

### 3.10 可观测性与测试

当前 observability / tests 已具备：

- 节点级 trace event
- `--trace-path` JSON 落盘
- 关键测试覆盖：
  - `test_config.py`
  - `test_filesystem.py`
  - `test_patch_tool.py`
  - `test_planner.py`
  - `test_policy.py`
  - `test_repo_map.py`
  - `test_router.py`
  - `test_tool_interrupts.py`
  - `test_verifier.py`
  - `test_workflow.py`

---

## 4. 当前主要缺口

1. planner 仍是启发式规则系统  
   当前规划依赖正则和任务意图判断，尚未进入真正的模型驱动规划阶段。

2. 非精确任务在非 dry-run 下通常不可执行  
   对“update app tests”这类模糊请求，当前系统可给计划，但不能可靠产出可执行 patch。

3. analyze 模式与 plan 模式尚未形成明显产品分层  
   当前 `analyze` 仍沿用 planner 结果，缺少专门的分析报告 schema。

4. context 仍偏轻量  
   当前只有 repo 摘要、关键词召回和文件片段，不具备 symbol-level 理解、依赖图、调用链或跨文件引用分析。

5. verifier 的安全模型仍需加强  
   当前执行层仍使用 `shell=True`，风险控制主要依赖命令检查和审批，尚未形成严格 allowlist / preset runner / shell-free 执行层。

6. diagnose 仍偏粗粒度  
   当前分类主要基于状态和命令类型，尚未系统利用 stderr、returncode、patch 结果细节做更稳健诊断。

7. 可观测性仍停留在 trace 级别  
   已有 trace file，但还没有完整回放、失败聚类、历史 run 比较和人工复盘支持。

8. 仓库仍存在新旧实现并存  
   新架构位于 `config/state/context/nodes/tools/observability`；旧的 `wlanggraph/utils/*` 仍保留对话工具流、URL/blog 检索与工具级 interrupt 逻辑。

9. 架构蓝图与仓库文件仍有轻微偏差  
   旧文档中提到的 `prompts.py`、`tools/search.py`、`context/indexer.py` 等模块，当前仓库并未落地。

---

## 5. 产品目标

### 5.1 近期目标

在不破坏现有 workflow alpha 的前提下，把系统提升为“可持续迭代的 coding assistant alpha”：

- 保持默认安全
- 提升自然语言任务到结构化计划的质量
- 提升非 dry-run 可执行率
- 提升验证与诊断的稳定性
- 补齐回放与复盘能力

### 5.2 中期目标

- 引入模型辅助规划，但保留启发式 fallback
- 引入更强的 repo context / index 层
- 收敛 legacy utils，避免双轨架构长期并存
- 让 `analyze / plan / edit` 三种模式具备清晰产品语义

### 5.3 核心原则

1. 系统负责边界、执行与恢复，模型负责决策与计划
2. 默认安全，任何副作用必须显式授权
3. patch-first，尽量最小修改
4. 失败要可分类、可恢复、可终止
5. 以 state 驱动工作流，而不是以对话消息驱动
6. 在可测试性与智能性冲突时，优先保留可测试的底线实现

---

## 6. 目标用户与使用场景

### 6.1 目标用户

- 在本地仓库内做中小型修改的个人开发者
- 需要保留审批权、回滚感知和安全边界的 AI 辅助编码用户
- 愿意从“可审查工作流”而非“黑盒自动改代码”切入的团队

### 6.2 当前适合的场景

- 结构化 patch 任务
- 小范围 bug 修复
- 小范围测试调整
- 文档或配置更新
- dry-run 下的实施方案评审

### 6.3 当前不适合的场景

- 大范围跨模块重构
- 依赖深层语义理解的复杂改动
- 高风险 shell 自动化
- 复杂 multi-step repo mining
- 通用网页 agent / IDE 插件场景

---

## 7. 节点职责

### 7.1 `bootstrap`

- 规范化工作区
- 注入初始 policy flags
- 校验 workspace root 存在性

### 7.2 `context_scan`

- 读取 repo 摘要
- 选择候选文件
- 读取文件片段

### 7.3 `context_select`

- 判断上下文是否足够
- 管理 context 轮次收敛

### 7.4 `planner`

- 解析任务目标
- 生成结构化 plan
- 决定验证 preset 与计划风险

### 7.5 `plan_review`

- 判断计划是否可执行
- 选择 `needs_context` / `needs_replan` / `ready` / `failed`

### 7.6 `policy_check`

- 校验路径边界
- 评估验证命令安全性
- 生成审批请求

### 7.7 `approval_gate`

- 通过 interrupt 请求人工确认
- 根据 resume payload 更新权限

### 7.8 `editor`

- 生成 proposed edits
- 应用 patch plan
- 返回 diff 与写盘结果

### 7.9 `verifier`

- 运行或跳过验证
- 生成结构化 verification results

### 7.10 `diagnose`

- 归一化失败
- 生成 failure signature
- 检测 repeated same failure

### 7.11 `router`

- 基于失败类型决定 `retry_edit` / `replan` / `recontext` / `fail`

### 7.12 `finish`

- 汇总目标文件、变更、验证、诊断、剩余风险
- 生成最终可读 summary

---

## 8. 状态模型与协议

### 8.1 RunConfig

核心配置：

- 任务目标
- workspace root
- 运行模式
- dry-run / write / shell 权限
- 验证 preset / override
- 轮次与重试预算
- trace 输出位置

### 8.2 GraphState 字段分组

建议以后继续维持以下稳定分组：

- 运行元数据
- 策略与权限
- 上下文
- 规划
- 编辑
- 验证
- 诊断与路由
- 审批
- 输出与 trace

### 8.3 审批协议

当前主工作流使用统一的 policy approval payload，已验证字段包括：

- `kind`
- `message`
- `requested_flags`
- `task_goal`
- `requested_commands`
- `verification_policy`

后续若需要更细粒度审批，应在此 payload 基础上扩展，而不是再造一套独立协议。

---

## 9. 功能需求与当前状态

- FR-1 统一 CLI 入口：已落地。`cli.py` 已支持模式、权限、验证配置、trace、checkpoint、resume。
- FR-2 工作区安全边界：已落地。`filesystem.py` 会规范化路径并阻止越界访问。
- FR-3 轻量 repo context：已落地但能力有限。已支持候选文件召回与摘要，不支持 symbol-level index。
- FR-4 结构化计划生成：部分落地。已有结构化 `plan`，但规划逻辑仍是启发式规则。
- FR-5 计划审查与收敛：已落地。已支持 `needs_context`、`needs_replan`、`ready_proposal_only`、失败终止。
- FR-6 patch-first 编辑：已落地。支持多类结构化 patch operation、dry-run diff 和真实落盘。
- FR-7 写权限与 shell 审批：已落地。主工作流通过 `policy_check -> approval_gate` 管理。
- FR-8 验证闭环：部分落地。已有 preset / override / blocked / skipped / passed / failed，但执行策略仍偏宽松。
- FR-9 失败诊断：部分落地。已有分类与签名，但粒度仍粗。
- FR-10 重试路由：已落地。已具备 retry / replan / recontext / fail 的最小闭环。
- FR-11 持久化与恢复：已落地。memory / postgres checkpointer 和 interrupt resume 已通。
- FR-12 结果总结：已落地。`finish` 节点会汇总计划、修改、验证、失败原因与剩余风险。
- FR-13 自然语言可执行编辑计划：待增强。当前仅显式 patch 语法具有高可执行性。
- FR-14 专用 analyze 输出：待增强。当前 analyze 更像“只做到 plan_review 的 workflow”。
- FR-15 执行回放与历史分析：待增强。当前只有 trace file，没有 run replay 产品层能力。

---

## 10. 非功能要求

### 10.1 安全性

必须保持：

- 默认 `dry_run=True`
- 默认 `allow_writes=False`
- 默认 `allow_shell=False`
- 所有路径都受 `workspace_root` 限制
- 所有副作用都必须显式过策略与审批

### 10.2 可测试性

必须保持：

- planner 可单测
- patch tool 可单测
- policy / verifier / router 可单测
- workflow 主链路至少具备最小集成测试
- 引入模型能力后仍应保留 deterministic fallback

### 10.3 可观测性

当前要求：

- 每次 run 具有 `run_id`
- 每个关键节点产生 trace event
- 输出可写入 trace JSON

后续必须补齐：

- 回放
- 失败聚类
- 历史比较
- 敏感信息脱敏策略

### 10.4 可维护性

必须保持：

- 新主路径集中在 `config / state / context / nodes / tools / observability`
- 不再新增对 legacy `utils/*` 的依赖
- 文档、代码和测试中的模块边界保持一致

### 10.5 性能与平台兼容

- repo context 继续走轻量摘要路线
- 大文件读取仍需上限控制
- Windows / POSIX 路径处理都应继续受测
- 避免 import-time 重型初始化进入主 workflow 链路

---

## 11. 已确认的关键决策

1. 保持 LangGraph 作为编排层
2. 不引入 Claude Agent SDK
3. 保留单一 CLI 入口，由 `--mode` 区分行为
4. 继续以结构化 patch schema 为主，而不是直接执行原始自由格式 diff
5. 写权限与 shell 权限共用一套 interrupt/resume 审批框架
6. planner 进入 LLM 化之前，保留启发式 fallback 以保证测试稳定性
7. 默认验证命令保留 preset，并允许当前 run 级别的 CLI override
8. failure signature 优先追求稳定、可归类、可测试，而不是“尽量包含所有 stderr 文本”

---

## 12. 当前仓库映射

### 12.1 主路径

```text
wlanggraph/
├── agent.py
├── cli.py
├── config.py
├── planning.py
├── persistence.py
├── context/
│   └── repo_map.py
├── nodes/
│   ├── approval_gate.py
│   ├── bootstrap.py
│   ├── context_scan.py
│   ├── context_select.py
│   ├── diagnose.py
│   ├── editor.py
│   ├── finish.py
│   ├── planner.py
│   ├── plan_review.py
│   ├── policy_check.py
│   ├── router.py
│   └── verifier.py
├── observability/
│   └── logging.py
├── state/
│   └── schema.py
├── tools/
│   ├── filesystem.py
│   ├── patch.py
│   └── verify.py
└── utils/
    ├── prehandle.py
    ├── state.py
    ├── tool.py
    └── nodes.py
```

### 12.2 测试路径

```text
tests/
├── test_config.py
├── test_filesystem.py
├── test_patch_tool.py
├── test_planner.py
├── test_policy.py
├── test_repo_map.py
├── test_router.py
├── test_tool_interrupts.py
├── test_verifier.py
└── test_workflow.py
```

### 12.3 与旧蓝图的差异

当前应以仓库现状为准，而不是继续假设以下模块已经存在：

- `wlanggraph/prompts.py`
- `wlanggraph/tools/search.py`
- `wlanggraph/context/indexer.py`

此外需要明确：

- `planning.py` 目前承担了大量规划与任务解析逻辑
- `wlanggraph/utils/*` 仍保存早期工具流与检索逻辑，尚未完全退场

---

## 13. 下一阶段工作包

### WP-1 规划层升级为“结构化决策器”

目标：

- 引入模型辅助 planning
- 让模糊任务也能产出可审查、可执行的 edit plan
- 保留启发式 fallback

验收标准：

- 模糊任务在 dry-run 下稳定产出结构化 plan
- 一部分模糊任务在非 dry-run 下可产出可执行 patch plan
- planner 输出 schema 稳定、可测试

### WP-2 升级 context 与候选文件召回

目标：

- 增强 repo summary
- 增加 symbol-level / import-level 摘要接口
- 提升候选文件首轮命中率

验收标准：

- 相关文件在首轮 context 召回中的命中率提升
- 大文件与候选数量仍受预算约束
- `context_scan -> context_select` 的回环具有真实信息增量

### WP-3 强化 verifier 与 policy

目标：

- 减少 `shell=True` 依赖
- 引入更严格的 allowlist / preset runner
- 提升 custom command 的审批信息密度

验收标准：

- 验证命令来源清晰
- 未授权 custom command 不会静默执行
- shell 相关失败可被 diagnose 稳定识别

### WP-4 强化 diagnose / router 收敛能力

目标：

- 扩展 failure kind
- 引入“无进展失败”判定
- 提升路由因果清晰度

验收标准：

- 相同失败稳定聚类
- 无进展失败不会无限循环
- router 行为可用测试覆盖

### WP-5 补齐回放与运行分析

目标：

- 将 trace 从调试信息升级为执行记录
- 支持失败复盘与 run 历史对比
- 提供关键节点输入输出摘要

验收标准：

- 每次 run 可完整关联 `run_id` / `thread_id`
- 能复盘节点顺序、审批记录、验证结果与停机点
- 敏感信息默认脱敏

### WP-6 收敛 legacy utils 与文档

目标：

- 明确 `utils/*` 的保留或迁移策略
- 让 PRD、README、代码结构一致
- 逐步消除双轨实现

验收标准：

- 新功能不再依赖 legacy 模块
- 老测试迁移或被明确标记为兼容层测试
- 文档中的架构图与仓库路径一致

---

## 14. 里程碑

### Milestone 0：Workflow Alpha 基线

状态：已达成

标志：

- 主图闭环已存在
- 安全默认值已存在
- 审批恢复已存在
- patch / verify / diagnose / router 已打通

### Milestone 1：Alpha Hardening

状态：进行中

目标：

- 提升计划质量
- 强化验证安全
- 补齐更稳健的 failure signature
- 收敛 legacy 模块边界

### Milestone 2：Model-assisted Planning Alpha

状态：待开始

目标：

- 模型辅助 plan 生成
- 模糊任务的可执行率提升
- planner schema 稳定化

### Milestone 3：Richer Context Alpha

状态：待开始

目标：

- symbol-level 摘要
- 更好的候选文件召回
- 更高质量的 analyze 输出

### Milestone 4：Replay & Operations Alpha

状态：待开始

目标：

- 运行回放
- 失败复盘
- run 历史分析与可观测增强

---

## 15. 开放问题

1. planner 何时接入真实模型，以及如何保持 deterministic fallback？
2. verifier 是否应彻底移除 `shell=True`，改为受控 subprocess 参数执行？
3. `analyze` 模式是否需要独立于 `plan` 的输出 schema 与 finish summary？
4. `wlanggraph/utils/*` 是保留兼容层还是尽快迁移/下线？
5. failure signature 是否需要纳入更多 patch / stderr 归一化特征？
6. context 层下一步应先做 symbol 摘要，还是先做更强的关键词/路径召回？
7. custom verification command 的跨平台 quoting / escaping 应由谁负责？

---

## 16. 下一阶段 Alpha 退出标准

当以下条件满足时，可认为项目从“workflow alpha”进入“可持续迭代的 coding assistant alpha”：

1. 对中小型 Python 仓库，`analyze / plan / edit` 三种模式都可稳定运行
2. 对模糊自然语言任务，planner 能稳定产出可审查的结构化 plan
3. 至少一部分模糊编辑任务可在非 dry-run 下转化为可执行 patch plan
4. 非 dry-run 下，写权限与 shell 权限都必须经过明确审批
5. verifier 对 preset 与 custom command 的安全边界明确、可测试
6. repeated failure 与无进展失败都能被识别，避免无限回环
7. workflow、policy、patch、verifier、router 至少具备稳定的最小集成测试
8. 每个 run 都能输出清晰 summary，并能回放关键节点轨迹
9. 主流程不再依赖 legacy `utils/*`，或 legacy 层被明确隔离为兼容区域

达到上述标准后，本项目才可被视为一个真正可持续演进的本地 coding assistant，而不只是一个具备多节点的工作流 demo。
