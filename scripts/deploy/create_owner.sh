#!/bin/bash
# Create the owner's account through GoTrue's admin API (deploy/README.md,
# step 6). Run as root on euterpe, since it reads the root-only .env:
#
#   sudo bash /volume1/docker/manga-megami/create_owner.sh
#
# Usage: create_owner.sh [DEPLOY_DIR]   (default /volume1/docker/manga-megami)
#
# It calls Envoy's API listener on euterpe's loopback (127.0.0.1:18000; set
# API_URL to override): the host can't reach its own sidecar over the tailnet.
#
# The password may hold any character: jq builds the JSON. The service key and
# the password never appear on a command line (ps): curl reads its headers from
# a private temp file and the body from stdin.
set -euo pipefail
umask 077

dir=${1:-/volume1/docker/manga-megami}
curl_cmd=${CURL:-curl}
env_file="$dir/.env"

if [ ! -r "$env_file" ]; then
    echo "create_owner: cannot read $env_file (run as root)" >&2
    exit 1
fi
url=${API_URL:-http://127.0.0.1:18000}
key=$(sed -n 's/^SERVICE_ROLE_KEY=//p' "$env_file")
if [ -z "$key" ]; then
    echo "create_owner: $env_file lacks SERVICE_ROLE_KEY" >&2
    exit 1
fi

read -r -p 'Email: ' email
read -r -s -p 'Password: ' password
echo >&2
read -r -s -p 'Password again: ' again
echo >&2
if [ "$password" != "$again" ]; then
    echo "create_owner: the passwords differ" >&2
    exit 1
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf 'apikey: %s\nAuthorization: Bearer %s\nContent-Type: application/json\n' \
    "$key" "$key" > "$tmp/headers"

jq -n --arg email "$email" --arg password "$password" \
    '{email: $email, password: $password, email_confirm: true}' |
    "$curl_cmd" -sS --fail-with-body -X POST "$url/auth/v1/admin/users" \
        -H "@$tmp/headers" --data-binary @- > "$tmp/response" || {
    echo "create_owner: the admin API refused:" >&2
    cat "$tmp/response" >&2
    exit 1
}
jq -c '{id, email, role}' "$tmp/response"
