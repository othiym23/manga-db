#!/usr/bin/env bash
# Regenerate manga.sql from the migrations (mise run db:dump).
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/db/lib.sh

migrations=supabase/migrations
out=manga.sql
while (($#)); do
    case $1 in
    --migrations) migrations=$2; shift 2 ;;
    --out) out=$2; shift 2 ;;
    *) echo "usage: dump.sh [--migrations DIR] [--out FILE]" >&2; exit 2 ;;
    esac
done

start_container
apply_migrations "$migrations"
tmp=$(mktemp)
trap 'rm -f "$tmp"; cleanup' EXIT
dump_schema >"$tmp"
mv "$tmp" "$out"
echo "wrote $out"
