"""cloud_hook_model.py: wiki-check's rule on the hook that refuses every tool
call in a cloud session without the plugin (docs/adr.md, 20). The plugin can't
bring that hook itself, so a wiki with cloud sessions on has it in its settings.
"""

from __future__ import annotations

import json

from wikiplugin.setup.wiki_check_model import Finding


def _pre_tool_use(settings: str) -> list[object] | None:
    """The PreToolUse entries, [] for none; None for text that isn't JSON."""
    try:
        data = json.loads(settings)
    except ValueError:
        return None
    hooks = data.get("hooks") if isinstance(data, dict) else None
    entries = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    return entries if isinstance(entries, list) else []


def cloud_hook(settings: str, template: str, shown: str) -> list[Finding]:
    """For a wiki with cloud sessions on. template: the text of the file with
    the hook, shown: its path. Settings that aren't JSON are another check's."""
    have, wanted = _pre_tool_use(settings), _pre_tool_use(template)
    if have is None:
        return []
    if wanted and all(entry in have for entry in wanted):
        return [Finding("PASS", "a cloud session without the wiki plugin is refused every tool call")]
    return [Finding(
        "FAIL", "`.claude/settings.json` lacks the current hook that refuses every tool call in a cloud session "
        "without the wiki plugin; such a session runs unguarded",
        f"copy the `PreToolUse` entry of `{shown}` into `hooks` in `.claude/settings.json`, in place of an older copy "
        "of it, then commit and push (you, not Claude)")]
