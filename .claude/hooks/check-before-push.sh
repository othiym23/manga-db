#!/usr/bin/env bash
# PreToolUse hook (Bash): refuse a push while `mise run check` fails.
# A branch was pushed twice with the check failing (#536, #542; 2026-12-24/25).
# The check runs in the checkout the command pushes from: the directory of a
# leading `cd DIR &&`, else the session's working directory. A checkout with no
# mise.toml `check` task (another repo) is left alone. Quoted strings are
# removed before matching, so a commit message or PR body that mentions a push
# doesn't trigger it.
input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
[ -z "$cmd" ] && exit 0
unquoted=$(printf '%s' "$cmd" | sed -E "s/'[^']*'//g; s/\"([^\"\\\\]|\\\\.)*\"//g")
push='(^|[;&|(]|[[:space:]])(jj( --[a-z-]+(=| )[^ ]+)* git push|git push)([[:space:]]|$|[;&|)])'
printf '%s' "$unquoted" | grep -qE "$push" || exit 0

dir=$(printf '%s' "$unquoted" | sed -nE 's/^[[:space:]]*cd[[:space:]]+([^;&|[:space:]]+).*/\1/p')
[ -z "$dir" ] && dir=$(printf '%s' "$input" | jq -r '.cwd // empty')
dir=${dir/#\~/$HOME}
[ -d "$dir" ] || exit 0
grep -qE '^\[tasks\.check\]|^\[tasks\."check"\]' "$dir/mise.toml" 2>/dev/null || exit 0
# Without mise (a cloud session, say) the check can't run; let CI catch it.
command -v mise >/dev/null 2>&1 || exit 0

log=$(mktemp -t check-before-push)
if (cd "$dir" && mise run check) >"$log" 2>&1; then
  rm -f "$log"
  exit 0
fi
# Only the lines of the tasks that failed (mise prefixes each line "[task] ").
failing=""
for task in $(sed -nE 's/^\[([^]]+)\] ERROR task failed.*/\1/p' "$log" | sort -u); do
  failing+=$(grep -F "[$task] " "$log" | grep -v "^\[$task\] \\$ " | tail -10)$'\n'
done
[ -z "$failing" ] && failing=$(tail -15 "$log")
rm -f "$log"
reason=$(printf 'mise run check failed in %s; fix it before pushing:\n%s' "$dir" "$failing")
jq -n --arg r "$reason" '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"deny",permissionDecisionReason:$r}}'
exit 0
