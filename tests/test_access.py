from collections.abc import AsyncIterator
from pathlib import Path

import httpx2
import pytest
from sqlalchemy import select

from tavily_mux.app import create_app
from tavily_mux.common.config import Settings
from tavily_mux.common.time import utc_now
from tavily_mux.persistence.models import ProxyRequest, User


@pytest.fixture
async def workspace(tmp_path: Path) -> AsyncIterator:
    app = create_app(Settings(DATA_DIR=tmp_path, ADMIN_SECRET="test-admin-secret"))
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        csrf = await login(client, "test-admin-secret")
        yield app, client, {"X-CSRF-Token": csrf}


async def login(client, secret):
    response = await client.post("/api/v1/auth/login", json={"secret": secret})
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


async def create_group(client, headers, name):
    response = await client.post("/api/v1/groups", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def create_user(client, headers, group, scope="USER"):
    response = await client.post(
        "/api/v1/users",
        json={"name": f"{group}-{scope}", "group_id": group, "scope": scope},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def create_pool(client, headers, name, groups):
    response = await client.post(
        "/api/v1/pools", json={"name": name, "group_ids": groups}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_scoped_visibility_and_all_write_guards(workspace):
    app, client, headers = workspace
    group_a = await create_group(client, headers, "A")
    group_b = await create_group(client, headers, "B")
    pool_a = await create_pool(client, headers, "A pool", [group_a])
    pool_b = await create_pool(client, headers, "B pool", [group_b])
    shared = await create_pool(client, headers, "Shared", [group_a, group_b])
    viewer = await create_user(client, headers, group_a, "GUEST")
    editor = await create_user(client, headers, group_a)
    key = (
        await client.post(
            f"/api/v1/pools/{pool_b['id']}/keys",
            headers=headers,
            json={"name": "hidden", "api_key": "fake-hidden-api-key"},
        )
    ).json()
    with app.state.context.database.session() as session:
        session.add_all(
            [
                ProxyRequest(
                    id="visible-log",
                    pool_id=pool_a["id"],
                    status_code=200,
                    created_at=utc_now(),
                ),
                ProxyRequest(
                    id="hidden-log", pool_id=pool_b["id"], status_code=500, created_at=utc_now()
                ),
            ]
        )
        session.commit()
    viewer_csrf = await login(client, viewer["secret"])
    viewer_headers = {"X-CSRF-Token": viewer_csrf}
    pools = (await client.get("/api/v1/pools")).json()
    assert {p["id"] for p in pools} == {pool_a["id"], shared["id"]}
    assert next(p for p in pools if p["id"] == shared["id"])["group_ids"] == [group_a]
    groups = (await client.get("/api/v1/groups")).json()
    assert [g["id"] for g in groups] == [group_a]
    logs = (await client.get("/api/v1/logs?page_size=1")).json()
    assert logs["total"] == 1
    assert logs["items"][0]["id"] == "visible-log"
    assert (await client.get(f"/api/v1/logs?pool_id={pool_b['id']}")).json()["total"] == 0
    dashboard = (await client.get("/api/v1/dashboard")).json()
    assert dashboard["pool_count"] == 2
    assert dashboard["requests_today"] == 1
    assert dashboard["success_rate"] == 100
    for path in ["/users", "/settings"]:
        assert (await client.get("/api/v1" + path)).status_code == 403
    for path in [
        f"/pools/{pool_b['id']}",
        f"/pools/{pool_b['id']}/keys",
        f"/pools/{pool_b['id']}/relay-keys",
        f"/pools/{pool_b['id']}/keys/{key['id']}/usage",
    ]:
        assert (await client.get("/api/v1" + path)).status_code == 404
    relays = (await client.get(f"/api/v1/pools/{pool_a['id']}/relay-keys")).json()
    base = f"/api/v1/pools/{pool_a['id']}"
    writes = [
        ("POST", "/api/v1/pools", {"name": "forbidden"}),
        ("PATCH", base, {"name": "forbidden"}),
        ("DELETE", base, None),
        ("POST", base + "/keys", {"name": "x", "api_key": "fake-key-value"}),
        ("POST", base + "/keys/bulk", {"keys": [{"name": "x", "api_key": "fake-key-value"}]}),
        ("PATCH", base + "/keys/anything", {"enabled": False}),
        ("DELETE", base + "/keys/anything", None),
        ("POST", base + "/keys/anything/check", None),
        ("POST", base + "/relay-keys", {"name": "x"}),
        ("PATCH", base + "/relay-keys/" + relays[0]["id"], {"enabled": False}),
        ("DELETE", base + "/relay-keys/" + relays[0]["id"], None),
        ("POST", "/api/v1/groups", {"name": "x"}),
        ("POST", "/api/v1/users", {"name": "x"}),
        ("POST", "/api/v1/settings/test", None),
    ]
    for method, path, body in writes:
        response = await client.request(method, path, headers=viewer_headers, json=body)
        assert response.status_code == 403, (method, path, response.text)
    editor_headers = {"X-CSRF-Token": await login(client, editor["secret"])}
    assert (
        await client.patch(
            f"/api/v1/pools/{shared['id']}",
            json={"name": "Shared renamed", "group_ids": [group_a]},
            headers=editor_headers,
        )
    ).status_code == 200
    assert (
        await client.patch(
            f"/api/v1/pools/{pool_b['id']}", json={"name": "intrusion"}, headers=editor_headers
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/pools/{pool_b['id']}/keys/{key['id']}/check", headers=editor_headers
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/pools",
            json={"name": "intrusion", "group_ids": [group_b]},
            headers=editor_headers,
        )
    ).status_code == 403
    created = await create_pool(client, editor_headers, "editor pool", [group_a])
    assert (
        await client.post(
            f"/api/v1/pools/{created['id']}/keys",
            json={"name": "own", "api_key": "fake-own-api-key"},
            headers=editor_headers,
        )
    ).status_code == 201
    duplicate = await client.post(
        f"/api/v1/pools/{created['id']}/keys",
        json={"name": "duplicate", "api_key": "fake-hidden-api-key"},
        headers=editor_headers,
    )
    assert duplicate.status_code == 409
    assert "B pool" not in duplicate.text
    headers = {"X-CSRF-Token": await login(client, "test-admin-secret")}
    assert set((await client.get(f"/api/v1/pools/{shared['id']}")).json()["group_ids"]) == {
        group_a,
        group_b,
    }
    assert (
        await client.post(
            "/api/v1/pools", headers=headers, json={"name": "empty", "group_ids": []}
        )
    ).status_code == 422


async def test_secret_lifecycle_and_identity_revocation(workspace):
    app, client, headers = workspace
    group = await create_group(client, headers, "Users")
    user = await create_user(client, headers, group, "GUEST")
    with app.state.context.database.session() as session:
        row = session.get(User, user["id"])
        assert row.secret_hash != user["secret"]
        assert row.secret_fingerprint != user["secret"]
    assert "secret" not in (await client.get("/api/v1/users")).json()[0]
    csrf = await login(client, user["secret"])
    identity = (await client.get("/api/v1/auth/me")).json()["actor"]
    assert identity["scope"] == "GUEST"
    assert identity["group_id"] == group
    conflict = await client.put(
        "/api/v1/auth/secret",
        headers={"X-CSRF-Token": csrf},
        json={"current_secret": user["secret"], "new_secret": "test-admin-secret"},
    )
    assert conflict.status_code == 409
    assert (
        await client.put(
            "/api/v1/auth/secret",
            headers={"X-CSRF-Token": csrf},
            json={"current_secret": user["secret"], "new_secret": "new-personal-secret"},
        )
    ).status_code == 204
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"secret": user["secret"]})
    ).status_code == 401
    await login(client, "new-personal-secret")
    cookies = dict(client.cookies)
    headers = {"X-CSRF-Token": await login(client, "test-admin-secret")}
    assert (
        await client.patch(
            f"/api/v1/users/{user['id']}", headers=headers, json={"scope": "ADMIN"}
        )
    ).status_code == 422
    assert (
        await client.patch(
            f"/api/v1/users/{user['id']}", headers=headers, json={"enabled": False}
        )
    ).status_code == 200
    async with httpx2.AsyncClient(
        transport=client._transport, base_url="http://test", cookies=cookies
    ) as other:
        assert (await other.get("/api/v1/auth/me")).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"secret": "new-personal-secret"})
    ).status_code == 401
    await client.patch(f"/api/v1/users/{user['id']}", headers=headers, json={"enabled": True})
    reset = await client.post(f"/api/v1/users/{user['id']}/reset-secret", headers=headers)
    assert reset.status_code == 200
    await login(client, reset.json()["secret"])


async def test_group_migration_deduplicates_and_preserves_pool_credentials(workspace):
    app, client, headers = workspace
    source = await create_group(client, headers, "Source")
    target = await create_group(client, headers, "Target")
    other = await create_group(client, headers, "Other")
    user = await create_user(client, headers, source)
    pool = await create_pool(client, headers, "migrating", [source, target, other])
    plain = await create_pool(client, headers, "single", [source])
    before_relays = (await client.get(f"/api/v1/pools/{pool['id']}/relay-keys")).json()
    assert (
        await client.post("/api/v1/groups/default/delete", json={}, headers=headers)
    ).status_code == 409
    assert (
        await client.post(f"/api/v1/groups/{source}/delete", json={}, headers=headers)
    ).status_code == 409
    invalid = await client.post(
        f"/api/v1/groups/{source}/delete",
        json={"users_target_id": target, "pools_target_id": "missing"},
        headers=headers,
    )
    assert invalid.status_code == 404
    assert (
        next(u for u in (await client.get("/api/v1/users")).json() if u["id"] == user["id"])[
            "group_id"
        ]
        == source
    )
    moved = await client.post(
        f"/api/v1/groups/{source}/delete",
        json={"users_target_id": target, "pools_target_id": target},
        headers=headers,
    )
    assert moved.status_code == 204, moved.text
    assert set((await client.get(f"/api/v1/pools/{pool['id']}")).json()["group_ids"]) == {
        target,
        other,
    }
    assert (await client.get(f"/api/v1/pools/{plain['id']}")).json()["group_ids"] == [target]
    assert before_relays == (await client.get(f"/api/v1/pools/{pool['id']}/relay-keys")).json()
    with app.state.context.database.session() as session:
        assert session.scalar(select(User.group_id).where(User.id == user["id"])) == target
    await login(client, user["secret"])
    assert {p["id"] for p in (await client.get("/api/v1/pools")).json()} == {
        pool["id"],
        plain["id"],
    }


@pytest.mark.parametrize("action", ["scope", "group", "reset", "delete", "migrate"])
async def test_user_administration_revokes_old_sessions(workspace, action):
    _app, client, headers = workspace
    source = await create_group(client, headers, "Source")
    target = await create_group(client, headers, "Target")
    user = await create_user(client, headers, source)
    await login(client, user["secret"])
    user_cookies = dict(client.cookies)
    headers = {"X-CSRF-Token": await login(client, "test-admin-secret")}
    path = f"/api/v1/users/{user['id']}"
    if action == "scope":
        response = await client.patch(path, headers=headers, json={"scope": "GUEST"})
    elif action == "group":
        response = await client.patch(path, headers=headers, json={"group_id": target})
    elif action == "reset":
        response = await client.post(path + "/reset-secret", headers=headers)
    elif action == "delete":
        response = await client.delete(path, headers=headers)
    else:
        response = await client.post(
            f"/api/v1/groups/{source}/delete", headers=headers, json={"users_target_id": target}
        )
    assert response.status_code in {200, 204}, response.text
    async with httpx2.AsyncClient(
        transport=client._transport, base_url="http://test", cookies=user_cookies
    ) as other:
        assert (await other.get("/api/v1/auth/me")).status_code == 401
    assert (await client.get("/api/v1/auth/me")).status_code == 200


async def test_relay_requests_do_not_depend_on_management_users(workspace, monkeypatch):
    app, client, headers = workspace
    group = await create_group(client, headers, "Editors")
    user = await create_user(client, headers, group)
    editor_headers = {"X-CSRF-Token": await login(client, user["secret"])}
    pool = await create_pool(client, editor_headers, "Independent pool", [group])
    assert (
        await client.post(
            f"/api/v1/pools/{pool['id']}/keys",
            headers=editor_headers,
            json={"name": "upstream", "api_key": "fake-independent-upstream-key"},
        )
    ).status_code == 201

    async def fake_send(*args, **kwargs):
        return httpx2.Response(
            200,
            stream=httpx2.ByteStream(b'{"results":[]}'),
            headers={"content-type": "application/json"},
            request=httpx2.Request("POST", "https://upstream.test/search"),
        )

    monkeypatch.setattr(app.state.context.clients, "send", fake_send)
    headers = {"X-CSRF-Token": await login(client, "test-admin-secret")}
    assert (
        await client.delete(f"/api/v1/users/{user['id']}", headers=headers)
    ).status_code == 204
    client.cookies.clear()
    response = await client.post(
        "/search",
        headers={"Authorization": f"Bearer {pool['relay_key']}"},
        json={"query": "test"},
    )
    assert response.status_code == 200
    assert response.json() == {"results": []}
