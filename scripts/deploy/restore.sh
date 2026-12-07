#!/bin/bash
# Restore a nightly backup pair (backup.sh) into a FRESH database: the db
# container started on an empty data directory. See deploy/README.md,
# "Restore a backup". Run as root on euterpe.
#
# Usage: restore.sh BACKUPS/manga-YYYYMMDD
#   DB_CONTAINER  default manga-megami-db-1
#   DOCKER        default /usr/local/bin/docker
#
# Order matters (restore drill, 2026-12-06): roles first, because pg_dump
# leaves out cluster-level roles and their settings (discovery_worker,
# ADR-007's serializable defaults); then the database, as supabase_admin,
# since much of it (auth, storage, extensions) isn't owned by postgres.
set -euo pipefail
umask 077

prefix=${1:?usage: restore.sh BACKUPS/manga-YYYYMMDD}
prefix=${prefix%.dump}
container=${DB_CONTAINER:-manga-megami-db-1}
docker=${DOCKER:-/usr/local/bin/docker}

for f in "$prefix.dump" "$prefix.roles.sql"; do
    if [ ! -r "$f" ]; then
        echo "restore: cannot read $f" >&2
        exit 1
    fi
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# The image creates most roles at startup, so their CREATE ROLE fails with
# "already exists"; the ALTER ROLE lines after each still apply. Any other
# error stops the restore before the database is touched.
"$docker" exec -i "$container" psql -U supabase_admin -d postgres -q \
    -v ON_ERROR_STOP=0 <"$prefix.roles.sql" 2>"$tmp/roles.err" || true
if grep 'ERROR:' "$tmp/roles.err" | grep -v 'already exists' >"$tmp/unexpected"; then
    echo "restore: the roles step failed:" >&2
    cat "$tmp/unexpected" >&2
    exit 1
fi

"$docker" exec -i "$container" pg_restore --clean --if-exists --exit-on-error \
    --single-transaction -U supabase_admin -d postgres <"$prefix.dump"

users=$("$docker" exec "$container" psql -U supabase_admin -d postgres -qAt \
    -c 'SELECT count(*) FROM auth.users')
migrations=$("$docker" exec "$container" psql -U supabase_admin -d postgres -qAt \
    -c 'SELECT count(*) FROM supabase_migrations.schema_migrations')
echo "restore: restored $prefix ($users users, $migrations migrations)"
