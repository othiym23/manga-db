"""trim_envoy derives deploy/envoy/ from upstream's Envoy files (design: The
stack; Studio is never on the tailnet)."""

import trim_envoy

from conftest import REPO

ENVOY = REPO / "deploy" / "envoy"


def route(name, cluster, prefix="/x"):
    return {"name": name, "match": {"prefix": prefix}, "route": {"cluster": cluster}}


def listener(routes):
    return {
        "name": "supabase",
        "address": {"socket_address": {"address": "0.0.0.0", "port_value": 8000}},
        "filter_chains": [
            {
                "filters": [
                    {
                        "typed_config": {
                            "route_config": {"virtual_hosts": [{"routes": routes}]}
                        }
                    }
                ]
            }
        ],
    }


UPSTREAM = {
    "resources": [
        listener(
            [
                route("auth-v1-protected", "auth", "/auth/v1/"),
                route("functions-v1-all", "functions", "/functions/v1/"),
                route("storage-v1", "storage", "/storage/v1/"),
                route("rest-v1-protected", "rest", "/rest/v1/"),
                route("graphql-v1-protected", "rest", "/graphql/v1"),
                route("realtime-v1-ws-protected", "realtime", "/realtime/v1/"),
                route("pg-protected", "meta", "/pg/"),
                route("studio", "studio", "/"),
            ]
        )
    ]
}


def names(listener_):
    return [r["name"] for r in trim_envoy._routes(listener_)]


def test_api_listener_keeps_only_api_routes():
    api, _ = trim_envoy.trim_lds(UPSTREAM)["resources"]
    assert api["name"] == "supabase"
    assert api["address"]["socket_address"]["port_value"] == 8000
    assert names(api) == ["auth-v1-protected", "storage-v1", "rest-v1-protected"]


def test_studio_listener_on_8001_with_studio_routes():
    _, studio = trim_envoy.trim_lds(UPSTREAM)["resources"]
    assert studio["name"] == "supabase_studio"
    assert studio["address"]["socket_address"]["port_value"] == 8001
    assert names(studio) == ["pg-protected", "studio"]


def test_dropped_clusters():
    cds = {
        "resources": [{"name": n} for n in ("auth", "realtime", "functions", "studio")]
    }
    assert [c["name"] for c in trim_envoy.trim_cds(cds)["resources"]] == [
        "auth",
        "studio",
    ]


def test_multiline_strings_stay_literal():
    assert "|\n" in trim_envoy.dump({"code": "a\nb\n"})


def test_committed_config_has_no_studio_on_api_listener():
    import yaml

    lds = yaml.safe_load((ENVOY / "lds.template.yaml").read_text())
    api, studio = lds["resources"]
    clusters = {trim_envoy._cluster(r) for r in trim_envoy._routes(api)}
    assert clusters == {"auth", "rest", "storage"}
    assert studio["address"]["socket_address"]["port_value"] == 8001


def principal(var):
    return {"header": {"name": "apikey", "string_match": {"exact": "${" + var + "}"}}}


def test_drops_principals_for_unused_keys():
    # This stack uses only the legacy HS256 keys; Envoy rejects a matcher whose
    # exact value is empty, which the unset asymmetric/opaque keys become.
    policy = {
        "principals": [
            principal("SERVICE_ROLE_KEY"),
            principal("SERVICE_ROLE_KEY_ASYMMETRIC"),
            principal("SUPABASE_SECRET_KEY"),
            principal("ANON_KEY_ASYMMETRIC"),
            principal("SUPABASE_PUBLISHABLE_KEY"),
        ]
    }
    assert trim_envoy.drop_unused_keys(policy) == {
        "principals": [principal("SERVICE_ROLE_KEY")]
    }


def test_committed_config_has_no_unused_key_matchers():
    text = (ENVOY / "lds.template.yaml").read_text()
    for var in trim_envoy.UNUSED_KEYS:
        assert (
            f"exact: ${{{var}}}" not in text and f"exact: '${{{var}}}'" not in text
        ), var
