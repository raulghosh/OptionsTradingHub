#!/usr/bin/env python3
"""PreToolUse hook: stop Claude from reading or modifying secret files.

Two kinds of secret are covered:

- .env files. Templates (.env.example / .sample / .template) stay readable.
- Brokerage token files: any schwab_token*.json (CalendarSpreadsTrading keeps
  one under its data/ directory) and anything under ~/.volarb/, where
  VolatilityArbitrage keeps its per-environment Schwab tokens. A refresh token
  is full trading authority with no 2FA behind it.

Lives at the workspace root and applies to every service: Claude Code only
reads .claude/settings.json from the project root, so a copy nested under
strategies/ would be inert. Path matching is on basename (plus a .volarb path
component), so a secret at any depth is covered. The deny list in
settings.json is a minimal fallback for when this hook cannot run; this file is
the source of truth for what counts as a secret.

For Bash this is best-effort: it blocks any command that names a secret file,
but can't see through indirection such as shell globs (`cat .e*`,
`cat data/sch*`) or a recursive grep over the whole tree.
"""

import fnmatch
import json
import os
import re
import sys

SAFE_SUFFIXES = ("example", "sample", "template")
ENV_TOKEN = re.compile(
    r"\.env(?:\.(?!(?:example|sample|template)\b)[\w.-]+)?(?![\w.-])"
)
# A schwab_token file name, or a glob/brace expansion reaching for one. A bare
# identifier such as `schwab_token_path` is code, not a file, and stays allowed.
TOKEN_FILE = re.compile(r"schwab_token[\w.-]*(?:\.json|[*?\[{])")
VOLARB_DIR = re.compile(r"(?<![\w.])\.volarb(?![\w-])")
REASON = (
    "Blocked by project hook (.claude/hooks/block_env_read.py): .env files and "
    "brokerage token files hold secrets and must not be read or edited by Claude. "
    "Check configuration through the app instead (e.g. whether a key is set, never "
    "its value)."
)


def is_env_file(path: str) -> bool:
    name = os.path.basename(path.rstrip("/"))
    return (
        name == ".env"
        or name.endswith(".env")
        or (name.startswith(".env.") and name[len(".env.") :] not in SAFE_SUFFIXES)
    )


def is_token_file(path: str) -> bool:
    path = os.path.expanduser(path.rstrip("/"))
    return fnmatch.fnmatch(os.path.basename(path), "schwab_token*.json") or (
        ".volarb" in path.split(os.sep)
    )


def is_secret_file(path: str) -> bool:
    return is_env_file(path) or is_token_file(path)


def names_secret(text: str) -> bool:
    return any(p.search(text) for p in (ENV_TOKEN, TOKEN_FILE, VOLARB_DIR))


def is_blocked(tool: str, params: dict[str, object]) -> bool:
    if tool == "Bash":
        return names_secret(str(params.get("command") or ""))
    if tool == "Grep":
        return is_secret_file(str(params.get("path") or "")) or names_secret(
            str(params.get("glob") or "")
        )
    path = params.get("file_path") or params.get("notebook_path") or ""
    return is_secret_file(str(path))


def main() -> None:
    event = json.load(sys.stdin)
    if is_blocked(event.get("tool_name", ""), event.get("tool_input") or {}):
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": REASON,
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
