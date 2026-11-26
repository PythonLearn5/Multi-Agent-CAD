# Aider 在 Multi-Agent-CAD 中的集成说明

## 一、Aider 项目简介

**Aider**（`aider-chat`）是一款开源的 AI 结对编程（pair programming）命令行工具，能够让大语言模型（LLM）直接在本地仓库中编辑源代码文件。它的核心能力包括：

- **就地编辑文件**：通过 search/replace、unified-diff 等编辑格式对已有源文件做**精准局部修改**，而非整文件重写。
- **多模型/多供应商支持**：基于 LiteLLM，支持 OpenAI、Anthropic、DeepSeek、Gemini、DashScope 等任意 OpenAI 兼容端点，模型名以 `provider/` 前缀路由。
- **仓库感知**：可读取仓库上下文、`.gitignore`、只读参考文件，自动管理 git 提交（可关闭）。
- **可编程（headless）调用**：提供 `Coder.create()` + `coder.run(prompt)` 的 Python API，无需交互式 TUI 即可在流水线中以子进程方式驱动。

在本项目中，Aider 被用作 **CAD 脚本生成与修复的主力编辑器**（Stage 4：Autonomous Skill Loop），替代"整文件重写"式的 LLM 调用，从而获得更可靠的定向修复能力。

> 项目固定使用 `aider-chat==0.86.2`。

## 二、为什么需要独立的虚拟环境

项目存在一个 **numpy 版本冲突**：

| 组件 | 要求的 numpy |
|------|-------------|
| `aider-chat==0.86.2` | `numpy==1.26.4`（1.x） |
| `build123d`（CAD 内核） | `numpy>=2`（2.x） |

二者无法共存于同一 Python 环境。因此项目采用 **子进程隔离** 方案：

- 主流水线（`multi_agent_cad`）运行在含 `build123d` + `numpy 2.x` 的环境中。
- Aider 运行在独立的 `.venv-aider`（Python 3.11 + `numpy 1.26.4`）中。
- 主进程通过 `subprocess` 调用 `.venv-aider` 的解释器执行 Aider，Aider 就地编辑脚本文件后，主进程重新读取该文件获取修改后的代码。

这样两个依赖树互不干扰，且 Aider 对主进程不可见（无需在主环境 `import aider`）。

## 三、目录结构与关键文件

```
Multi-Agent-CAD/
├── .venv-aider/                          # 独立 aider 虚拟环境（git-ignored）
├── scripts/
│   └── setup_aider_venv.ps1              # 创建 .venv-aider 的脚本
└── multi_agent_cad/
    ├── _aider_runner.py                  # 在 .venv-aider 内执行的独立 runner
    ├── _aider_subprocess.py              # 主进程侧的子进程封装
    ├── _node_repair.py                   # Aider 生成/修复逻辑 + 直连 API 兜底
    ├── graph_aider.py                    # "修改已有文件"工作流（2 节点图）
    ├── config.py                         # AIDER_MODEL 等配置
    ├── _config_defaults.py               # 配置默认值模板
    ├── build123d_reference.md            # 传给 Aider 的只读参考文件
    └── prompts/
        └── repair.md                     # 修复提示词
```

## 四、调用架构

```
 主进程 (build123d, numpy 2.x)                     .venv-aider (numpy 1.26.4)
 ┌──────────────────────────┐    subprocess.run    ┌─────────────────────────┐
 │ _node_repair.py          │ ───────────────────► │ _aider_runner.py        │
 │  generate_initial_solution│   prompt via stdin   │  from aider.coders      │
 │  _run_repair_on_script   │   API key via env     │   import Coder, Model   │
 │        │                 │                       │  Coder.create(...)      │
 │        ▼                 │                       │  coder.run(prompt)      │
 │ _aider_subprocess.py     │ ◄─────────────────── │   ↓ 就地编辑 script.py  │
 │  run_aider()             │   exit code 0/1       │  summarize_end()        │
 │  is_aider_venv_available()│                      └─────────────────────────┘
 └──────────────────────────┘
        │ 重新读取 script.py 获取修改后代码
        ▼
```

### 4.1 `_aider_subprocess.py` — 子进程封装

主进程侧的统一入口，提供两个关键函数：

- `is_aider_venv_available()` — 检测 `.venv-aider` 是否存在且可 `import aider`，结果缓存。
- `run_aider(script_path, prompt, model_name, ref_file, ...)` — 以子进程启动 `_aider_runner.py`，将 prompt 通过 **stdin** 传入（规避 Windows 8191 字符命令行长度限制），API 凭据通过环境变量注入。返回 `True/False`。

`.venv-aider` 路径默认为 `<project_root>/.venv-aider`，可通过环境变量 `MAC_AIDER_VENV` 覆盖。

### 4.2 `_aider_runner.py` — 独立 runner

运行在 `.venv-aider` 内部，负责：

1. 从 stdin 读取 prompt。
2. `from aider.coders import Coder` / `from aider.models import Model`。
3. 构造 `Coder`，关键参数：
   - `fnames=[script]` — 可编辑的 CAD 脚本
   - `read_only_fnames=[ref_file]` — 只读的 `build123d_reference.md`
   - `auto_commits=False` — 不做 git 提交
   - `detect_urls=False` — **安全措施**：禁止 Aider 抓取 prompt 中的 URL
   - `add_gitignore_files=True`
   - `yes=True, pretty=False, dry_run=False` — headless 模式
4. `coder.run(prompt)` 让 Aider 就地编辑脚本。
5. `coder.summarize_end()` 合并后台摘要线程后退出。

### 4.3 `_node_repair.py` — 生成与修复逻辑

包含两个核心函数，均采用 **Aider 优先 + 直连 API 兜底** 的双路径策略：

| 函数 | Aider 路径 | 兜底路径 |
|------|-----------|---------|
| `generate_initial_solution()` | 从模板生成完整实现 | 直连 DashScope，整文件输出 |
| `_run_repair_on_script()` | 基于 QA 报告做定向修复 | 直连 DashScope，整文件重写 |

兜底触发条件：`.venv-aider` 不存在、Aider 子进程失败、Aider 未做任何修改（通常是超时/上下文上限/模型拒绝）、或抛出异常。

## 五、在流水线中的角色

### 5.1 Stage 4：Autonomous Skill Loop（自治技能循环）

这是 Aider 最核心的使用场景。闭环流程：

```
执行 CAD 脚本 → 生成 STEP/STL → QA 检测（尺寸/拓扑/水密性）
     ↑                                          ↓
     │                                    QA Judge 裁决
     │                                    (accept/repair/halt)
     │                                          ↓ repair
Aider 就地修复脚本 ←── 修复提示词（含 QA 报告 + 特征测量 + 铁律约束）
```

每次迭代 Aider 只修复 **1-2 个最关键错误**，避免一次改动过多导致回归。修复提示词（`_build_autonomous_repair_prompt`）包含：

- 原始设计需求（GROUND TRUTH，防止目标漂移）
- 特殊设计约束（Spec Planner 提取的几何约束清单）
- 白盒特征测量数据（boolean 合并前各特征的精确包围盒）
- QA 错误报告
- 9 条不可违反的"铁律"（特征保留、坐标系与变换顺序、纯代数 API、禁用上下文管理器、保留原始意图、过切刀具、倒角最后、测量时机、加强筋草图平面正交）

### 5.2 两种工作流

| 工作流 | 入口 | Aider 角色 |
|--------|------|-----------|
| `original` | `python -m multi_agent_cad.graph` | 确定性代码翻译器优先，执行失败时回退到 Aider |
| `aider` | `python -m multi_agent_cad.graph_aider` | **Aider 优先**：跳过确定性编码器，直接用 Aider 生成初始实现 |

`graph_aider.py` 是"修改已有文件"工作流，仅 2 个节点：

```
existing_file_loader → autonomous_skill_loop → END
```

它会自动发现 `temp_design*.py`（或使用 state 中指定的路径），执行一次生成基线 STEP/STL，然后进入与原工作流完全相同的 Phase 4 闭环。用户的 `user_request` 被当作**对已有文件的修改需求**而非从零开始的规格。

### 5.3 在装配体生成中的使用（mac_assembly）

`mac_assembly/part_generator.py` 复用 `graph_aider` 工作流来**增量修补已生成的零件**，而非整件重新生成：

- `run_part_remodel()` — 对已存在 `temp_design*.py` 的零件执行一次 Aider 恢复，保留已验证特征、节省 token。
- 调用模式为 `runner_mode = "aider"`（修补）或 `"resume"`（恢复）。
- Aider 收到的是零件身份 + 设计意图（而非裸 QA 错误），避免"盲改"。

## 六、配置项

在 `config.py`（模板见 `_config_defaults.py`）中可配置：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `AIDER_MODEL` | `"openai/qwen3.8-max"` | Aider 使用的模型（LiteLLM provider 前缀） |
| `AIDER_MAX_TOKENS` | `65536` | LLM 最大输出 token |
| `AIDER_VENV` | `<root>/.venv-aider` | 独立虚拟环境路径（可用 `MAC_AIDER_VENV` 覆盖） |
| `API_KEY_ENV_VAR` | `"OPENAI_API_KEY"` | 注入给 Aider 的 API Key 环境变量名 |
| `API_BASE_ENV_VAR` | `"OPENAI_API_BASE"` | 注入给 Aider 的 API Base 环境变量名 |
| `LLM_CODEGEN_API_TIMEOUT` | `1800` | 代码生成/修复的 API 超时（秒） |
| `MAX_RETRIES` | `5` | 自治循环最大外层修复次数 |
| `MAX_EXEC_RETRIES` | `3` | 每次外层重试内的执行重试（Aider 编辑后执行崩溃时立即再调 Aider） |

切换供应商示例（`config.py` 注释）：

```python
# Qwen / DashScope (默认)
AIDER_MODEL = "openai/qwen3.8-max"
# Anthropic Claude
AIDER_MODEL = "anthropic/claude-sonnet-4-6"
# DeepSeek
AIDER_MODEL = "deepseek/deepseek-v4-pro"
# Google Gemini
AIDER_MODEL = "gemini/gemini-3.6-flash"
```

## 七、安装与使用

### 7.1 创建 .venv-aider

```powershell
.\scripts\setup_aider_venv.ps1
```

该脚本会：

1. 查找 Python 3.11（`py -3.11` → conda 环境 → PATH 中的 `python`）。
2. 在 `<project_root>/.venv-aider` 创建虚拟环境。
3. `pip install aider-chat==0.86.2`。
4. 验证 `from aider.coders import Coder` 可导入。

创建完成后，主流水线会**自动检测并使用**该 venv，无需额外配置。

### 7.2 运行 Aider 工作流

```powershell
# Aider 优先工作流（从零生成或修改已有文件）
python -m multi_agent_cad.graph_aider

# 原始工作流（确定性编码器优先，失败回退 Aider）
python -m multi_agent_cad.graph
```

## 八、安全设计

项目对 Aider 的调用做了以下安全约束：

1. **`detect_urls=False`** — 禁止 Aider 解析并抓取 prompt 中的 URL，防止用户输入中的链接触发网页抓取工具（由 `tests/release/test_aider_url_policy.py` 覆盖测试）。
2. **`auto_commits=False`** — Aider 不自动做 git 提交，避免污染仓库历史。
3. **API 凭据隔离** — Key/Base 通过子进程环境变量注入，不写入版本控制的配置文件；`config.py` 中 `DS_API_KEY` 保持为空，优先从 `DASHSCOPE_API_KEY` 环境变量或 `.env` 读取。
4. **只读参考文件** — `build123d_reference.md` 以 `read_only_fnames` 传入，Aider 只能读取不能修改。

## 九、相关测试

| 测试文件 | 验证内容 |
|---------|---------|
| `tests/release/test_aider_url_policy.py` | 三阶段（hybrid/generation/repair）下 Aider 均不触发 URL 抓取；`detect_urls=False`、`auto_commits=False`、headless IO 设置正确 |
