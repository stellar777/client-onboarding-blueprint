"""Load + render prompts from config/*.prompt.md files.

Prompt file format:
    # Title
    ## System
    <system text>
    ## User
    <user text with {{placeholders}}>

For multi-prompt files use labeled sections: `## [label] System` / `## [label] User`.
"""
from __future__ import annotations

import re
from typing import Dict

from pipeline._helpers import PROJECT_ROOT


CONFIG_DIR = PROJECT_ROOT / "config"


def load_prompt(filename: str, label: str = "") -> Dict[str, str]:
    """Load a prompt file. Returns {'system': ..., 'user': ...}.

    If the file has labeled sections (## [label] System), pass the label to select one.
    """
    path = CONFIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    text = path.read_text(encoding="utf-8")

    pattern = r"##\s*"
    if label:
        pattern += rf"\[{re.escape(label)}\]\s+"
    # Terminate only at the next prompt-section header (## System, ## User, or ## [label] ...),
    # so literal `## Foo` Markdown inside a prompt body doesn't cut it short.
    terminator = r"(?=\n##\s*(?:\[|System\b|User\b)|\Z)"
    sys_match = re.search(pattern + r"System\s*\n(.*?)" + terminator, text, re.DOTALL)
    user_match = re.search(pattern + r"User\s*\n(.*?)" + terminator, text, re.DOTALL)

    if not sys_match or not user_match:
        raise ValueError(f"Could not parse System/User sections in {path} (label={label!r})")

    return {
        "system": sys_match.group(1).strip(),
        "user": user_match.group(1).strip(),
    }


def render(template: str, **vars: str) -> str:
    """Simple {{placeholder}} substitution. Silently leaves unknown placeholders intact."""
    for key, value in vars.items():
        template = template.replace("{{" + key + "}}", str(value))
    return template
