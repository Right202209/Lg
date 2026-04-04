# LangGraph Coding Assistant PRD

## 1. 文档概述

### 1.1 项目名称

LangGraph Coding Assistant

### 1.2 项目定位

基于 LangGraph 构建一个类似 Claude Code 的本地 coding assistant，在**不依赖 Claude Agent SDK** 的前提下，为指定代码仓库提供：

- 仓库理解
- 结构化规划
- 受控编辑
- 自动验证
- 有限重试
- 结果总结

### 1.3 目标转变

项目当前已具备 LangGraph 对话式 agent、CLI、checkpoint 持久化、基于 interrupt 的审批与恢复等基础能力，但整体仍偏向“聊天模型 + 工具调用”。本阶段目标是将其升级为**任务驱动、状态驱动、可恢复、可验证的代码工作流系统**。

---

## 2. 背景与现状

### 2.1 已有能力

当前仓库已具备以下基础能力：

- 基于 LangGraph 的主流程编排
- CLI 交互入口，支持 thread_id 复用与会话清理
- checkpoint 抽象，支持 memory 与 postgres
- 基于 interrupt 的工具审批与恢复执行机制
- 基础文件工具（创建目录、写文件）
- 简单检索能力（博客检索、URL 解析）
- 最小测试样例（覆盖 write_file 的审批中断与恢复）

### 2.2 当前主要问题

当前系统仍存在以下结构性缺口：

- 主流程仍然偏向 `llm -> tool -> llm` 的简单循环
- 缺少 repo map 与上下文检索层
- 缺少显式 planner 节点
- 缺少 patch-first 的 editor 节点
- 缺少 verifier 节点与验证闭环
- 缺少支持 retry / fail / finish 的 router 节点
- 缺少统一运行配置对象，如 `workspace_root`、`dry_run`、`allow_writes`
- 当前状态模型过薄，仍以 `messages` 驱动为主
- 缺少系统化测试框架与更完整的可观测性设计

### 2.3 产品机会

最合理的演进路径不是推倒重做，而是在现有 CLI、checkpoint、interrupt 审批基础上，补齐：

- context
- planning
- policy
- edit
- verify
- diagnose / route

从而形成完整的任务执行闭环。

---

## 3. 产品目标

### 3.1 核心目标

构建一个可在指定工作区内安全运行的 LangGraph coding assistant，支持：

1. 理解代码仓库结构
2. 基于任务生成结构化计划
3. 对目标文件进行最小必要修改
4. 修改后执行验证命令
5. 在失败时进行有限次自动恢复
6. 输出清晰的执行总结

### 3.2 成功标准

系统完成后应满足：

- 默认仅在指定 `workspace_root` 内操作
- 默认安全：`dry_run = true`、`allow_writes = false`、`allow_shell = false`
- 支持 `plan -> edit -> verify -> diagnose -> route` 闭环
- 优先生成并应用 patch，而不是整文件覆盖
- 支持 interrupt 审批与同一 thread state 下的恢复
- 支持最小可用的单元测试与集成测试
- 支持结构化日志与可观测执行记录

### 3.3 核心原则

1. **系统负责边界与执行，LLM 负责决策与计划**
2. **默认安全，显式授权后才允许副作用**
3. **patch-first，尽量最小修改**
4. **失败要可分类、可恢复、可终止**
5. **以 state 驱动系统，而不是以 messages 驱动系统**

---

## 4. 非目标

本阶段不做以下内容：

- 多用户协作平台
- IDE 插件
- 云端任务调度
- 自动执行高风险 shell 命令
- 大规模代码索引服务
- 通用网页 Agent
- 远程仓库托管集成
- 实时代码补全
- 大模型训练或微调

---

## 5. 目标用户与使用场景

### 5.1 目标用户

- 希望在本地仓库中使用 AI 辅助改代码的开发者
- 需要保留审批权和安全边界的个人开发环境用户

### 5.2 使用场景

- 修复小范围 bug
- 新增或修改测试
- 更新配置文件
- 小范围重构
- 先分析仓库，再给出实施计划
- 在 dry-run 模式下只输出拟议修改和验证方案

---

## 6. 核心用户故事

1. **仓库理解**  
   作为开发者，我希望 agent 在修改前先理解仓库结构与相关文件，而不是盲目写文件。

2. **结构化计划**  
   作为开发者，我希望 agent 在执行前给出明确计划，包括目标文件、修改理由和验证步骤。

3. **受控编辑**  
   作为开发者，我希望 agent 优先以 patch 的方式做小范围修改，并且修改范围受策略限制。

4. **审批与恢复**  
   作为开发者，我希望对关键写操作和高风险执行进行审批，并能在中断后恢复任务。

5. **自动验证**  
   作为开发者，我希望 agent 在修改后自动运行测试或静态检查，并根据结果决定是否重试。

6. **结果总结**  
   作为开发者，我希望 agent 在完成后输出简洁可读的总结，包括改了什么、验证了什么、还剩什么风险。

---

## 7. 产品范围

### 7.1 In Scope

- LangGraph 编排的 coding workflow
- 本地 CLI 任务入口
- 工作区沙箱
- repo map 与上下文检索
- planning / review / policy / editing / verifying / diagnose / routing 节点
- patch 工具与文件工具
- 测试、lint、type-check 验证能力
- checkpoint 与 interrupt 恢复
- 结构化日志与运行记录

### 7.2 Out of Scope

- GUI 界面
- 远程仓库托管集成
- 实时代码补全
- 通用网页自动化
- 大规模分布式索引服务

---

## 8. 系统工作流设计

### 8.1 目标图

系统主图定义如下：

```text
START
  -> bootstrap
  -> context_scan
  -> context_select
       ├─[上下文不足]──────────────┐
       └─[上下文足够] -> planner  │
                                   │
  -> plan_review                   │
       ├─[需要更多上下文] -> context_scan ┘
       ├─[计划需要重写] -> planner
       ├─[只分析 / 只出计划] -> finish
       └─[计划可执行] -> policy_check

  -> approval_gate
       ├─[override policy] -> policy_check
       ├─[approved] -> editor
       └─[cancelled] -> finish

  -> editor
       ├─[patch 失败] -> diagnose
       └─[编辑成功] -> verifier

  -> verifier
       ├─[验证通过] -> finish
       └─[验证失败] -> diagnose

  -> diagnose
       -> router

  -> router
       ├─[retry_edit] -> editor
       ├─[replan] -> planner
       ├─[recontext] -> context_scan
       └─[fail] -> finish
```

### 8.2 设计目标

这张图相比线性流程新增了三类回环：

1. **上下文补全环**  
   `context_scan -> context_select -> context_scan`  
   用于上下文不足时扩大检索范围。

2. **计划修正环**  
   `planner -> plan_review -> planner / context_scan`  
   用于计划质量不足或上下文覆盖不足时收敛到可执行计划。

3. **执行恢复环**  
   `editor / verifier -> diagnose -> router -> editor / planner / context_scan`  
   用于 patch 失败、验证失败或目标文件选错时进行分类恢复。

### 8.3 工作模式

系统支持三种模式：

- `analyze`：只理解仓库并输出分析
- `plan`：理解仓库并输出计划，不执行编辑
- `edit`：完整执行 `plan -> edit -> verify` 闭环

---

## 9. 节点职责定义

### 9.1 bootstrap

职责：

- 初始化 `run_id`
- 规范化 `workspace_root`
- 注入运行配置与默认策略
- 初始化状态与计数器

不负责：

- 检索
- 规划
- 编辑

### 9.2 context_scan

职责：

- 构建 repo map
- 识别顶层目录、配置文件、测试目录
- 初步召回与任务相关的候选文件
- 读取文件片段

### 9.3 context_select

职责：

- 判断当前上下文是否足够支撑规划
- 判断是否需要扩大检索范围
- 限制 context 回环次数

### 9.4 planner

职责：

- 基于任务目标与当前上下文生成结构化计划

要求：

- 只输出结构化 plan
- 不执行任何副作用操作

### 9.5 plan_review

职责：

- 检查 plan 是否完整、可执行、与当前上下文一致
- 判断是否需要 replan 或 recontext
- 支持“只出计划不执行”的模式

### 9.6 policy_check

职责：

- 校验路径是否越界
- 校验当前策略是否允许写入 / shell
- 校验计划是否超出风险阈值
- 决定是否进入审批流程

### 9.7 approval_gate

职责：

- 承接 interrupt 审批
- 支持 approve / cancel / override policy
- 审批后的策略变更必须重新进入 `policy_check`

### 9.8 editor

职责：

- 基于 plan 生成 patch
- 应用 patch
- 记录拟议变更与已应用变更

要求：

- 优先 patch-first
- dry-run 模式下仅生成拟议变更，不落盘

### 9.9 verifier

职责：

- 执行验证命令
- 收集并结构化记录验证结果

默认支持：

- `pytest`
- `ruff check .`
- `mypy wlanggraph`

### 9.10 diagnose

职责：

- 诊断失败原因
- 生成失败签名
- 决定推荐恢复动作

最小失败分类：

- `patch_generation_failed`
- `patch_context_mismatch`
- `test_failed`
- `lint_failed`
- `typecheck_failed`
- `policy_denied`
- `path_out_of_bounds`
- `shell_not_allowed`
- `repeated_same_failure`

### 9.11 router

职责：

- 根据失败分类、重试次数、重复失败情况选择下一跳：
  - `retry_edit`
  - `replan`
  - `recontext`
  - `fail`

### 9.12 finish

职责：

- 输出执行总结
- 支持 completed / failed / cancelled / plan-only 四种结束类型

---

## 10. 状态模型需求

建议引入显式 `GraphState`，至少包含：

### 10.1 基础字段

- `run_id`
- `thread_id`
- `task_goal`
- `mode`
- `status`

### 10.2 环境字段

- `workspace_root`

### 10.3 上下文字段

- `repo_summary`
- `selected_files`
- `selected_file_snippets`
- `context_round`
- `context_status`
- `selected_files_hash`

### 10.4 规划字段

- `plan`
- `plan_round`
- `plan_status`
- `plan_hash`

### 10.5 编辑字段

- `proposed_edits`
- `applied_edits`
- `edit_round`

### 10.6 验证字段

- `verification_results`
- `verify_round`

### 10.7 控制字段

- `retry_count`
- `last_diagnosis`
- `last_route`
- `failure_signature`
- `same_failure_count`

### 10.8 安全与审批字段

- `policy_flags`
- `pending_approval`

### 10.9 输出字段

- `final_summary`
- `messages`

---

## 11. 功能需求

### FR-1 统一 CLI 任务入口

系统应提供统一 CLI 入口，支持：

- 指定任务内容
- 指定 `workspace_root`
- 指定 `mode`
- 指定 `dry_run`
- 显式开启写权限
- 显式开启 shell 权限
- 指定 trace / log 输出位置
- 指定 checkpoint 后端

### FR-2 工作区安全边界

所有文件读写、目录创建、patch 应用、shell 执行都必须：

- 对路径做规范化
- 校验路径位于 `workspace_root` 内
- 越界时立即拒绝

### FR-3 仓库上下文构建

系统应在执行前构建轻量 repo context，至少包括：

- 顶层目录与关键模块摘要
- 配置文件识别
- 测试目录识别
- 与任务关键词相关的候选文件
- 文件片段级上下文

### FR-4 结构化计划生成

系统应输出结构化计划，包含：

- 任务目标
- 假设与限制
- 目标文件
- 计划修改项
- 验证步骤
- 风险级别

### FR-5 计划审查与收敛

系统应在计划执行前检查：

- 计划完整性
- 计划是否与上下文一致
- 是否需要 replan / recontext
- 是否为“只出计划”模式

### FR-6 受控编辑

系统应优先使用 patch 工具进行修改，并支持：

- 读取目标文件
- 生成最小差异修改
- 记录拟议变更
- 记录已应用变更
- patch 失败时显式报错

### FR-7 写操作审批

系统应对写操作提供审批机制：

- 默认可读不可写
- 写入前可中断审批
- 支持 approve / cancel / policy override
- 恢复时必须复用同一 thread state

### FR-8 验证闭环

系统应在编辑后执行验证，至少支持：

- `pytest`
- `ruff check .`
- `mypy wlanggraph`

验证结果需结构化记录，并传递给 diagnose / router 用于决策。

### FR-9 失败诊断

系统应对失败进行结构化分类，并支持：

- 失败签名生成
- 重复失败检测
- 给出推荐恢复动作

### FR-10 重试路由

系统应支持有限次自动恢复，并满足：

- 有明确失败原因才允许重试
- 达到重试上限即结束
- 同类失败重复出现时停止循环
- 可根据失败类型回 `editor`、`planner` 或 `context_scan`

### FR-11 持久化与恢复

系统应支持：

- memory checkpointer
- postgres checkpointer
- interrupt 后恢复执行
- 保留线程级上下文

### FR-12 结果总结

系统完成后应输出：

- 修改了哪些文件
- 主要变更点
- 运行了哪些验证
- 是否全部通过
- 剩余风险或人工确认项
- 若失败，失败原因与停机位置

---

## 12. 非功能需求

### NFR-1 安全性

- 默认 `dry_run = true`
- 默认 `allow_writes = false`
- 默认 `allow_shell = false`
- 所有副作用操作必须在策略允许后执行

### NFR-2 可测试性

- 关键模块必须支持单元测试
- 复杂工作流必须支持集成测试
- 测试尽量避免依赖真实外部 API
- planner / diagnose / router 输出可 mock

### NFR-3 可观测性

- 每次运行应有 `run_id`
- 应记录节点切换、工具调用、修改文件、验证结果
- 日志不记录密钥和完整敏感内容
- 支持失败回放与执行复盘

### NFR-4 可维护性

- 按职责拆分模块
- state schema 明确
- prompt 与节点逻辑解耦
- 工具函数尽量纯函数化

### NFR-5 性能

- 不在 import 时执行网络抓取或重计算
- repo context 以轻量摘要为主
- 大文件读取需限制字节数与片段数
- 限制 context / replan / retry 次数，避免无穷回环

---

## 13. 核心策略

### 13.1 最小修改策略

- 优先 patch
- 尽量单文件、小范围修改
- 超过阈值时拒绝执行

### 13.2 Fail-fast 策略

以下情况直接失败：

- 路径越界
- 未授权写入
- patch 无法定位且不可恢复
- 验证失败且错误无变化
- 需要 shell 但当前未授权
- context / plan / retry 超出上限

### 13.3 Dry-run 策略

在 `dry_run` 下：

- 允许理解仓库
- 允许生成计划
- 允许生成拟议变更
- 不允许真实落盘
- 不允许执行副作用 shell 命令

### 13.4 收敛策略

为避免无穷回环，至少要求：

- `context_round` 上限：2
- `plan_round` 上限：2
- `retry_count` 上限：2~3
- `same_failure_count` 超过阈值时必须升级或终止

---

## 14. 验证策略

### 14.1 结构验证

- 文件是否存在
- patch 是否成功应用
- 目标文件是否被修改

### 14.2 静态验证

- `ruff check .`
- `mypy wlanggraph`

### 14.3 行为验证

- `pytest`
- 定向测试文件执行

### 14.4 失败诊断映射

- patch 失败：优先 `replan` 或 `recontext`
- lint / mypy 失败：优先 `retry_edit`
- 测试失败：视错误特征选择 `retry_edit` 或 `replan`
- 路径 / 权限错误：直接 fail

---

## 15. 信息架构与模块规划

建议目录结构如下：

```text
wlanggraph/
├── agent.py
├── cli.py
├── config.py
├── prompts.py
├── persistence.py
├── state/
│   └── schema.py
├── nodes/
│   ├── bootstrap.py
│   ├── context_scan.py
│   ├── context_select.py
│   ├── planner.py
│   ├── plan_review.py
│   ├── policy_check.py
│   ├── approval_gate.py
│   ├── editor.py
│   ├── verifier.py
│   ├── diagnose.py
│   ├── router.py
│   └── finish.py
├── tools/
│   ├── filesystem.py
│   ├── search.py
│   ├── patch.py
│   └── verify.py
├── context/
│   ├── repo_map.py
│   └── indexer.py
└── observability/
    └── logging.py
```

---

## 16. 里程碑规划

### Milestone 1：安全基础版

交付内容：

- `config.py`
- 安全 CLI 参数
- workspace sandbox
- GraphState 初版
- 基础测试框架

验收标准：

- 支持 dry-run
- 所有文件操作受 `workspace_root` 限制
- 未授权写入会被拒绝

### Milestone 2：仓库理解与计划版

交付内容：

- repo map
- `context_scan` / `context_select`
- `planner`
- `plan_review`
- prompts 拆分

验收标准：

- 可以输出仓库摘要
- 可以生成结构化计划
- 可以判断上下文是否足够
- 未授权时不执行编辑

### Milestone 3：受控编辑与审批版

交付内容：

- filesystem / search / patch 工具
- `policy_check`
- `approval_gate`
- `editor`

验收标准：

- 可以完成小范围 patch 编辑
- patch 失败可显式报错
- dry-run 不落盘
- 审批后可恢复执行

### Milestone 4：验证闭环版

交付内容：

- `verifier`
- `diagnose`
- `router`
- structured logging
- 集成测试

验收标准：

- 支持 `plan -> edit -> verify`
- 验证失败可分类
- 可根据失败类型回 `editor` / `planner` / `context_scan`
- 执行过程可追踪

### Milestone 5：稳定性与复盘版

交付内容：

- 失败签名与重复失败检测
- 执行回放
- 更细粒度日志
- 更完善的单元 / 集成测试

验收标准：

- 同类失败不会无限循环
- 失败原因可复盘
- 路由行为可测试

---

## 17. 测试要求

### 17.1 单元测试

至少覆盖：

- 配置解析
- 路径沙箱
- 文件读取限制
- patch 成功与失败
- planner 输出结构
- plan_review 状态流转
- router 状态流转
- diagnose 分类逻辑
- 审批恢复逻辑

### 17.2 集成测试

至少覆盖：

- `context_scan -> planner -> plan_review` happy path
- `plan_review -> context_scan` 回环
- `policy_check -> approval_gate -> policy_check` 回环
- `editor -> verifier -> diagnose -> router -> editor` 回环
- verifier 失败后 replan
- 越界写入拒绝
- dry-run 不落盘

---

## 18. 风险与依赖

### 18.1 主要风险

- 当前实现仍可能存在 import-time 副作用
- prompt 与工具定义耦合较深
- patch-first 实现复杂度高于预期
- shell 验证引入后风险显著上升
- 真实模型输出不稳定会影响测试可靠性
- 多回环图若无收敛策略，容易产生死循环

### 18.2 外部依赖

- LangGraph
- LangChain
- OpenAI 或兼容模型接口
- pytest / ruff / mypy
- 可选 postgres checkpointer

---

## 19. 关键决策

1. 保持 LangGraph 作为编排层
2. 不引入 Claude Agent SDK
3. 默认安全优先
4. 程序负责边界与执行，LLM 负责决策与计划
5. 从单轮工具循环升级为多阶段任务工作流
6. 使用带回环的状态机，而不是单向线性流程
7. patch-first 是默认编辑策略
8. diagnose / router 分离，避免把所有恢复逻辑塞进一个节点

---

## 20. 开放问题

在实施前仍需明确以下问题：

1. patch 工具采用 unified diff 还是自定义 patch schema
2. verifier 默认命令是否允许用户 override
3. plan-only / analyze-only 模式的 CLI 入口如何设计
4. shell 审批是否与写审批共用一套 interrupt 协议
5. 失败签名的生成规则如何定义，才能兼顾稳定性与可测试性
6. 是否需要在第二阶段引入更轻量的 repo index，而不是一次性完整 repo map

---

## 21. 下一步实施建议

优先启动以下工作：

1. 先落 `GraphState` 与新版图结构
2. 增加 `plan_review` 与 `diagnose` 两个关键节点
3. 先把系统变成“安全、会理解仓库、会输出可执行计划”的 agent
4. 再逐步进入受控编辑与验证闭环
5. 最后补齐失败分类、回环收敛与执行复盘

这样可以在不推倒现有工程的前提下，把当前 demo 平滑升级成一个真正可用的 LangGraph coding assistant。

---

## 22. 开放问题建议决议

为避免实施阶段反复摇摆，建议先对第 20 节中的开放问题做如下默认决议。

### 22.1 patch 工具协议

建议采用“两层协议”：

- 第一层继续使用当前更容易测试与校验的 `PatchOperation` 结构
- 第二层在后续需要时增加 unified diff adapter，将 diff 解析后再转换成内部结构化操作
- 不建议第一阶段直接执行原始自由格式 diff，以免增加路径越界、上下文漂移与测试不稳定性

结论：

- **Phase 1 / Phase 2 使用结构化 patch schema**
- **Phase 3 再考虑兼容 unified diff 输入**

### 22.2 verifier 默认命令与 override 策略

建议保留默认验证命令，同时允许 CLI override，但必须满足以下约束：

- 默认命令集仍为 `pytest`、`ruff check .`、`mypy wlanggraph`
- CLI 传入的 override 仅替换当前 run 的验证步骤
- 非 dry-run 下，任何 shell 验证都必须经过 `policy_check -> approval_gate`
- 后续可增加 allowlist / preset 概念，而不是允许任意命令静默执行

结论：

- **允许 override**
- **override 不绕过审批**
- **默认命令集保留为安全兜底**

### 22.3 plan-only / analyze-only CLI 设计

建议保持单一 CLI 入口，通过 `--mode analyze|plan|edit` 区分模式，而不是拆成多个子命令。

原因：

- 当前 `RunConfig` 与 `GraphState` 已以内置 `mode` 驱动
- 单入口更利于复用 checkpoint / thread_id / interrupt 恢复逻辑
- 对测试与文档更友好，不需要维护多套入口语义

结论：

- **保留单入口 CLI**
- **模式差异交由图内节点与 router 控制**

### 22.4 shell 审批协议设计

建议写审批与 shell 审批共用同一套 interrupt 协议外壳，但在 payload 中显式区分请求内容。

建议 payload 至少包含：

- `kind`
- `message`
- `requested_flags`
- `task_goal`
- 可选 `requested_commands`

结论：

- **共用同一套 interrupt/resume 机制**
- **通过 payload 字段区分写权限与 shell 权限**
- **未来若需要按命令逐条审批，可在不破坏当前协议的前提下扩展**

### 22.5 失败签名生成规则

建议失败签名由以下稳定字段组成后做 hash：

- `diagnosis.kind`
- 规范化后的 `reason`
- 失败命令名或 patch 操作类型
- `target_files`
- 可选 `plan_hash`

规范化时应去除：

- 绝对路径
- 时间戳
- duration
- 明显不稳定的行号 / 临时 ID

结论：

- **失败签名优先追求稳定与可测试性**
- **避免直接 hash 原始 stderr 全量文本**

### 22.6 repo index 演进策略

建议第二阶段先引入轻量 index，而不是直接上“完整 repo map 服务”。

优先级如下：

1. 顶层目录 / 配置文件 / 测试目录识别
2. 基于关键词与路径模式的候选文件召回
3. 可选的 symbol-level 摘要
4. 必要时再考虑更重的索引结构

结论：

- **先轻量检索，后重型索引**
- **先解决小仓库与中小任务可用性，再解决复杂仓库召回率**

---

## 23. 当前仓库映射与差距

以下内容用于把本文档映射到当前代码仓库，避免 PRD 与实现脱节。

### 23.1 当前已落地的模块

当前分支已经存在以下关键实现：

- `wlanggraph/agent.py`：组装主图与节点回环
- `wlanggraph/cli.py`：统一 CLI 入口，支持 `mode`、`dry_run`、审批恢复、trace 输出
- `wlanggraph/config.py`：`RunConfig` 与运行配置构建
- `wlanggraph/state/schema.py`：`GraphState`、稳定 hash、初始状态构建
- `wlanggraph/context/repo_map.py`：轻量 repo context 构建
- `wlanggraph/planning.py`：基于任务文本的启发式 patch 推断
- `wlanggraph/nodes/*`：bootstrap、context、planner、review、policy、approval、editor、verifier、diagnose、router、finish
- `wlanggraph/tools/filesystem.py`：工作区路径解析、读写边界控制
- `wlanggraph/tools/patch.py`：结构化 patch 应用与 diff 预览
- `wlanggraph/tools/verify.py`：验证命令执行
- `wlanggraph/observability/logging.py`：trace event 记录与落盘
- `tests/test_workflow.py`、`tests/test_router.py`、`tests/test_patch_tool.py` 等：最小闭环测试

### 23.2 按当前实现判断的阶段位置

从代码现状看，本项目已经不再只是“聊天 agent 原型”，而是已经具备了 PRD 中的大部分骨架：

- 图结构与主要节点已经具备
- `plan -> review -> policy -> approval -> edit -> verify -> diagnose -> router` 闭环已经存在
- `dry_run`、`allow_writes`、`allow_shell` 已经进入显式配置
- interrupt 审批与恢复已可工作
- workflow、router、patch、config、filesystem 已有测试覆盖

因此更准确的判断是：

- **Milestone 1 已基本具备**
- **Milestone 2 / 3 / 4 已有 alpha 级落地**
- **当前主要问题从“有没有”转向“够不够稳、够不够强、够不够通用”**

### 23.3 当前实现与目标状态的主要差距

尽管主骨架已存在，仍有若干关键差距需要在 PRD 中明确：

1. planner 仍以启发式规则为主  
   当前 `planning.py` 更像命令模式解析器，适合精确任务，不足以覆盖自然语言的模糊开发需求。

2. context_scan 仍偏轻量  
   当前 repo context 主要基于关键词匹配、顶层目录摘要与文件片段，不具备 symbol-level 理解与跨文件依赖判断。

3. verifier 仍偏宽松  
   当前验证执行依赖 shell 命令，后续需要更严格的 allowlist、命令分级审批与平台兼容策略。

4. diagnose 分类仍较粗  
   当前部分失败分类依赖命令名推断，尚未形成基于 stderr / returncode / patch 结果的更稳健诊断模型。

5. 可观测性仍以 trace event 为主  
   当前已有 trace，但尚未形成完整的执行回放、失败聚类与 run 历史分析能力。

6. 新旧实现存在并存痕迹  
   仓库中仍保留 `wlanggraph/utils/*` 这类旧路径，后续需要明确是否保留兼容层，避免架构双轨长期共存。

---

## 24. 下一阶段实施工作包

在当前代码基础上，建议按以下工作包推进，而不是再次大范围重构。

### WP-1 收敛模块边界

目标：

- 明确 `config / state / nodes / tools / context / observability` 为主路径
- 处理 `wlanggraph/utils/*` 的兼容策略
- 避免同一职责散落在新旧两套模块中

验收标准：

- 主流程 import 路径单一
- 新增代码不再依赖旧模块命名
- 文档中的模块结构与仓库一致

### WP-2 升级 planner 为“结构化决策器”

目标：

- 保留当前启发式 patch 推断作为 fallback
- 引入更稳定的结构化 plan 输出协议
- 支持更自然的任务表达，而不仅是 `replace ... with ... in ...`

验收标准：

- planner 对模糊任务仍能产出可审查计划
- plan 字段稳定、可测试
- 无法生成可执行 patch 时，也能输出合理的 plan-only 结果

### WP-3 升级 context 与候选文件召回

目标：

- 扩展 repo summary
- 改进候选文件排序
- 为后续 symbol-level 或 indexer 奠定接口

验收标准：

- 与任务强相关的文件在首轮召回中命中率更高
- 大文件读取与候选数量仍受上限控制
- `context_scan -> context_select` 回环更有意义，而不是简单重复

### WP-4 强化 verifier 与 policy

目标：

- 对验证命令做 allowlist / preset 管理
- 明确跨平台命令策略
- 提升 shell 审批信息密度

验收标准：

- 验证命令来源清晰
- 未授权命令不会静默执行
- shell 相关失败能被 diagnose 稳定识别

### WP-5 强化 diagnose / router 收敛能力

目标：

- 引入更稳定的失败签名
- 扩展失败分类
- 优化重复失败、无进展失败的终止规则

验收标准：

- 相同失败能被稳定识别
- router 路由具备清晰可测试的因果关系
- 不会在同类失败上无限循环

### WP-6 补齐可观测性与回放

目标：

- 把 trace 从“调试辅助”升级为“执行记录”
- 支持失败复盘
- 支持关键节点输入输出的摘要化记录

验收标准：

- 每个 run 都可关联 `run_id` 与 `thread_id`
- 可以复盘节点顺序、审批结果、验证结果、最终停机点
- 日志与 trace 不泄露敏感内容

---

## 25. Alpha 退出标准

当以下条件满足时，可以认为该项目从“workflow alpha”进入“可持续迭代的 coding assistant alpha”：

1. 对中小型 Python 仓库，`analyze / plan / edit` 三种模式均可稳定执行
2. planner 即使面对模糊任务，也能输出可审查的结构化计划
3. dry-run 能稳定输出拟议修改与验证步骤，且不产生副作用
4. 非 dry-run 下，写权限与 shell 权限都必须经过审批
5. patch 失败、验证失败、策略拒绝三类主路径都可稳定终止
6. repeated failure 能被识别，不产生无限回环
7. workflow、patch、policy、router、approval、verifier 至少具备最小集成测试
8. 输出结果包含：目标文件、实际修改、验证结果、剩余风险

若上述条件达成，则本项目就不再只是“具备多个节点的 demo”，而是一个已经具备安全边界、状态机闭环与持续演进基础的本地 coding assistant。
