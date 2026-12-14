#!/usr/bin/env bash
# PreToolUse hook (Bash): ask before a command that sends NDL requests.
# CLAUDE.md § Deployment: no NDL request without the owner's OK in this session.
# It matches commands that *run* an NDL client, not text that mentions one:
# quoted strings are removed before the loader match, so a gh issue body that
# says "mise run load:authority" doesn't prompt. Python that imports
# scripts/load/ndl.py directly is not caught.
cmd=$(jq -r '.tool_input.command // empty')
[ -z "$cmd" ] && exit 0
unquoted=$(printf '%s' "$cmd" | sed -E "s/'[^']*'//g; s/\"([^\"\\\\]|\\\\.)*\"//g")
run='(^|[;&|(]|[[:space:]])(mise run (load:(isbn|authority)|discover)|uv run[^;&|]*scripts/(load(/__main__\.py)? (isbn|authority)|discover))([[:space:]]|$|[;&|)])'
fetch='(^|[;&|(]|[[:space:]])(curl|wget)[[:space:]][^;&|]*ndl\.go\.jp'
if printf '%s' "$unquoted" | grep -qE "$run" || printf '%s' "$cmd" | grep -qE "$fetch"; then
  printf '%s' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"NDL request: needs the owner OK in this session (CLAUDE.md § Deployment)"}}'
fi
exit 0
