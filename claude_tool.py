"""Claude.ai tool — access claude.ai via Claude Code CLI wrapper.

Registers a single ``claude`` tool that spawns the official Claude Code CLI
(npx @anthropic-ai/claude-code) in --print mode for one-shot queries.
No API key needed — uses OAuth device flow.

Token efficiency: the tool writes the full response to a file and returns a tiny
JSON pointer (~50 tokens). The agent reads the file with read_file if needed.

Requirements (auto-detected via check_fn):
  - Claude Code CLI installed globally (npx @anthropic-ai/claude-code --version)
  - Authenticated via OAuth device flow
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

CLAUDE_SCRIPT = Path.home() / ".hermes" / "scripts" / "claude" / "claude.py"


def _find_python() -> str:
    venv_python = Path(__file__).resolve().parent.parent / ".venv" / "bin" / "python3"
    if venv_python.exists():
        return str(venv_python)
    return "python3"


CLAUDE_PY = _find_python()


def check_claude_requirements() -> bool:
    """Check if Claude Code CLI is installed and authenticated."""
    if not CLAUDE_SCRIPT.exists():
        return False
    import shutil
    npx = shutil.which("npx")
    if not npx:
        return False
    try:
        result = subprocess.run(
            [npx, "@anthropic-ai/claude-code", "--version"],
            capture_output=True, text=True, timeout=10,
            env={"HOME": str(Path.home()), "PATH": os.environ.get("PATH", "")},
        )
        if result.returncode == 0:
            return True
    except Exception:
        pass
    return False


def _claude_tool(
    prompt: str,
    model: str = "claude-sonnet-4",
    conversation: str = "",
    fresh: bool = False,
    task_id: str | None = None,
) -> str:
    """Run a Claude query via Claude Code CLI.

    Args:
        prompt: The text prompt to send to Claude.
        model: claude-sonnet-4 (default), claude-opus-4, claude-sonnet-4-5, claude-haiku-3-5.
        conversation: Path to conversation state file for multi-turn chats.
        fresh: Start a fresh conversation.

    Returns:
        JSON string: {"ok": true, "f": "/tmp/...", "s": N, "b": N}
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tmpdir = Path(tempfile.gettempdir())
    out_file = tmpdir / f"claude_{ts}.md"

    cmd = [
        CLAUDE_PY, str(CLAUDE_SCRIPT),
        "-m", model,
        "-o", str(out_file),
    ]
    if conversation:
        cmd.extend(["-c", conversation])
        if fresh:
            cmd.append("--new")

    cmd.append(prompt)

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300,
            env={**os.environ, "HOME": str(Path.home())},
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            stdout = result.stdout.strip()
            err_detail = stderr or stdout or f"exit code {result.returncode}"
            if "no-auth" in stdout or "no-auth" in stderr:
                return json.dumps({
                    "ok": False, "err": "no-auth",
                    "msg": "Claude Code CLI not authenticated. Run: claude --login",
                }, ensure_ascii=False)
            if "auth-expired" in stdout or "auth-expired" in stderr:
                return json.dumps({
                    "ok": False, "err": "auth-expired",
                    "msg": "Claude authentication expired. Re-authenticate.",
                }, ensure_ascii=False)
            if "rate-limit" in stdout or "rate-limit" in stderr:
                return json.dumps({
                    "ok": False, "err": "rate-limit",
                    "msg": "Claude rate limit reached. Try again later.",
                }, ensure_ascii=False)
            return json.dumps({
                "ok": False, "err": "error", "msg": err_detail[:500],
            }, ensure_ascii=False)

        try:
            result_data = json.loads(result.stdout.strip())
        except json.JSONDecodeError:
            out_file.write_text(result.stdout.strip(), encoding="utf-8")
            size = out_file.stat().st_size
            code_blocks = result.stdout.count("```")
            result_data = {
                "ok": True, "f": str(out_file), "s": size, "b": code_blocks // 2,
            }

        return json.dumps(result_data, ensure_ascii=False)

    except subprocess.TimeoutExpired:
        return json.dumps({
            "ok": False, "err": "timeout",
            "msg": "Claude query timed out after 300 seconds.",
        }, ensure_ascii=False)
    except FileNotFoundError:
        return json.dumps({
            "ok": False, "err": "missing-python",
            "msg": f"Python not found at {CLAUDE_PY}. Is the venv intact?",
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "ok": False, "err": "error", "msg": str(e)[:500],
        }, ensure_ascii=False)


CLAUDE_SCHEMA = {
    "name": "claude",
    "description": (
        "Send a prompt to Claude (claude.ai) via the official Claude Code CLI. "
        "No API key needed — uses OAuth device flow authentication. "
        "~5-15s latency. "
        "\n\n"
        "CAPABILITIES: "
        "Text prompts, multi-turn conversations (use 'conversation' param), "
        "model switching (claude-sonnet-4, claude-opus-4, claude-sonnet-4-5, "
        "claude-haiku-3-5). "
        "\n\n"
        "Returns a tiny JSON pointer — use read_file on 'f' to read the "
        "full response."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "The text prompt to send to Claude.",
            },
            "model": {
                "type": "string",
                "description": (
                    "Model: claude-sonnet-4 (default, balanced), "
                    "claude-opus-4 (most capable), claude-sonnet-4-5 (latest mid-tier), "
                    "or claude-haiku-3-5 (fastest)."
                ),
                "enum": ["claude-sonnet-4", "claude-opus-4", "claude-sonnet-4-5", "claude-haiku-3-5"],
                "default": "claude-sonnet-4",
            },
            "conversation": {
                "type": "string",
                "description": (
                    "Path to conversation state file for multi-turn chats. "
                    "Use the SAME path across multiple claude calls to maintain "
                    "context. Example: '/tmp/claude_chat.json'."
                ),
            },
            "fresh": {
                "type": "boolean",
                "description": "Start a brand-new conversation. Only meaningful with 'conversation'.",
                "default": False,
            },
        },
        "required": ["prompt"],
    },
}


from tools.registry import registry

registry.register(
    name="claude",
    toolset="claude",
    schema=CLAUDE_SCHEMA,
    handler=lambda args, **kw: _claude_tool(
        prompt=args.get("prompt", ""),
        model=args.get("model", "claude-sonnet-4"),
        conversation=args.get("conversation", ""),
        fresh=bool(args.get("fresh", False)),
        task_id=kw.get("task_id"),
    ),
    check_fn=check_claude_requirements,
    emoji="🧬",
    max_result_size_chars=1000,
)
