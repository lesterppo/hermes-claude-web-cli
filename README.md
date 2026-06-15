# Hermes Claude Web CLI

Token-efficient CLI for Claude.ai using browser session cookies. No paid API key needed. Designed as a native tool for [Hermes Agent](https://github.com/NousResearch/hermes-agent).

## Quick Start

```bash
# Login to claude.ai in Firefox, then:
python claude.py --save-all
python claude.py "Hello, Claude!"
```

## Features

- **Zero API cost** — uses your browser session, not paid API keys
- **Token-efficient** — returns `{"f":"/tmp/out.md","s":N,"b":N}` (~45 chars)
- **Multi-account** — auto-switches on rate limits between Firefox profiles
- **Multi-turn** — `-c chat.json` for conversation continuity
- **Model switching** — `-m claude-haiku-3-5`, `-m claude-opus-4`
- **Auth recovery** — auto re-scans Firefox profiles when tokens expire

## Installation

```bash
pip install httpx browser-cookie3
```

No API keys. No configuration. Just log into claude.ai in Firefox.

## Hermes Integration

```bash
# Copy to hermes-agent
cp claude_tool.py ~/.hermes/hermes-agent/tools/
# Add "claude" to _HERMES_CORE_TOOLS in toolsets.py
```

The tool auto-detects auth availability via `check_fn` and gracefully hides when not authenticated.

## Files

| File | Purpose |
|------|---------|
| `claude.py` | Main CLI (saved tokens + auto-fallback) |
| `claude_firefox_fallback.py` | Standalone Firefox profile scanner |
| `claude_tool.py` | Native Hermes Agent tool |

## Architecture

```
Firefox cookies.sqlite → sessionKey cookie → claude.ai internal API
                                         → POST /api/organizations/{org}/chat_conversations/{id}/completion
                                         → SSE: {"type":"completion","completion":"text"}
```
