#!/usr/bin/env bash
# Nightly pg_dump of 漫画女神's database on euterpe, keeping the newest KEEP
# dumps (spec platform/deployment, "Nightly backup"). Run by DSM Task
# Scheduler as root at 04:27; see deploy/README.md.
#
# Each night writes two files: manga-YYYYMMDD.dump (the database) and
# manga-YYYYMMDD.roles.sql (the cluster's roles, with their settings and
# password hashes). pg_dump leaves roles out, and a restore into a fresh
# cluster needs them first: discovery_worker, and ADR-007's serializable
# defaults. scripts/deploy/restore.sh restores the pair.
#
# Usage: backup.sh [BACKUP_DIR]
#   BACKUP_DIR  default /volume1/docker/manga-megami/backups
#   DUMP_CMD    default: pg_dump -Fc inside the db container
#   ROLES_CMD   default: pg_dumpall --roles-only inside the db container
#   KEEP        default 14
set -euo pipefail
# A dump holds password hashes and the TOTP secret: root-only files, root-only
# folder (Task Scheduler runs with umask 022).
umask 077

dir=${1:-/volume1/docker/manga-megami/backups}
dump_cmd=${DUMP_CMD:-/usr/local/bin/docker exec manga-megami-db-1 pg_dump -Fc -U postgres postgres}
roles_cmd=${ROLES_CMD:-/usr/local/bin/docker exec manga-megami-db-1 pg_dumpall --roles-only -U supabase_admin}
keep=${KEEP:-14}

mkdir -p "$dir"
chmod 700 "$dir"
cd "$dir"
stem="manga-$(date +%Y%m%d)"
out="$stem.dump"
roles="$stem.roles.sql"

# Dump to partial files and rename only when both succeed, so a failed run
# leaves the old pairs and no truncated file.
trap 'rm -f "$out.partial" "$roles.partial"' EXIT
# shellcheck disable=SC2086 # the commands are command lines, split on purpose.
$dump_cmd >"$out.partial"
# shellcheck disable=SC2086
$roles_cmd >"$roles.partial"
mv -f "$out.partial" "$out"
mv -f "$roles.partial" "$roles"

# Retention by sorted name (the date), never by listing order. Plain bash 3
# and POSIX tools: DSM's busybox find lacks -printf, macOS's bash lacks mapfile.
count=$(find . -maxdepth 1 -type f -name 'manga-*.dump' | wc -l | tr -d ' ')
excess=$((count - keep))
if ((excess > 0)); then
    find . -maxdepth 1 -type f -name 'manga-*.dump' | sed 's|^\./||' | LC_ALL=C sort |
        head -n "$excess" | while IFS= read -r old; do
        rm -f -- "$old" "${old%.dump}.roles.sql"
    done
fi
echo "backup: wrote $dir/$out; kept $((count < keep ? count : keep))"
