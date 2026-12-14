"""create_owner.sh: the owner's account through GoTrue's admin API (README step 6).

Runs under /bin/bash with a fake curl that records its argv, the headers file
and the body it was given."""

import json
import subprocess

import pytest

from tests.deploy.conftest import REPO

SCRIPT = REPO / "scripts" / "deploy" / "create_owner.sh"
PASSWORD = 'pa"ss\\wörd $(x)'

FAKE_CURL = """#!/bin/bash
printf '%s\\n' "$@" > "$REC/argv"
for a in "$@"; do case $a in @*) cp "${a#@}" "$REC/headers";; esac; done
cat > "$REC/body"
echo '{"id":"u1","email":"o@example.invalid","role":"authenticated","aud":"authenticated"}'
"""


@pytest.fixture
def run(tmp_path):
    deploy = tmp_path / "deploy"
    deploy.mkdir()
    (deploy / ".env").write_text("POSTGRES_PASSWORD=pg\nSERVICE_ROLE_KEY=svc.key.sig\n")
    rec = tmp_path / "rec"
    rec.mkdir()
    curl = tmp_path / "curl"
    curl.write_text(FAKE_CURL)
    curl.chmod(0o755)

    def go(stdin):
        done = subprocess.run(
            ["/bin/bash", str(SCRIPT), str(deploy)],
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
            env={
                "PATH": "/usr/bin:/bin:/opt/homebrew/bin",
                "CURL": str(curl),
                "REC": str(rec),
            },
        )
        return done, rec

    return go


def test_posts_escaped_json_to_admin_api(run):
    done, rec = run(f"o@example.invalid\n{PASSWORD}\n{PASSWORD}\n")
    assert done.returncode == 0, done.stderr
    assert json.loads((rec / "body").read_text()) == {
        "email": "o@example.invalid",
        "password": PASSWORD,
        "email_confirm": True,
    }
    argv = (rec / "argv").read_text()
    # The host can't reach its own sidecar over the tailnet: Envoy's API
    # listener on euterpe's loopback instead.
    assert "http://127.0.0.1:18000/auth/v1/admin/users" in argv
    headers = (rec / "headers").read_text().splitlines()
    assert "apikey: svc.key.sig" in headers
    assert "Authorization: Bearer svc.key.sig" in headers


def test_secrets_stay_out_of_argv(run):
    done, rec = run(f"o@example.invalid\n{PASSWORD}\n{PASSWORD}\n")
    argv = (rec / "argv").read_text()
    assert "svc.key.sig" not in argv and "wörd" not in argv


def test_prints_the_user_without_tokens(run):
    done, _ = run(f"o@example.invalid\n{PASSWORD}\n{PASSWORD}\n")
    assert json.loads(done.stdout) == {
        "id": "u1",
        "email": "o@example.invalid",
        "role": "authenticated",
    }


def test_mismatched_passwords_refused(run):
    done, rec = run("o@example.invalid\none\ntwo\n")
    assert done.returncode != 0
    assert "differ" in done.stderr
    assert not (rec / "body").exists()


def test_unreadable_env_refused(run, tmp_path):
    (tmp_path / "deploy" / ".env").unlink()
    done, _ = run("x\ny\ny\n")
    assert done.returncode != 0 and ".env" in done.stderr
