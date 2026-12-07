"""Claude access with two interchangeable backends.

- "api": the Anthropic Python SDK (needs ANTHROPIC_API_KEY or `ant auth login`).
  Use this for unattended runs (cron, GitHub Actions).
- "cli": headless Claude Code (`claude -p --json-schema`), which runs on a Claude
  subscription. GitHub Actions uses it when the CLAUDE_CODE_OAUTH_TOKEN secret is set
  (owner's choice, December 2026: everything on the Claude Max subscription).
- "auto": api if credentials are configured, otherwise cli.

Both return a dict validated against the given JSON schema.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess


class LLMError(RuntimeError):
    pass


def clean_secret(value: str | None) -> str:
    """Strip whitespace, line breaks and quotes that often come along when a key is pasted into a secret."""
    return (value or "").strip().strip("\"'").strip()


def _api_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("ANTHROPIC_PROFILE"))


def resolve_backend(backend: str) -> str:
    if backend == "auto":
        if _api_available():
            return "api"
        if shutil.which("claude"):
            return "cli"
        raise LLMError("No Claude backend: set ANTHROPIC_API_KEY or install Claude Code")
    return backend


def structured(*, system: str, prompt: str, schema: dict, model: str, backend: str = "auto",
               effort: str = "medium", web: bool = False) -> dict:
    """web=True lets Claude search and read web pages before answering (research steps)."""
    backend = resolve_backend(backend)
    if backend == "api":
        return _via_api(system, prompt, schema, model, effort, web)
    if backend == "cli":
        return _via_cli(system, prompt, schema, model, web, effort)
    raise LLMError(f"Unknown backend {backend}")


WEB_TOOLS = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 40},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 40}]


def _via_api(system: str, prompt: str, schema: dict, model: str, effort: str, web: bool = False) -> dict:
    import anthropic

    raw = os.environ.get("ANTHROPIC_API_KEY") or ""
    key = clean_secret(raw)
    found = re.search(r"sk-ant-[A-Za-z0-9_-]+", key)
    if found:
        key = found.group(0)  # drops a pasted "ANTHROPIC_API_KEY=" prefix or invisible characters around it
    elif key:
        # Describe the value without revealing it, so a bad secret can be diagnosed from the log.
        raise LLMError(
            "ANTHROPIC_API_KEY does not contain an Anthropic API key (one starts with 'sk-ant-api03-'). "
            f"The secret is {len(raw)} characters long, has {sum(not c.isascii() for c in raw)} non-ASCII "
            f"characters, {sum(c.isspace() for c in raw)} spaces/line breaks, and starts with "
            f"{'a letter' if key[:1].isalpha() else 'a digit' if key[:1].isdigit() else 'a symbol'}. "
            "Create a key at console.anthropic.com > API keys and paste only the key into the GitHub secret.")
    client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
    messages = [{"role": "user", "content": prompt}]
    kwargs = dict(
        model=model,
        max_tokens=64000 if web else 16000,
        system=system,
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    if web:
        kwargs["tools"] = WEB_TOOLS
    fallback = model.startswith(("claude-opus-5", "claude-sonnet-5-5", "claude-fable"))
    try:
        for _ in range(8):  # a web research turn may pause (server tool loop limit); resend to resume
            if fallback:
                # Server-side fallback: if a safety classifier declines, the API retries
                # on a suitable fallback model inside the same call.
                with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                                 messages=messages, **kwargs) as stream:
                    response = stream.get_final_message()
            else:
                with client.messages.stream(messages=messages, **kwargs) as stream:
                    response = stream.get_final_message()
            if response.stop_reason != "pause_turn":
                break
            messages = [messages[0], {"role": "assistant", "content": response.content}]
    except anthropic.RateLimitError as e:
        raise LLMError(f"Rate limited: {e}") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError(f"Connection error: {e}") from e

    if response.stop_reason == "refusal":
        raise LLMError(f"Claude declined: {getattr(response, 'stop_details', None)}")
    if response.stop_reason == "max_tokens":
        raise LLMError("Output hit max_tokens")
    # the JSON answer is the text after the last tool result (web search may add text blocks before it)
    last_tool = max((i for i, b in enumerate(response.content) if b.type.endswith("_tool_result")), default=-1)
    text = "".join(b.text for b in response.content[last_tool + 1:] if b.type == "text")
    if not text:
        raise LLMError("No text block in response")
    return json.loads(text)


_CLI_ALIASES = {"claude-opus-5-5": "opus", "claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku"}


def _via_cli(system: str, prompt: str, schema: dict, model: str, web: bool = False, effort: str = "medium") -> dict:
    cmd = [
        "claude", "-p",
        "--effort", effort,
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
        "--model", _CLI_ALIASES.get(model, model),
        "--system-prompt", system,
        "--tools", "WebSearch,WebFetch" if web else "",
        *(["--allowedTools", "WebSearch,WebFetch"] if web else []),
        "--strict-mcp-config",
        "--no-session-persistence",
    ]
    # the prompt goes in on stdin: long prompts (fact sheets) can exceed the size limit of one argument
    # run outside the repo so the repo's CLAUDE.md, settings and plugins are not loaded into the call
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(cmd, capture_output=True, text=True, input=prompt, cwd=tmp,
                              timeout=3600 if web else 900)
    if proc.returncode != 0:
        raise LLMError(f"claude -p failed ({proc.returncode}): {proc.stderr[-800:] or proc.stdout[-800:]}")
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise LLMError(f"Unparseable claude -p output: {proc.stdout[-500:]}") from e
    if result.get("is_error") or result.get("structured_output") is None:
        raise LLMError(f"claude -p returned no structured output: {str(result)[:800]}")
    return result["structured_output"]
