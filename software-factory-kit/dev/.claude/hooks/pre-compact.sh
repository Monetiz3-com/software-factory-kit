#!/usr/bin/env bash
# Runs before a long chat is compacted. Its output tells the summary what must survive.
set -u   # an unset variable stops the script; it never becomes an empty name
HOOKS="$(cd "$(dirname "$0")" && pwd)"; . "$HOOKS/lib.sh"
[ -n "$ROLE" ] || exit 0
rm -f "$STATE/.brief-mark" "$STATE/.brief-shown"   # after it the whole brief is shown again
echo "Keep in the summary: this session's role (${ROLE:-not stored}), the task and step it holds, its next action, the ids of open messages, any rule the owner gave in this chat, and that the team state is in $STATE and is read with: python3 $STATE/team.py brief ${ROLE:-<role>}. Drop tool output that is already in a record or an issue comment."
exit 0
