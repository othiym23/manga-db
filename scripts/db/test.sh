#!/usr/bin/env bash
# Apply migrations and run pgTAP files in a throwaway container (mise run db:test).
#   --reverse          run test files in reverse order
#   --migrations DIR   default supabase/migrations
#   --tests DIR        default supabase/tests
#   --snapshot FILE    compare the dump with FILE; by default manga.sql is
#                      compared only when --migrations is left at its default
#   --glossary FILE    check identifiers against FILE (ADR-008); by default
#                      docs/domain/glossary.md, only when --migrations is left
#                      at its default
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/db/lib.sh

migrations=supabase/migrations
tests=supabase/tests
reverse=0
snapshot=""
glossary=""
while (($#)); do
    case $1 in
    --reverse) reverse=1; shift ;;
    --migrations) migrations=$2; shift 2 ;;
    --tests) tests=$2; shift 2 ;;
    --snapshot) snapshot=$2; shift 2 ;;
    --glossary) glossary=$2; shift 2 ;;
    *) echo "usage: test.sh [--reverse] [--migrations DIR] [--tests DIR] [--snapshot FILE] [--glossary FILE]" >&2; exit 2 ;;
    esac
done
if [[ -z "$snapshot" && "$migrations" == supabase/migrations ]]; then
    snapshot=manga.sql
fi
if [[ -z "$glossary" && "$migrations" == supabase/migrations ]]; then
    glossary=docs/domain/glossary.md
fi

[[ -d "$tests" ]] || {
    echo "tests directory not found: $tests" >&2
    exit 1
}
sort_args=()
((reverse)) && sort_args=(-r)
test_list=$(find "$tests" -maxdepth 1 -name '*.test.sql' | LC_ALL=C sort "${sort_args[@]+"${sort_args[@]}"}")
[[ -n "$test_list" ]] || {
    echo "no test files (*.test.sql) in $tests" >&2
    exit 1
}

start_container
apply_migrations "$migrations"

work=$(mktemp -d)
trap 'rm -rf "$work"; cleanup' EXIT

# Snapshot first, so nothing a test file does can change it.
dump_schema >"$work/fresh.sql"

status=0

# ADR-008 naming rule: every catalogued identifier, against the glossary.
if [[ -n "$glossary" ]]; then
    echo "== naming check: $glossary"
    if ! psql_in -tA -F $'\t' <scripts/db/identifiers.sql |
        uv run --locked python scripts/db/naming_check.py --glossary "$glossary"; then
        echo "NAMING CHECK FAILED: identifiers break the ADR-008 naming rule" >&2
        status=1
    fi
fi

while IFS= read -r f; do
    name=$(basename "$f")
    echo "== test: $name"
    # Each file owns its transaction: first statement BEGIN;, last ROLLBACK;.
    body=$(grep -v -e '^[[:space:]]*--' -e '^[[:space:]]*$' "$f" || true)
    if ! head -n 1 <<<"$body" | grep -qi '^BEGIN;' ||
        ! tail -n 1 <<<"$body" | grep -qi '^ROLLBACK;'; then
        echo "TEST FILE FAILED: $name must begin with BEGIN; and end with ROLLBACK;" >&2
        status=1
        continue
    fi
    rc=0
    psql_in -tA <"$f" >"$work/out.txt" 2>&1 || rc=$?
    cat "$work/out.txt"
    if ((rc != 0)); then
        echo "TEST FILE FAILED: $name (psql exit $rc)" >&2
        status=1
    elif ! grep -q '^1\.\.[0-9]' "$work/out.txt"; then
        echo "TEST FILE FAILED: $name emitted no TAP plan (use SELECT plan(n))" >&2
        status=1
    elif grep -q -e '^not ok' -e '^# Looks like you' -e '^# Failed' "$work/out.txt"; then
        echo "TEST FILE FAILED: $name has failed or miscounted assertions" >&2
        status=1
    fi
done <<<"$test_list"

if [[ -n "$snapshot" ]]; then
    if ! diff -u "$snapshot" "$work/fresh.sql" >"$work/snapshot.diff"; then
        echo "manga.sql is stale: $snapshot differs from a fresh dump (run: mise run db:dump)" >&2
        head -40 "$work/snapshot.diff" >&2
        status=1
    fi
fi
exit "$status"
