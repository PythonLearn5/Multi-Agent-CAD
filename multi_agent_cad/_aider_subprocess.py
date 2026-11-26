"""Subprocess wrapper for aider — runs in isolated .venv-aider.

This module provides the interface for calling aider from the main pipeline
(via subprocess) without importing aider in the main process.  This avoids
the numpy version conflict between aider-chat (numpy==1.26.4) and build123d
(numpy>=2).

The .venv-aider virtual environment is created by ``scripts/setup_aider_venv.ps1``
and contains ``aider-chat==0.86.2`` with all its dependencies at their correct
pinned versions (including numpy 1.26.4).

Typical usage at a call site::

    from multi_agent_cad._aider_subprocess import is_aider_venv_available, run_aider

    if is_aider_venv_available():
        original = Path(script_path).read_text(encoding="utf-8")
        if run_aider(script_path=script_path, prompt=prompt, ...):
            fixed = Path(script_path).read_text(encoding="utf-8")
            if fixed.strip() != original.strip():
                # aider changed the file — success
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────
_PKG_DIR = Path(__file__).resolve().parent
_AIDER_RUNNER = _PKG_DIR / "_aider_runner.py"

# .venv-aider location: override with MAC_AIDER_VENV env var;
# default is <project_root>/.venv-aider
_PROJECT_ROOT = _PKG_DIR.parent
_AIDER_VENV_DIR = Path(os.environ.get("MAC_AIDER_VENV") or (_PROJECT_ROOT / ".venv-aider"))

# ── Cached availability check ──────────────────────────────────────────
_venv_checked = False
_venv_available = False


def _get_aider_python() -> str | None:
    """Return the path to the .venv-aider Python executable, or None."""
    if sys.platform == "win32":
        exe = _AIDER_VENV_DIR / "Scripts" / "python.exe"
    else:
        exe = _AIDER_VENV_DIR / "bin" / "python"
    return str(exe) if exe.exists() else None


def is_aider_venv_available() -> bool:
    """Check if .venv-aider exists and has aider importable.

    The result is cached after the first call.
    """
    global _venv_checked, _venv_available
    if _venv_checked:
        return _venv_available

    python_exe = _get_aider_python()
    if python_exe is None:
        _venv_checked = True
        _venv_available = False
        return False

    try:
        result = subprocess.run(
            [python_exe, "-c", "from aider.coders import Coder; print('ok')"],
            capture_output=True, text=True, timeout=15,
        )
        _venv_available = result.returncode == 0
    except Exception:
        _venv_available = False

    _venv_checked = True
    return _venv_available


def run_aider(
    *,
    script_path: str,
    prompt: str,
    model_name: str = "openai/qwen3.8-max",
    ref_file: str = "",
    max_tokens: int = 65536,
    timeout: int = 1800,
    enable_thinking: bool = True,
    api_key: str = "",
    api_base: str = "",
    api_key_env_var: str = "",
    api_base_env_var: str = "",
) -> bool:
    """Run aider in .venv-aider via subprocess.

    Aider edits the script file in place.  After this returns ``True``, the
    caller should re-read the file to extract the modified code (the existing
    pattern at all call sites).

    Args:
        script_path: Path to the editable CAD script.
        prompt: The instruction text sent to aider (passed via stdin).
        model_name: Aider model name (e.g. ``"openai/qwen3.8-max"``).
        ref_file: Read-only reference file path (build123d_reference.md).
        max_tokens: LLM max output tokens.
        timeout: LLM API timeout in seconds.
        enable_thinking: Whether to pass ``enable_thinking`` in extra_body.
        api_key: DashScope API key (passed via env var to subprocess).
        api_base: DashScope API base URL.
        api_key_env_var: Env var name for the API key (e.g. ``OPENAI_API_KEY``).
        api_base_env_var: Env var name for the API base (e.g. ``OPENAI_API_BASE``).

    Returns:
        ``True`` if aider ran successfully (exit 0), ``False`` otherwise.
    """
    python_exe = _get_aider_python()
    if python_exe is None:
        print(f"[AIDER SUBPROC] .venv-aider not found at {_AIDER_VENV_DIR}")
        return False

    cmd = [
        python_exe, "-u", str(_AIDER_RUNNER),
        "--script", str(script_path),
        "--model", model_name,
        "--ref-file", ref_file,
        "--max-tokens", str(max_tokens),
        "--timeout", str(timeout),
    ]
    if enable_thinking:
        cmd.append("--enable-thinking")

    # Build child environment — inherit parent env + set API credentials
    child_env = dict(os.environ)
    if api_key:
        if api_key_env_var:
            child_env[api_key_env_var] = api_key
        child_env["DASHSCOPE_API_KEY"] = api_key
    if api_base and api_base_env_var:
        child_env[api_base_env_var] = api_base

    # Grace period beyond API timeout for aider startup/teardown
    subprocess_timeout = timeout + 120

    try:
        result = subprocess.run(
            cmd,
            input=prompt,  # prompt → stdin
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=subprocess_timeout,
            env=child_env,
        )
    except subprocess.TimeoutExpired:
        print(f"[AIDER SUBPROC] Timed out after {subprocess_timeout}s")
        return False
    except Exception as exc:
        print(f"[AIDER SUBPROC] Subprocess failed: {exc}")
        return False

    # Forward stderr lines for debugging
    if result.stderr:
        for line in result.stderr.strip().splitlines():
            print(f"  [aider-venv] {line}")

    if result.returncode != 0:
        print(f"[AIDER SUBPROC] Runner exited with code {result.returncode}")
        return False

    return True
