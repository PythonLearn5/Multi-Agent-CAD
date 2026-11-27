# Web 服务设计

> 模块：`multi_agent_cad/web/`
> 本文档描述 MAC 单零件 Web UI 的 FastAPI 架构、SSE 进度推送、安全设计与任务隔离机制。

---

## 一、模块定位

Web UI 为单零件工作流提供浏览器界面，支持配置表单、3D 预览和结果下载。它是一个**本地单用户工具**——生成的 Python 以启动用户的权限运行，未做沙箱隔离。

> 装配体工作流目前无专用浏览器 UI，可用外部查看器或 Blender 检查 GLB/STEP。

---

## 二、架构

```
browser  ──HTTP──▶  FastAPI (server.py)
                     ├─ POST /api/run           → spawn web_runner subprocess
                     ├─ GET  /api/jobs/{id}/events  → SSE progress stream
                     ├─ GET  /api/jobs/{id}/files/{name} → serve GLB/STEP/...
                     └─ static/  → index.html, app.js, styles.css
```

### 文件结构

```
multi_agent_cad/web/
├── __main__.py      ← 入口（python -m multi_agent_cad.web）
├── server.py        ← FastAPI 服务器
└── static/
    ├── index.html   ← 前端页面
    ├── app.js       ← 前端逻辑（配置表单、3D 预览、SSE）
    └── styles.css   ← 样式
```

**源码**：[server.py](file:///d:/GITHUB_3d/Multi-Agent-CAD/multi_agent_cad/web/server.py)

---

## 三、启动与绑定

```bash
pip install -e ".[web]"
python -m multi_agent_cad.web
```

- 默认监听 `127.0.0.1:8000`
- 通过 `MAC_WEB_HOST` / `MAC_WEB_PORT` 覆盖
- Loopback 绑定（`127.0.0.1` / `localhost` / `::1`）自动启用 loopback `Host` 白名单作为 CSRF 防御层
- 绑定到非 loopback 地址（LAN 部署）禁用该层，但 `X-MAC-CSRF` 头仍必需

---

## 四、API 端点

| 方法 | 路径 | 说明 | CSRF |
|------|------|------|------|
| `GET` | `/api/health` | 健康检查 | 否 |
| `GET` | `/api/config` | 获取配置 schema | 否 |
| `POST` | `/api/run` | 提交生成任务 | 是 |
| `GET` | `/api/jobs` | 任务列表 | 否 |
| `GET` | `/api/jobs/{id}` | 任务状态 | 否 |
| `GET` | `/api/jobs/{id}/events` | SSE 进度流 | 否 |
| `GET` | `/api/jobs/{id}/files/{name}` | 下载文件 | 否 |

### CSRF 防护

状态变更端点（`POST` / `PUT` / `PATCH` / `DELETE`）要求自定义 `X-MAC-CSRF: 1` 头。浏览器前端自动发送；非浏览器客户端需手动添加：

```bash
curl -X POST http://127.0.0.1:8000/api/run \
  -H "X-MAC-CSRF: 1" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "a 30 mm cube", "api_key": "YOUR_API_KEY"}'
```

`GET` 端点不受影响。

---

## 五、任务隔离

### 任务目录

每次提交任务创建独立目录：

```
output/jobs/{job_id}/
├── temp_design_0.py
├── temp_output_0.step
├── temp_output_0.stl
├── live.glb                    ← 浏览器 3D 预览
├── temp_measurements_0.json
├── temp_missed_0.json
├── config.json                 ← 任务配置
└── pipeline_cache/             ← 独立缓存
```

> CLI 运行直接写 `temp_*` 到当前工作目录；Web UI 任务使用隔离临时目录。

### 任务生命周期

- 任务完成后 **6 小时自动清理**
- 进度通过 SSE（Server-Sent Events）实时推送到浏览器
- 页面刷新后可恢复活动任务
- 下载使用最终工作流状态

### web_runner 子进程

`POST /api/run` 触发 `web_runner` 子进程，该进程：
- `chdir` 到 per-job tempdir
- 运行 LangGraph 流水线
- stdout 通过 SSE 推送（JSON 事件 + 非 JSON fallback 日志行）

---

## 六、配置表单

### Provider 选择器

包含 OpenRouter（`https://openrouter.ai/api/v1`）等预设。切换预设填充建议的 stage 和 Aider 模型名；用户手动编辑的模型保留。

### API Key 优先级

1. 表单显式输入的 key（最高优先）
2. 服务器的 `DASHSCOPE_API_KEY` 环境变量
3. `config.py` 中的 `DS_API_KEY`

> 服务器 key 永远不包含在配置 schema 响应中，也不写入 job config 文件。

### 工作流选择

- `original` — 确定性翻译器优先（从零生成）
- `aider` — Aider 优先（修改已有文件）
  - 选择 `aider` 时可填 `Source job ID`，将该 job 的 Python 源码复制到新隔离 job

### 自定义端点

`MAC_WEB_ALLOW_CUSTOM_ENDPOINT=1` 可开启非 loopback 的 OpenAI 兼容 `DS_BASE_URL` 主机（vLLM、企业网关、Ollama / LM Studio）。默认关闭，否则主机必须匹配 provider 白名单：

```
loopback, api.openai.com, api.deepseek.com, openrouter.ai,
generativelanguage.googleapis.com, .aliyuncs.com, .googleapis.com
```

Scheme（http/https）始终强制。

---

## 七、SSE 进度推送

### 事件格式

`web_runner` 子进程的 stdout 通过 SSE 推送到浏览器 `/api/jobs/{id}/events`：

- JSON 行 → `{"event": "...", "data": {...}}` SSE 事件
- 非 JSON 行 → `{"log": line}` SSE 事件（实时日志）

### 兼容性

Judge 的 print（如 `[JUDGE] Rendered 4 views to temp_judge_views_1/`）通过非 JSON stdout fallback 路径，作为 `{"log": line}` SSE 事件实时推送到浏览器日志区。

保存的 PNG（`temp_judge_views_{iter}/view_{i}.png`）可通过 `/api/jobs/{id}/files/` 下载。

---

## 八、安全设计

### 子进程环境变量白名单

生成的 Python 子进程仅继承安全的环境变量：

```
默认白名单: PATH, HOME, TMPDIR, TMP, TEMP, LANG, LC_ALL, LC_CTYPE,
           PYTHONPATH, PYTHONIOENCODING, LD_LIBRARY_PATH, DYLD_LIBRARY_PATH,
           SYSTEMROOT, WINDIR + ITERATION (per child)
```

`MAC_CHILD_ENV_ALLOW=VAR1,VAR2` 可添加非密钥环境变量（如 `HTTP_PROXY,HTTPS_PROXY`）。

> **永远不要在此列表 API Key 或凭据**——环境变量剥离减少密钥泄露但不沙箱子进程。

### 其他安全措施

| 措施 | 说明 |
|------|------|
| Loopback 绑定 | 默认 `127.0.0.1`，不暴露到不受信网络 |
| `dest_path` 限制 | 复制结果到任意目录默认禁用，需 `MAC_WEB_ALLOW_DEST_PATH=1` |
| `dest_path` 路径验证 | 必须相对路径，解析在 `MAC_WEB_DEST_ROOT` 下，拒绝绝对路径和 `..` 遍历 |
| `CAD_SCRIPT_TIMEOUT` | 控制 CAD 脚本执行超时 |
| 配置 schema 不暴露敏感字段 | `JUDGE_MULTIMODAL` 等字段使用默认值，调整需改 config.py |

---

## 九、前端功能

### 配置表单

- Provider 选择器（含预设）
- 各阶段模型配置（Spec Planner / Architect / Coder / Repair / Aider / Judge）
- API Key 输入框
- 工作流选择（original / aider）
- Source job ID（aider 工作流修改已有文件）

### 3D 预览

- 浏览器内 GLB 预览（右侧查看器）
- 任务完成后自动加载

### 下载

- STEP / STL / GLB 文件下载
- 可选打印导向 STL（单独下载，不作为装配局部网格）

### CLI checkpoint 差异

Web UI **不暴露** CLI 的 10 秒检查点（auto-iterate / 介入 / 停止），而是自动迭代。要修改已完成 Web job，选择 `aider` 工作流并填入 job ID。

---

*最后更新：2026.11*
