#!/usr/bin/env python3
"""Standalone aider runner — executes in .venv-aider (numpy 1.x).

This script runs in a separate Python virtual environment (.venv-aider) to
avoid the numpy version conflict between aider-chat (numpy==1.26.4) and
build123d (numpy>=2).  The main pipeline calls it via subprocess; aider
edits the script file in place, and the caller re-reads the file afterwards.

Usage (called by ``_aider_subprocess.run_aider_via_subprocess``)::

    python _aider_runner.py --script <path> --ref-file <path>
        [--model openai/qwen3.8-max] [--max-tokens 65536]
        [--timeout 1800] [--enable-thinking]

The prompt is read from **stdin** (to avoid Windows 8191-char cmdline limit).
Exit code 0 = success, 1 = failure.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Aider runner for .venv-aider")
    parser.add_argument("--script", required=True, help="Editable CAD script path")
    parser.add_argument("--ref-file", required=True, help="Read-only reference file")
    parser.add_argument("--model", default="openai/qwen3.8-max")
    parser.add_argument("--max-tokens", type=int, default=65536)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--enable-thinking", action="store_true")
    args = parser.parse_args()

    # Read prompt from stdin as UTF-8 (parent process writes UTF-8, but Windows
    # defaults to cp936/GBK which corrupts Chinese characters into \udcXX surrogates)
    prompt = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    if not prompt.strip():
        print("[AIDER RUNNER] Empty prompt on stdin", file=sys.stderr)
        return 1

    # Import aider (runs in .venv-aider, numpy 1.x is fine here)
    try:
        from aider.coders import Coder
        from aider.io import InputOutput
        from aider.models import Model
    except ImportError as exc:
        print(f"[AIDER RUNNER] Cannot import aider: {exc}", file=sys.stderr)
        return 1

    # Verify model initializes
    try:
        model = Model(args.model)
    except Exception as exc:
        print(f"[AIDER RUNNER] Model init failed: {exc}", file=sys.stderr)
        return 1

    model.extra_params = {
        "max_tokens": args.max_tokens,
        "timeout": args.timeout,
    }
    if args.enable_thinking:
        model.extra_params["extra_body"] = {"enable_thinking": True}

    io = InputOutput(yes=True, pretty=False, dry_run=False)

    # Create a temp git repo in the script's directory to isolate from parent project.
    # Without this, Aider detects the parent repo and RepoMap scans unrelated project files.
    script_path = Path(args.script).resolve()
    script_dir = script_path.parent
    git_dir = script_dir / ".git"
    if not git_dir.exists():
        result = subprocess.run(
            ["git", "init"], cwd=str(script_dir),
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            # Minimal .gitignore: exclude large CAD artifacts, keep .py files trackable
            gitignore = script_dir / ".gitignore"
            if not gitignore.exists():
                gitignore.write_text("*.step\n*.stp\n*.stl\n*.3mf\n__pycache__/\n", encoding="utf-8")
            print(f"[AIDER RUNNER] Temp git repo created at {script_dir}", file=sys.stderr)
        else:
            print(f"[AIDER RUNNER] git init failed: {result.stderr.strip()}", file=sys.stderr)

    coder = Coder.create(
        main_model=model,
        io=io,
        detect_urls=False,
        fnames=[args.script],
        read_only_fnames=[args.ref_file],
        auto_commits=False,
        add_gitignore_files=True,
        map_tokens=2048,
    )

    # Log context diagnostics for debugging
    print(f"[AIDER RUNNER] edit_format={coder.edit_format}", file=sys.stderr)
    print(f"[AIDER RUNNER] repo={'GitRepo' if coder.repo else 'None'} "
          f"repo_map={'RepoMap' if coder.repo_map else 'None'}", file=sys.stderr)
    print(f"[AIDER RUNNER] max_tokens={args.max_tokens} timeout={args.timeout}s "
          f"thinking={args.enable_thinking}", file=sys.stderr)

    # Run Aider with detailed diagnostics
    try:
        result = coder.run(prompt)
        print(f"[AIDER RUNNER] coder.run() returned: {result!r}", file=sys.stderr)
    except Exception as exc:
        print(f"[AIDER RUNNER] coder.run() EXCEPTION: {type(exc).__name__}: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return 1

    # Log last assistant message for debugging "no changes" issues
    try:
        msgs = getattr(coder, "cur_messages", None) or []
        if msgs:
            last = msgs[-1] if isinstance(msgs, list) else msgs
            content = last.get("content", "") if isinstance(last, dict) else str(last)
            preview = content[:500] if content else "(empty)"
            print(f"[AIDER RUNNER] last_msg_preview: {preview!r}", file=sys.stderr)
            print(f"[AIDER RUNNER] last_msg_len: {len(content)} chars", file=sys.stderr)
        else:
            print(f"[AIDER RUNNER] cur_messages is empty", file=sys.stderr)
    except Exception as exc:
        print(f"[AIDER RUNNER] diag error: {exc}", file=sys.stderr)

    # Join summarizer thread for clean exit
    try:
        coder.summarize_end()
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
