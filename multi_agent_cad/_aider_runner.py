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
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Aider runner for .venv-aider")
    parser.add_argument("--script", required=True, help="Editable CAD script path")
    parser.add_argument("--ref-file", required=True, help="Read-only reference file")
    parser.add_argument("--model", default="openai/qwen3.8-max")
    parser.add_argument("--max-tokens", type=int, default=65536)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--enable-thinking", action="store_true")
    args = parser.parse_args()

    # Read prompt from stdin
    prompt = sys.stdin.read()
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

    coder = Coder.create(
        main_model=model,
        io=io,
        detect_urls=False,
        fnames=[args.script],
        read_only_fnames=[args.ref_file],
        auto_commits=False,
        add_gitignore_files=True,
    )

    coder.run(prompt)

    # Join summarizer thread for clean exit
    try:
        coder.summarize_end()
    except Exception:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
