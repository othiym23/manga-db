"""Static checks of deploy/compose.yaml (design: The stack, Reaching it)."""

import json
import re
import subprocess

import pytest

from tests.deploy.conftest import REPO, docker_available

DEPLOY = REPO / "deploy"
SERVICES = {
    "db",
    "rest",
    "auth",
    "storage",
    "imgproxy",
    "api-gw",
    "ts",
    "studio",
    "meta",
    "worker",
    "fetcher",
}

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not docker_available(), reason="Docker is not available"),
]


@pytest.fixture(scope="module")
def config(tmp_path_factory):
    """`docker compose config` with every variable from .env.example set to a
    dummy value."""
    env = tmp_path_factory.mktemp("env") / ".env"
    names = re.findall(
        r"^([A-Z_][A-Z0-9_]*)=", (DEPLOY / ".env.example").read_text(), re.M
    )
    env.write_text("".join(f"{n}=dummy-{n.lower()}\n" for n in names))
    done = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(DEPLOY / "compose.yaml"),
            "--env-file",
            str(env),
            "--profile",
            "studio",
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def env(config, service):
    return config["services"][service].get("environment") or {}


def test_project_name(config):
    assert config["name"] == "manga-megami"


def test_no_wildcard_ports(config):
    for name, svc in config["services"].items():
        for port in svc.get("ports") or []:
            assert port.get("host_ip") == "127.0.0.1", (name, port)


def test_only_db_and_studio_listener_published(config):
    published = {
        (name, p["target"])
        for name, svc in config["services"].items()
        for p in svc.get("ports") or []
    }
    assert published == {("db", 5432), ("api-gw", 8000), ("api-gw", 8001)}


def test_api_listener_on_host_loopback_for_admin_scripts(config):
    # euterpe's host can't reach its own sidecar over the tailnet (2026-12-06),
    # so create_owner.sh and the recovery steps use 127.0.0.1:18000.
    ports = {
        (p["host_ip"], p["published"], p["target"])
        for p in config["services"]["api-gw"]["ports"]
    }
    assert ("127.0.0.1", "18000", 8000) in ports


def test_db_avoids_dsms_postgres(config):
    # DSM's own PostgreSQL holds 127.0.0.1:5432 on euterpe (2026-12-06).
    (port,) = config["services"]["db"]["ports"]
    assert (port["host_ip"], port["published"]) == ("127.0.0.1", "54322")


def test_services_trimmed(config):
    assert set(config["services"]) == SERVICES


def test_studio_behind_profile(config):
    for name in ("studio", "meta"):
        assert config["services"][name].get("profiles") == ["studio"]


def test_images_pinned(config):
    # The worker is built here (its Dockerfile pins its base); the rest are pulled.
    images = {n: s["image"] for n, s in config["services"].items() if "build" not in s}
    assert images["db"] == "supabase/postgres:17.12.0.006"
    assert images["auth"] == "supabase/gotrue:v2.199.0"
    assert images["ts"] == "tailscale/tailscale:v1.106.4"
    for name, image in images.items():
        assert ":" in image and not image.endswith(":latest"), (name, image)


def test_auth_settings(config):
    e = env(config, "auth")
    assert e["GOTRUE_DISABLE_SIGNUP"] == "true"
    assert e["GOTRUE_EXTERNAL_PHONE_ENABLED"] == "false"
    assert e["GOTRUE_EXTERNAL_ANONYMOUS_USERS_ENABLED"] == "false"
    for flag in (
        "GOTRUE_MFA_TOTP_ENROLL_ENABLED",
        "GOTRUE_MFA_TOTP_VERIFY_ENABLED",
        "GOTRUE_MFA_WEB_AUTHN_ENROLL_ENABLED",
        "GOTRUE_MFA_WEB_AUTHN_VERIFY_ENABLED",
    ):
        assert e[flag] == "true", flag
    assert e.get("GOTRUE_MFA_PHONE_ENROLL_ENABLED", "false") == "false"
    assert not any(k.startswith("GOTRUE_SMTP_") for k in e)


def test_pre_request_set(config):
    e = env(config, "rest")
    assert e["PGRST_DB_PRE_REQUEST"] == "public.require_second_factor"
    assert e["PGRST_DB_SCHEMAS"] == "public"


def test_every_service_has_mem_limit(config):
    for name, svc in config["services"].items():
        assert svc.get("mem_limit"), name


def test_ts_sidecar(config):
    e = env(config, "ts")
    assert e["TS_HOSTNAME"] == "manga-megami"
    assert e["TS_USERSPACE"] == "true"
    assert e["TS_SERVE_CONFIG"] == "/config/serve.json"


def test_serve_config_only_api_and_apps():
    serve = json.loads((DEPLOY / "tailscale" / "serve.json").read_text())
    assert serve["TCP"] == {"443": {"HTTPS": True}}
    handlers = [h for web in serve["Web"].values() for h in web["Handlers"].values()]
    assert {"Proxy": "http://api-gw:8000"} in handlers
    assert len(handlers) == 4  # the proxy, the triage page, the shop and the desk


def test_triage_served_by_ts(config):
    serve = json.loads((DEPLOY / "tailscale" / "serve.json").read_text())
    (web,) = serve["Web"].values()
    # Mounted at "/triage/", not "/triage": Tailscale's lookup (v1.106.4
    # getServeHandler) tries path + "/" for "/triage", and serveFileOrDirectory
    # redirects it to "/triage/". A "/triage" mount would instead hand the
    # directory to Go's FileServer, whose redirects are relative (Tailscale
    # rewrites them), rather than the explicit 302 that smoke checks.
    assert "/triage" not in web["Handlers"]
    assert web["Handlers"]["/triage/"] == {"Path": "/srv/triage"}
    assert web["Handlers"]["/"] == {"Proxy": "http://api-gw:8000"}
    mounts = {v["target"]: v for v in config["services"]["ts"]["volumes"]}
    assert mounts["/srv/triage"]["read_only"] is True
    assert mounts["/srv/triage"]["source"].endswith("/triage")


def test_shop_served_by_ts(config):
    serve = json.loads((DEPLOY / "tailscale" / "serve.json").read_text())
    (web,) = serve["Web"].values()
    # "/shop/", not "/shop", for the reason test_triage_served_by_ts gives.
    assert "/shop" not in web["Handlers"]
    assert web["Handlers"]["/shop/"] == {"Path": "/srv/shop"}
    mounts = {v["target"]: v for v in config["services"]["ts"]["volumes"]}
    assert mounts["/srv/shop"]["read_only"] is True
    assert mounts["/srv/shop"]["source"].endswith("/shop")


def test_local_override_publishes_api_and_drops_ts(tmp_path):
    names = re.findall(
        r"^([A-Z_][A-Z0-9_]*)=", (DEPLOY / ".env.example").read_text(), re.M
    )
    envf = tmp_path / ".env"
    envf.write_text("".join(f"{n}=x\n" for n in names))
    done = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(DEPLOY / "compose.yaml"),
            "-f",
            str(DEPLOY / "compose.local.yaml"),
            "--env-file",
            str(envf),
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    cfg = json.loads(done.stdout)
    assert "ts" not in cfg["services"]
    ports = {
        (p["host_ip"], p["published"], p["target"])
        for p in cfg["services"]["api-gw"]["ports"]
    }
    assert ("127.0.0.1", "18000", 8000) in ports


def test_worker_service_shape(config):
    worker = config["services"]["worker"]
    assert worker["restart"] == "unless-stopped"
    assert worker["mem_limit"] == str(256 * 1024 * 1024)
    assert "ports" not in worker
    assert set(worker["depends_on"]) == {"db"}
    assert worker["command"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/discover",
        "schedule",
    ]
    e = env(config, "worker")
    assert e["TZ"] == "Asia/Tokyo"
    assert e["WORKER_AT"] == "03:30"
    assert e["DISCOVER_REPORT_DIR"] == "/reports"
    assert e["DISCOVER_DSN"].startswith("postgresql://discovery_worker:")
    assert e["DISCOVER_DSN"].endswith("@db:5432/postgres")
    (volume,) = worker["volumes"]
    assert volume["source"].endswith("/volumes/worker-reports")
    assert volume["target"] == "/reports"


def test_worker_password_not_in_compose():
    # Only a ${...} reference to the .env variable; never a literal.
    text = (DEPLOY / "compose.yaml").read_text()
    assert "DISCOVERY_WORKER_PASSWORD" in text
    uses = re.findall(r"discovery_worker:([^@\s]*)@", text)
    assert uses == ["${DISCOVERY_WORKER_PASSWORD}"]


def test_worker_password_in_env_example():
    names = re.findall(
        r"^([A-Z_][A-Z0-9_]*)=", (DEPLOY / ".env.example").read_text(), re.M
    )
    assert "DISCOVERY_WORKER_PASSWORD" in names


def test_rest_mem_limit_survives_load(config):
    # #319: PostgREST's memory and swap peaked at 256 MiB under load and it was
    # OOM-killed at 128m.
    assert int(config["services"]["rest"]["mem_limit"]) >= 256 * 1024 * 1024


def test_fetcher_publishes_no_port(config):
    fetcher = config["services"]["fetcher"]
    assert "ports" not in fetcher
    assert "volumes" not in fetcher
    assert fetcher["restart"] == "unless-stopped"
    assert fetcher["mem_limit"] == str(128 * 1024 * 1024)
    assert fetcher["depends_on"]["db"]["condition"] == "service_healthy"


def test_fetcher_env_only_its_dsn(config):
    # No Storage key, no other role's key: its own DSN and the time zone only
    # (spec platform/deployment, No published port).
    e = env(config, "fetcher")
    assert set(e) == {"COVER_FETCH_DSN", "TZ"}
    assert e["TZ"] == "Asia/Tokyo"
    assert e["COVER_FETCH_DSN"] == (
        "postgresql://cover_fetcher:dummy-cover_fetcher_password@db:5432/postgres"
    )


def test_fetcher_no_loopback_flag():
    # Both are for the stack tests' override only (cover-attach D5): either one
    # in the deployed file would let the fetcher reach euterpe's own loopback.
    text = (DEPLOY / "compose.yaml").read_text()
    assert "COVER_FETCH_ALLOW_LOOPBACK" not in text
    assert "COVER_FETCH_LOOPBACK_TO" not in text


def test_fetcher_password_only_by_reference():
    text = (DEPLOY / "compose.yaml").read_text()
    assert re.findall(r"cover_fetcher:([^@\s]*)@", text) == [
        "${COVER_FETCHER_PASSWORD}"
    ]
    names = re.findall(
        r"^([A-Z_][A-Z0-9_]*)=", (DEPLOY / ".env.example").read_text(), re.M
    )
    assert "COVER_FETCHER_PASSWORD" in names


def test_desk_mounted_read_only(config):
    mounts = {v["target"]: v for v in config["services"]["ts"]["volumes"]}
    assert mounts["/srv/desk"]["read_only"] is True
    assert mounts["/srv/desk"]["source"].endswith("/desk")


def test_serve_has_desk_handler():
    serve = json.loads((DEPLOY / "tailscale" / "serve.json").read_text())
    (web,) = serve["Web"].values()
    # "/desk/", not "/desk", for the reason test_triage_served_by_ts gives.
    assert "/desk" not in web["Handlers"]
    assert web["Handlers"]["/desk/"] == {"Path": "/srv/desk"}
    assert list(web["Handlers"])[-1] == "/"


def test_rest_logs_utf8(config):
    # #488: PostgREST logs the body of every 5xx reply to stderr, which is ASCII
    # without a locale: a Japanese character in a 55000 refusal threw there, and
    # the client got a bare 500 with no code.
    assert env(config, "rest")["LANG"] == "C.UTF-8"
