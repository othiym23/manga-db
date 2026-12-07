#!/usr/bin/env bash
# Nightly pg_dump of 漫画女神's database on euterpe, keeping the newest KEEP
# dumps (spec platform/deployment, "Nightly backup"). Run by DSM Task
# Scheduler as root at 04:00; see deploy/README.md.
#
# Usage: backup.sh [BACKUP_DIR]
#   BACKUP_DIR  default /volume1/docker/manga-megami/backups
#   DUMP_CMD    default: pg_dump -Fc inside the db container
#   KEEP        default 14
set -euo pipefail

dir=${1:-/volume1/docker/manga-megami/backups}
dump_cmd=${DUMP_CMD:-/usr/local/bin/docker exec manga-megami-db-1 pg_dump -Fc -U postgres postgres}
keep=${KEEP:-14}

mkdir -p "$dir"
cd "$dir"
out="manga-$(date +%Y%m%d).dump"

# Dump to a partial file and rename only on success, so a failed run leaves
# the old dumps and no truncated one.
trap 'rm -f "$out.partial"' EXIT
# shellcheck disable=SC2086 # DUMP_CMD is a command line, split on purpose.
$dump_cmd >"$out.partial"
mv -f "$out.partial" "$out"

# Retention by sorted name (the date), never by listing order. Plain bash 3
# and POSIX tools: DSM's busybox find lacks -printf, macOS's bash lacks mapfile.
count=$(find . -maxdepth 1 -type f -name 'manga-*.dump' | wc -l | tr -d ' ')
excess=$((count - keep))
if ((excess > 0)); then
    find . -maxdepth 1 -type f -name 'manga-*.dump' | sed 's|^\./||' | LC_ALL=C sort |
        head -n "$excess" | while IFS= read -r old; do
        rm -f -- "$old"
    done
fi
echo "backup: wrote $dir/$out; kept $((count < keep ? count : keep))"
