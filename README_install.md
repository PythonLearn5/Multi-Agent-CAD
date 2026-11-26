# 环境安装与启停指南

## 前置条件

- Python 3.11
- Conda (Miniconda 或 Anaconda)
- Windows PowerShell / Linux bash

## 1. 环境安装

### 1.1 创建 conda 环境

```powershell
conda env create -f environment.yml
conda activate multi_agent_cad
```

### 1.2 安装项目本体

需先完成 1.1 激活 conda 环境，再虚拟环境执行：

```powershell
pip install -e .
```

### 1.3 创建 Aider 隔离环境

Aider 与 build123d 存在 NumPy 版本冲突，通过独立 venv 隔离解决。
不需要在 conda 环境中执行，单独开一个 PowerShell 即可：

```powershell
conda deactivate
.\scripts\setup_aider_venv.ps1
```

脚本会自动创建 `.venv-aider`，安装 `aider-chat==0.82.3` 及全部依赖（numpy 1.26.4）。
主管进程通过 subprocess 自动调用该 venv，无需手动切换。

### 1.4 配置 API Key

在项目根目录创建 `.env` 文件（已 git-ignore，不会提交）：

```
DASHSCOPE_API_KEY=sk-xxxxxxxx
```

程序启动时自动加载，无需手动设置环境变量。

也可用 PowerShell 设置（临时）：

```powershell
$env:DASHSCOPE_API_KEY = "sk-xxxxxxxx"
```

## 2. 启动

### 2.1 单零件生成（命令行）

```powershell
conda activate multi_agent_cad
python -m multi_agent_cad.graph
```

默认读取 `multi_agent_cad/config.py` 中的 `USER_REQUEST`。
也可通过环境变量覆盖：

```powershell
$env:USER_REQUEST = "a 30mm cube with a 10mm hole"
python -m multi_agent_cad.graph
```

### 2.2 Web UI

```powershell
conda activate multi_agent_cad
pip install -e ".[web]"
python -m multi_agent_cad.web
```

浏览器打开 `http://127.0.0.1:8000`。

### 2.3 装配体生成

```powershell
conda activate multi_agent_cad
$env:MAC_ASSEMBLY_REQUEST = "Create a two-part hinged clamp."
python -m mac_assembly
```

## 3. 关闭

### 3.1 停止 Web UI

`Ctrl+C` 终止终端中的 uvicorn 进程。

### 3.2 退出 conda 环境

```powershell
conda deactivate
```

### 3.3 彻底清理（可选）

```powershell
# 删除 conda 环境
conda env remove -n multi_agent_cad

# 删除 Aider 隔离 venv
Remove-Item -Recurse -Force .venv-aider
```

## 4. 验证安装

```powershell
conda activate multi_agent_cad
python -c "from multi_agent_cad._aider_subprocess import is_aider_venv_available; print(f'Aider venv: {\"OK\" if is_aider_venv_available() else \"NOT FOUND\"}')"
```

- 输出 `Aider venv: OK` — 安装完整，可正常使用。
- 输出 `Aider venv: NOT FOUND` — 未运行 `setup_aider_venv.ps1`，Aider 不可用时自动回退到直接 API 调用。
