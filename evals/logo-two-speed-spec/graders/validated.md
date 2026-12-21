---
type: tool_used
tool: Bash
input_match: '"command"\s*:\s*"[ \t]*(?:python3?|py|uv[ \t]+run[ \t]+python3?)[ \t]+(\\"|'')?(?:[^\s"''\\|;&<>]*/)?plc_validate\.py\1(?:[ \t]+(?:2>&1|[^\s"''\\|;&<>]+))*?[ \t]+(\\"|'')?(?:[^\s"''\\|;&<>]*/)?hoist\.logospec\2(?=[ \t"|;&<>]|\\[rn])'
arm: with-only
---
