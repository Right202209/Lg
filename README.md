# LangGraph 编码工作流

`wlanggraph` 是一个基于 LangGraph 的本地编码工作流原型。它会扫描仓库、生成结构化计划、按需执行补丁式编辑、运行验证命令，并最终输出简洁的执行摘要。

当前实现以工作流为核心，整体偏确定性，重点关注安全的本地执行、补丁规划、审批门禁、失败重试，以及可追踪的执行结果。

## 项目能力

- 从工作区根目录下的文件构建轻量级仓库上下文
- 将任务分类到 `analyze`、`plan` 或 `edit` 工作流
- 支持 `replace`、`change`、`remove`、`append`、`insert` 等补丁式编辑请求
- 在非 dry-run 模式下，对写文件和 shell 验证增加审批门禁
- 提供测试、lint、类型检查等验证预设
- 输出最终摘要、结构化计划和 trace 事件

## 仓库结构

```text
.
|- wlanggraph/
|  |- agent.py
|  |- cli.py
|  |- config.py
|  |- planning.py
|  |- context/
|  |- nodes/
|  |- observability/
|  |- state/
|  `- tools/
|- tests/
|- PRD.md
`- PRD_CX.md
```

## 环境要求

- Python 3.11 及以上
- 建议使用虚拟环境

安装运行时依赖：

```bash
pip install -r wlanggraph/requirements.txt
```

如果希望默认验证命令能在非 dry-run 模式下正常运行，还需要提前安装这些工具：

- `pytest`
- `ruff`
- `mypy`

## 运行 CLI

请在仓库根目录执行。推荐使用模块方式运行，避免导入路径不一致：

```bash
python -m wlanggraph.cli
```

也可以直接传入任务：

```bash
python -m wlanggraph.cli "update app tests"
```

### 常用参数

- `--workspace-root PATH`：将文件访问范围限制在指定工作区
- `--mode analyze|plan|edit`：选择工作流模式
- `--dry-run` / `--no-dry-run`：仅预览，或允许进入真实执行流程
- `--allow-writes`：通过策略检查后允许非 dry-run 文件写入
- `--allow-shell`：通过策略检查后允许非 dry-run shell 验证
- `--verify-preset default|fast|none`：选择内置验证预设
- `--verify-command CMD`：自定义验证命令
- `--json`：以 JSON 输出最终状态
- `--trace-path PATH`：将 trace 输出写入 JSON 文件
- `--thread-id ID`：恢复已有线程
- `--checkpointer memory|postgres`：选择 checkpoint 后端
- `--checkpoint-dsn DSN`：为 postgres checkpointer 指定 DSN

## 示例

分析一个仓库：

```bash
python -m wlanggraph.cli "inspect repository structure" --mode analyze
```

只生成计划，不执行编辑：

```bash
python -m wlanggraph.cli "update app tests" --mode plan
```

在 dry-run 模式下预览编辑：

```bash
python -m wlanggraph.cli "replace \"return a + b\" with \"return a - b\" in wlanggraph/app.py"
```

执行一次真实编辑流程：

```bash
python -m wlanggraph.cli "replace \"return a + b\" with \"return a - b\" in wlanggraph/app.py" --no-dry-run
```

在非 dry-run 模式下，流程可能会在继续写入文件或执行 shell 命令前暂停，等待审批。

## 行为说明

- 默认模式是 `edit`
- 默认执行策略偏保守：`dry_run=True`、`allow_writes=False`、`allow_shell=False`
- 对于“你好”这类不可执行输入，系统会返回澄清错误，而不是伪造一份编辑计划
- 如果在 `edit` 模式下输入的是分析类请求，系统会拒绝执行，并提示改用 `analyze` 模式

## 测试

运行仓库测试：

```bash
python -m unittest discover -s tests
```

## Trace 输出

当传入 `--trace-path` 时，CLI 会写出一个 JSON 负载，包含：

- `thread_id`
- 最终 `result`
- 收集到的 `trace_events`

这对排查规划、策略检查、路由和验证流程很有帮助。
