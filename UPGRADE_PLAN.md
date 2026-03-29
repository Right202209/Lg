# LangGraph Coding Assistant 升级方案

本文档将当前仓库 `/home/arch1/Lg` 的升级建议整理为一份可执行的改造计划。目标是在 **不使用 Claude Agent SDK** 的前提下，基于现有 LangGraph 架构，把当前 agent 从“文件写入演示”升级为“更像 Claude Code 的代码助手”。

## 1. 目标

将当前 agent 升级为具备以下能力的代码助手：

1. 理解仓库结构
2. 先检索、后规划
3. 进行小范围、可控的代码修改
4. 运行校验并根据结果迭代
5. 输出清晰的变更总结

目标工作流：

```text
读取上下文 -> 生成计划 -> 执行编辑 -> 运行验证 -> 失败重试/成功总结
```

## 2. 当前仓库现状

现有核心文件：

- `wlanggraph/agent.py`：构建并编译 LangGraph 图，同时包含本地 demo 入口
- `wlanggraph/utils/state.py`：定义状态、系统提示词、LLM 节点与条件路由
- `wlanggraph/utils/nodes.py`：执行工具调用并生成 `ToolMessage`
- `wlanggraph/utils/tool.py`：加载 `.env`、注册工具、初始化模型
- `wlanggraph/langgraph.json`：声明 graph 入口
- `wlanggraph/requirements.txt`：当前依赖清单

当前主要问题：

1. **工具过于单一**：只有目录创建和文件写入，缺少读文件、搜索、差异编辑、验证能力
2. **缺少安全边界**：当前工具可对任意路径产生副作用
3. **缺少仓库上下文理解**：没有 repo map、上下文检索、目标文件选择能力
4. **缺少完整开发循环**：没有 plan -> edit -> verify 的闭环
5. **缺少测试/静态检查**：没有 lint、type-check、test 基础设施
6. **demo 入口不安全**：`wlanggraph/agent.py` 中的 `__main__` 包含硬编码外部路径写入示例

## 3. 升级原则

### 3.1 保持 LangGraph 架构

本次升级继续以 LangGraph 作为编排层，不引入 Claude Agent SDK。

### 3.2 先加安全，再加能力

必须先解决路径沙箱、dry-run、审批策略，再添加更强的编辑与执行能力。

### 3.3 优先最小差异编辑

代码修改应优先采用：

- 读取相关文件
- 生成小范围 patch
- 应用最小必要变更

而不是直接整文件覆盖。

### 3.4 强化可观测性

每次运行都应能追踪：

- 进入了哪些节点
- 调用了哪些工具
- 修改了哪些文件
- 验证为什么成功或失败

## 4. 分阶段升级计划

---

## Phase 1：建立可演进基础

### 4.1 引入项目级 Python 工具链

新增：

- `pyproject.toml`
- `pytest`
- `ruff`
- `mypy`
- coverage 配置

目标：

- 有明确的测试命令
- 有明确的 lint 命令
- 有明确的 type-check 命令

建议命令：

```bash
pytest
pytest tests/unit/test_xxx.py
ruff check .
mypy wlanggraph
```

### 4.2 拆出安全的运行入口

当前 `wlanggraph/agent.py` 不应再承担 demo 执行职责。

改造建议：

- `wlanggraph/agent.py`：只负责 graph 组装
- 新增 `wlanggraph/cli.py`：作为安全入口
- 默认开启 `dry_run` 或显式要求允许写入

### 4.3 引入配置对象

新增：

- `wlanggraph/config.py`

至少包含：

- `workspace_root`
- `dry_run`
- `allow_writes`
- `max_files_changed`
- `max_bytes_written`
- `command_timeout`

这是后续所有安全策略的基础。

---

## Phase 2：把“任意写文件”升级为“受控代码工具”

### 4.4 重构工具层

将当前 `wlanggraph/utils/tool.py` 拆分为更清晰的工具模块：

- `wlanggraph/tools/filesystem.py`
- `wlanggraph/tools/search.py`
- `wlanggraph/tools/patch.py`

建议新增工具：

- `read_file(path)`
- `list_files(path)`
- `search_in_files(pattern)`
- `apply_patch(...)`
- `write_file(...)`（仅作为兜底，而不是默认路径）

### 4.5 加入路径沙箱

所有文件工具都必须：

1. 对路径做 normalize
2. 校验路径是否仍位于 `workspace_root` 内
3. 拒绝任何越界操作

适用范围：

- 读文件
- 写文件
- 创建目录
- patch 应用

### 4.6 引入审批/权限策略

在 state 或 config 中显式声明：

- 是否允许只读检索
- 是否允许写入
- 是否允许执行 shell
- 是否允许覆盖已有文件

建议默认策略：

- 允许读取
- 禁止写入，除非显式开启
- 禁止执行高风险 shell 命令

---

## Phase 3：让 agent 先理解仓库，再动手

### 4.7 增加 repo map

新增：

- `wlanggraph/context/repo_map.py`
- `wlanggraph/context/indexer.py`

职责：

- 建立仓库结构摘要
- 识别入口文件、依赖清单、测试目录、关键模块
- 提供轻量级上下文摘要

第一阶段不必做 embedding 检索，只做结构化摘要即可。

### 4.8 增加上下文检索节点

新增：

- `wlanggraph/nodes/context.py`

职责：

- 根据任务目标筛选相关文件
- 读取必要文件
- 将摘要放入 graph state

这样可以避免 agent 在不了解仓库时盲改。

### 4.9 拆分 Prompt 角色

新增：

- `wlanggraph/prompts.py`

建议拆分为：

- planner prompt
- editor prompt
- verifier prompt
- final summary prompt

同时移除当前“必须写到项目外部”的系统提示约束。

---

## Phase 4：把图结构升级为 coding loop

### 4.10 扩展 graph state

当前 state 只有：

- `messages`
- `llm_calls`

建议升级为显式 schema，例如放在：

- `wlanggraph/state/schema.py`

新增字段建议：

- `task_goal`
- `workspace_root`
- `repo_summary`
- `selected_files`
- `plan`
- `pending_edits`
- `applied_edits`
- `verification_results`
- `approval_flags`
- `retry_count`
- `run_id`

### 4.11 增加 Planner 节点

新增：

- `wlanggraph/nodes/planner.py`

职责：

- 根据任务和上下文生成结构化计划
- 识别目标文件
- 说明修改理由
- 给出验证步骤

要求：

- 输出结构化结果
- 不能直接越过规划进入写入

### 4.12 增加 Editor 节点

新增：

- `wlanggraph/nodes/editor.py`

职责：

- 将计划转换为最小编辑操作
- 优先生成 patch
- 记录已应用的变更

### 4.13 增加 Verifier 节点

新增：

- `wlanggraph/nodes/verifier.py`

职责：

- 执行 lint / type-check / tests
- 汇总验证结果
- 判断是否进入重试

### 4.14 增加 Router 节点

新增：

- `wlanggraph/nodes/router.py`

建议图流程：

```text
context -> planner -> approval check -> editor -> verifier -> retry or finish
```

这是整个升级里最关键的一步。

---

## Phase 5：增加可观测性和运行控制

### 4.15 增加结构化日志

新增：

- `wlanggraph/observability/logging.py`

记录内容建议：

- run id
- 节点切换
- 工具调用
- 读取/修改的文件路径
- 验证结果
- 耗时
- 错误分类

### 4.16 日志脱敏

默认不要记录：

- `.env` 原始内容
- 秘钥
- 大段完整文件内容

优先记录：

- 元数据
- 摘要
- 文件路径
- diff 摘要

### 4.17 增加安全 CLI

新增：

- `wlanggraph/cli.py`

参数建议：

- `--task`
- `--workspace-root`
- `--dry-run`
- `--allow-writes`
- `--trace-path`

这样可替代当前硬编码 demo 入口。

---

## Phase 6：给 agent 自己建立测试体系

### 4.18 单元测试

新增：

- `tests/unit/test_config.py`
- `tests/unit/test_filesystem_tools.py`
- `tests/unit/test_patch_tools.py`
- `tests/unit/test_state_schema.py`
- `tests/unit/test_router.py`

重点覆盖：

- 路径逃逸拒绝
- sandbox 生效
- 状态转换
- 工具注册
- retry 限制

### 4.19 集成测试

新增：

- `tests/integration/test_graph_plan_edit_verify.py`
- `tests/integration/test_workspace_guardrails.py`
- `tests/integration/test_verification_failures.py`

建议使用 fake model outputs，避免真实 API 调用导致测试不稳定。

### 4.20 Fixture 仓库评估

新增：

- `tests/fixtures/repos/...`

准备几个小型样例仓库，覆盖任务：

- 重命名符号
- 修复 import
- 新增测试
- 更新配置
- 拒绝跨 workspace 写入

这类 fixture 测试最能衡量 agent 是否真的接近“代码助手”。

## 5. 目标架构细化

### 5.1 总体架构分层

建议将系统拆分为五层：

1. **入口层**
   - `cli.py`
   - 负责接收任务、解析参数、构造运行配置、启动 graph

2. **编排层**
   - `agent.py`
   - `nodes/*.py`
   - 负责 graph 节点编排、条件路由、重试策略、终止条件

3. **上下文层**
   - `context/repo_map.py`
   - `context/indexer.py`
   - 负责仓库摘要、相关文件筛选、上下文压缩

4. **工具层**
   - `tools/filesystem.py`
   - `tools/search.py`
   - `tools/patch.py`
   - 负责具体文件读取、搜索、patch 应用等可控动作

5. **基础设施层**
   - `config.py`
   - `state/schema.py`
   - `observability/logging.py`
   - 负责配置、状态定义、日志与审计信息

这样拆分的目标是：**让 LLM 负责决策，让程序负责边界与执行**。

### 5.2 关键运行链路

建议目标运行链路如下：

```text
用户任务
  -> CLI 解析
  -> 初始化 RunConfig / GraphState
  -> Context Node 构建相关上下文
  -> Planner Node 生成结构化计划
  -> Approval / Policy Check
  -> Editor Node 生成并应用最小变更
  -> Verifier Node 执行校验
  -> Router 决定 finish / retry / fail
  -> Final Summary 输出结果
```

### 5.3 与当前实现的差异

当前实现本质上是：

```text
消息输入 -> llm_call -> tool_node -> llm_call -> 结束
```

升级后应演变为：

```text
任务输入 -> context -> planner -> policy check -> editor -> verifier -> router -> summary
```

即从“工具驱动循环”升级为“任务驱动循环”。

## 6. 节点设计细化

### 6.1 Context Node

职责：

- 识别仓库类型与关键文件
- 根据任务选择候选文件
- 控制读取范围，避免把整个仓库一次性塞给模型
- 将上下文摘要写入 state

输入：

- `task_goal`
- `workspace_root`
- 可选的用户指定目标路径

输出：

- `repo_summary`
- `selected_files`
- `selected_file_snippets`

建议能力：

- 优先读取入口文件、依赖配置、与任务关键词匹配的文件
- 如果仓库很大，只保留摘要和局部片段，不保留全文

### 6.2 Planner Node

职责：

- 生成结构化执行计划
- 明确要修改哪些文件
- 说明为什么修改
- 给出验证步骤
- 在无把握时返回“需要更多上下文”而不是盲改

输入：

- `task_goal`
- `repo_summary`
- `selected_files`
- `selected_file_snippets`

输出建议结构：

- `goal`
- `assumptions`
- `target_files`
- `planned_changes`
- `verification_steps`
- `risk_level`

### 6.3 Policy Check

职责：

- 判断当前计划是否允许执行
- 检查是否超出写入文件上限
- 检查是否试图访问 workspace 外部路径
- 检查是否命中了高风险操作

这个步骤可以单独成节点，也可以作为 router 中的前置策略函数。

### 6.4 Editor Node

职责：

- 将计划翻译成最小变更
- 优先基于已有文件进行 patch
- 记录每个变更对应的原因
- 保留修改前后元数据，用于回滚或调试

输出建议结构：

- `proposed_edits`
- `applied_edits`
- `changed_files`
- `edit_summary`

Editor Node 的关键要求：

- 不允许在没有 plan 的情况下直接写入
- 不允许无边界地覆盖多文件
- 不允许静默忽略编辑失败

### 6.5 Verifier Node

职责：

- 执行校验命令
- 聚合错误输出
- 将验证结果结构化返回给 router

建议输出结构：

- `checks_run`
- `checks_passed`
- `checks_failed`
- `failure_summary`
- `should_retry`

### 6.6 Router Node

职责：

- 基于当前 state 决定下一步
- 常见路由分支：
  - 继续补充上下文
  - 进入编辑
  - 重试修复
  - 终止并报告失败
  - 成功结束

建议控制：

- 设置最大重试次数
- 防止在同一错误上无限循环
- 如果连续两次失败原因一致，应直接结束并报告

## 7. 状态模型建议

### 7.1 为什么要扩展 state

当前的 `messages + llm_calls` 只适合简单对话式工具调用，不适合 coding assistant 的多阶段执行。升级后，state 应显式承载“任务上下文 + 执行过程 + 验证结果”。

### 7.2 建议的核心字段

建议 `GraphState` 至少包含：

- `run_id`：当前执行唯一标识
- `task_goal`：用户任务描述
- `workspace_root`：允许操作的根目录
- `repo_summary`：仓库结构摘要
- `selected_files`：选中的相关文件
- `selected_file_snippets`：选中片段
- `plan`：结构化计划
- `proposed_edits`：待应用编辑
- `applied_edits`：已应用编辑
- `verification_results`：校验结果
- `policy_flags`：权限与策略开关
- `retry_count`：当前重试次数
- `status`：如 `planning` / `editing` / `verifying` / `finished` / `failed`
- `messages`：保留给 LLM 对话历史

### 7.3 建议拆分的子结构

为避免 state 失控，建议用多个小结构表达：

- `RunConfig`
- `PlanItem`
- `EditRecord`
- `VerificationResult`
- `PolicyFlags`

而不是把所有字段都平铺在一个大字典里。

## 8. 工具契约设计建议

### 8.1 文件读取工具

建议契约：

- 输入：相对路径或 workspace 内绝对路径
- 输出：文件内容、是否截断、编码信息
- 行为：
  - 限制单次读取大小
  - 大文件只返回头部/局部
  - 二进制文件直接拒绝或返回元信息

### 8.2 搜索工具

建议能力：

- 按文件名搜索
- 按文本模式搜索
- 返回命中的文件和上下文片段
- 限制最大返回条数，避免结果爆炸

### 8.3 Patch 工具

建议目标：

- 优先做“定位到片段 -> 应用替换”
- 如果 patch 应用失败，应显式报错
- 记录 patch 应用结果与失败原因

### 8.4 写文件工具

写文件工具仍然需要保留，但应当：

- 作为兜底能力，而不是默认路径
- 明确区分“创建新文件”和“覆盖已有文件”
- 默认不允许覆盖超大文件

### 8.5 Shell/验证工具

在完成前几个阶段后，可考虑增加受控 shell 执行工具，但要满足：

- 命令必须在 workspace 内执行
- 有超时限制
- 有允许命令白名单或最少权限策略
- 默认只用于验证，不用于任意系统操作

## 9. 配置与策略建议

### 9.1 RunConfig 建议字段

建议在 `config.py` 中引入统一配置：

- `workspace_root`
- `dry_run`
- `allow_writes`
- `allow_shell`
- `max_files_changed`
- `max_patch_hunks`
- `max_file_read_bytes`
- `max_file_write_bytes`
- `command_timeout_seconds`
- `max_retries`
- `log_level`
- `trace_path`

### 9.2 默认策略建议

默认情况下建议：

- `dry_run = true`
- `allow_writes = false`
- `allow_shell = false`
- `max_retries = 2`
- `max_files_changed` 保持较小

原因：在系统尚未成熟前，默认保守更安全。

### 9.3 失败策略建议

当出现以下情况时应立即 fail-fast：

- 路径越界
- patch 无法定位目标片段
- 写入文件数量超过阈值
- 连续验证失败且错误无变化
- 需要 shell 但当前未授权

## 10. 验证体系设计

### 10.1 验证层级

建议把验证分成三层：

1. **结构验证**
   - 文件是否存在
   - patch 是否成功
   - 目标文件是否被正确修改

2. **静态验证**
   - `ruff check .`
   - `mypy wlanggraph`

3. **行为验证**
   - `pytest`
   - 指定单测文件

### 10.2 单测命令设计

建议在项目成熟后支持：

```bash
pytest
pytest tests/unit/test_router.py
pytest tests/integration/test_graph_plan_edit_verify.py
ruff check .
mypy wlanggraph
```

### 10.3 重试策略

只在以下条件下重试：

- 验证失败原因明确且可修复
- 修改范围仍在安全阈值内
- 当前未达到 `max_retries`

不应重试的情况：

- 权限问题
- 路径越界
- 缺少必要上下文
- 同一错误重复出现

## 11. 测试矩阵建议

### 11.1 单元测试矩阵

建议覆盖：

- 配置解析
- workspace 边界校验
- 读文件限制
- patch 成功/失败路径
- router 状态流转
- retry 限制
- 日志脱敏

### 11.2 集成测试矩阵

建议覆盖：

- context -> planner -> editor -> verifier 的完整 happy path
- verifier 失败后进入 retry
- 越界写入被拒绝
- dry-run 模式下只生成计划不落盘
- 多文件编辑超阈值被拒绝

### 11.3 Fixture 任务矩阵

建议准备至少以下任务：

- 修复一个 import 错误
- 给函数补一个测试
- 小范围重命名符号
- 更新配置文件中的一项字段
- 拒绝修改 workspace 外的文件

## 12. 里程碑与交付物建议

### Milestone 1：安全基础版

交付物：

- `pyproject.toml`
- `config.py`
- 安全 `cli.py`
- 基础测试框架
- workspace sandbox

验收标准：

- 可以运行 dry-run
- 所有文件操作都受 `workspace_root` 限制
- 当前 demo 被替换为安全入口

### Milestone 2：只读理解版

交付物：

- `repo_map.py`
- `context.py`
- `prompts.py`
- 扩展 state schema

验收标准：

- 能够读取仓库摘要
- 能够输出结构化计划
- 在未授权写入时不会执行编辑

### Milestone 3：受控编辑版

交付物：

- `patch.py`
- `editor.py`
- policy check
- patch 级测试

验收标准：

- 能完成单文件、小范围编辑
- patch 失败能正确报错
- 超出阈值会拒绝执行

### Milestone 4：验证闭环版

交付物：

- `verifier.py`
- `router.py`
- 集成测试
- 结构化日志

验收标准：

- 支持 plan -> edit -> verify 闭环
- 验证失败可有限次重试
- 运行结果可追踪

## 13. 推荐目录演进

建议从当前结构演进为：

```text
wlanggraph/
├── agent.py
├── cli.py
├── config.py
├── prompts.py
├── langgraph.json
├── state/
│   └── schema.py
├── nodes/
│   ├── context.py
│   ├── planner.py
│   ├── editor.py
│   ├── verifier.py
│   └── router.py
├── tools/
│   ├── filesystem.py
│   ├── search.py
│   └── patch.py
├── context/
│   ├── repo_map.py
│   └── indexer.py
└── observability/
    └── logging.py

tests/
├── unit/
├── integration/
└── fixtures/
```

## 14. 推荐实施顺序

建议严格按以下顺序推进：

1. 增加 `pyproject.toml`、`pytest`、`ruff`、`mypy`
2. 引入 `workspace_root`、`dry_run`、`allow_writes`
3. 给所有文件工具加 sandbox
4. 将工具拆分为 read/search/patch
5. 引入 typed state schema
6. 增加 repo map 和 context retrieval
7. 增加 planner 节点
8. 增加 editor 节点
9. 增加 verifier 节点
10. 增加 structured logging
11. 用安全 CLI 替换当前 demo 入口
12. 增加 unit / integration / fixture 测试

## 15. 成功标准

完成后，系统应满足：

- 只能在显式指定的 `workspace_root` 内操作
- 默认运行模式是安全的、非破坏性的
- 支持 `plan -> edit -> verify` 工作流
- 优先做最小差异编辑，而不是整文件覆盖
- 失败原因可以通过日志追踪
- 本仓库具备 lint / type-check / test 基础能力
- fixture 仓库评估能够稳定覆盖典型 coding tasks
- 仍然保持 LangGraph 架构，不依赖 Claude Agent SDK

## 16. Phase 1 执行清单

### 16.1 配置与工具链

- [ ] 新增 `pyproject.toml`
- [ ] 引入 `pytest`
- [ ] 引入 `ruff`
- [ ] 引入 `mypy`
- [ ] 配置基础测试目录结构

### 16.2 安全入口

- [ ] 将 `agent.py` 中的 demo 执行逻辑迁出
- [ ] 新增 `cli.py`
- [ ] CLI 支持 `--workspace-root`
- [ ] CLI 支持 `--dry-run`
- [ ] CLI 支持 `--allow-writes`

### 16.3 路径安全

- [ ] 实现路径 normalize
- [ ] 校验路径必须位于 `workspace_root`
- [ ] 为越界访问编写测试

### 16.4 验收检查

- [ ] 能运行 `pytest`
- [ ] 能运行 `ruff check .`
- [ ] 能运行 `mypy wlanggraph`
- [ ] dry-run 模式不会落盘写文件
- [ ] 未授权写入会被拒绝

## 17. 下一步建议

建议先完成 **Milestone 1：安全基础版**。这是后续一切能力建设的前提。完成后，再进入仓库理解、受控编辑与验证闭环阶段，整体风险会更低。