from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from decimal import Decimal
from typing import NoReturn

import pytest
from aiohttp import web
from yarl import URL

from apolo_sdk import (
    Action,
    Client,
    ClientError,
    Permission,
    Quota,
    ResourceNotFound,
    Share,
)

from tests import _TestServerFactory

_MakeClient = Callable[..., Client]


@pytest.fixture()
async def mocked_share_client(
    aiohttp_server: _TestServerFactory,
    make_client: _MakeClient,
    token: str,
    request: pytest.FixtureRequest,
) -> AsyncIterator[Client]:
    async def handler(request: web.Request) -> web.Response:
        assert request.headers["Authorization"] == f"Bearer {token}"
        data = await request.json()
        assert data == [{"uri": "storage://bob/resource", "action": "read"}]
        data[0]["action"] = Action.MANAGE.value
        return web.json_response(data, status=web.HTTPCreated.status_code)

    app = web.Application()
    base = "/apis/admin/v1" if getattr(request, "param", False) else "/api/v1"
    app.router.add_post(base + "/users/team:role/permissions", handler)
    srv = await aiohttp_server(app)
    client = make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    )
    yield client
    await client.close()


@pytest.fixture()
async def mocked_revoke_client(
    aiohttp_server: _TestServerFactory,
    make_client: _MakeClient,
    token: str,
    request: pytest.FixtureRequest,
) -> AsyncIterator[Client]:
    async def handler(request: web.Request) -> web.Response:
        assert request.headers["Authorization"] == f"Bearer {token}"
        assert request.query["uri"] == "storage://bob/resource"
        raise web.HTTPNoContent()

    app = web.Application()
    base = "/apis/admin/v1" if getattr(request, "param", False) else "/api/v1"
    app.router.add_delete(base + "/users/team:role/permissions", handler)
    srv = await aiohttp_server(app)
    client = make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    )
    yield client
    await client.close()


@pytest.fixture()
async def mocked_add_role_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> AsyncIterator[Client]:
    async def handler(request: web.Request) -> web.Response:
        data = await request.json()
        assert data["name"].startswith("mycompany/")
        raise web.HTTPCreated()

    app = web.Application()
    app.router.add_post("/users", handler)
    srv = await aiohttp_server(app)
    client = make_client(srv.make_url("/"))
    yield client
    await client.close()


@pytest.fixture()
async def mocked_remove_role_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> AsyncIterator[Client]:
    async def handler(request: web.Request) -> web.Response:
        assert request.match_info["name"].startswith("mycompany:")
        raise web.HTTPNoContent()

    app = web.Application()
    app.router.add_delete("/users/{name}", handler)
    srv = await aiohttp_server(app)
    client = make_client(srv.make_url("/"))
    yield client
    await client.close()


@pytest.fixture()
async def mocked_get_quota_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> AsyncIterator[Client]:
    date = datetime.now(timezone.utc)

    async def handle_get_cluster_user(request: web.Request) -> web.StreamResponse:
        data = {
            "user_name": "denis",
            "role": "admin",
            "user_info": {
                "first_name": "denis",
                "last_name": "admin",
                "email": "denis@domain.name",
                "created_at": date.isoformat(),
            },
            "balance": {
                "credits": "500",
                "spent_credits": "10",
            },
            "quota": {"total_running_jobs": 10},
        }
        return web.json_response(data)

    app = web.Application()
    app.router.add_get(
        "/apis/admin/v1/clusters/{cluster_name}/orgs/test-org/users/{username}",
        handle_get_cluster_user,
    )

    srv = await aiohttp_server(app)

    client = make_client(srv.make_url("/api/v1"))
    yield client
    await client.close()


@pytest.fixture()
async def mocked_get_subroles_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> AsyncIterator[Client]:
    async def handle_get_subroles(request: web.Request) -> web.StreamResponse:
        username = request.match_info["username"]
        data = {
            "subroles": [f"{username}/sub1", f"{username}/sub2", f"{username}/sub3"]
        }
        return web.json_response(data)

    app = web.Application()
    app.router.add_get(
        "/api/v1/users/{username}/subroles",
        handle_get_subroles,
    )

    srv = await aiohttp_server(app)

    client = make_client(srv.make_url("/api/v1"))
    yield client
    await client.close()


class TestUsers:
    async def test_get_quota(self, mocked_get_quota_client: Client) -> None:
        res = await mocked_get_quota_client.users.get_quota()
        assert res == Quota(credits=Decimal("500"), total_running_jobs=10)

    async def test_get_quota_adminless(self, make_client: _MakeClient) -> None:
        async with make_client("https://dev.example.com", admin_url="") as client:
            quota = await client.users.get_quota()
            assert quota.credits is None
            assert quota.total_running_jobs is None

    async def test_share_unknown_user(self, mocked_share_client: Client) -> None:
        with pytest.raises(ResourceNotFound):
            await mocked_share_client.users.share(
                user="not-exists",
                permission=Permission(URL("storage://bob/resource"), Action.READ),
            )

    async def test_share_invalid_name(self, mocked_share_client: Client) -> None:
        with pytest.raises(ValueError):
            await mocked_share_client.users.share(
                user="mycompany/team:role",
                permission=Permission(URL("storage://bob/resource"), Action.READ),
            )

    @pytest.mark.parametrize("mocked_share_client", [False, True], indirect=True)
    async def test_correct_share(
        self, mocked_share_client: Client, request: pytest.FixtureRequest
    ) -> None:
        ret = await mocked_share_client.users.share(
            user="team/role",
            permission=Permission(URL("storage://bob/resource"), Action.READ),
            **(
                {"admin": True}
                if request.node.callspec.params["mocked_share_client"]
                else {}
            ),
        )
        assert ret == Permission(URL("storage://bob/resource"), Action.MANAGE)

    async def test_revoke_unknown_user(self, mocked_revoke_client: Client) -> None:
        with pytest.raises(ResourceNotFound):
            await mocked_revoke_client.users.revoke(
                user="not-exists", uri=URL("storage://bob/resource")
            )

    async def test_revoke_invalid_name(self, mocked_revoke_client: Client) -> None:
        with pytest.raises(ValueError):
            await mocked_revoke_client.users.revoke(
                user="mycompany/team:role", uri=URL("storage://bob/resource")
            )

    @pytest.mark.parametrize("mocked_revoke_client", [False, True], indirect=True)
    async def test_correct_revoke(
        self, mocked_revoke_client: Client, request: pytest.FixtureRequest
    ) -> None:
        await mocked_revoke_client.users.revoke(
            user="team/role",
            uri=URL("storage://bob/resource"),
            **(
                {"admin": True}
                if request.node.callspec.params["mocked_revoke_client"]
                else {}
            ),
        )

    async def test_acl_writes_use_auth_without_admin_url(
        self, aiohttp_server: _TestServerFactory, make_client: _MakeClient
    ) -> None:
        async def grant(request: web.Request) -> web.Response:
            return web.json_response(await request.json(), status=201)

        async def revoke(request: web.Request) -> web.Response:
            return web.Response(status=204)

        app = web.Application()
        app.router.add_post("/api/v1/users/public/permissions", grant)
        app.router.add_delete("/api/v1/users/public/permissions", revoke)
        server = await aiohttp_server(app)
        uri = URL("storage://bob/resource")
        async with make_client(server.make_url("/api/v1"), admin_url="") as client:
            permission = Permission(uri, Action.READ)
            assert (
                await client.users.share("public", permission, admin=True) == permission
            )
            await client.users.revoke("public", uri, admin=True)

    async def test_admin_storage_listing(
        self, aiohttp_server: _TestServerFactory, make_client: _MakeClient
    ) -> None:
        uri = URL("storage://bob/resource")

        async def listing(request: web.Request) -> web.Response:
            assert request.query["uri"] == str(uri)
            item = {"uri": str(uri), "action": "read"}
            if request.path.endswith("/shared"):
                item["user"] = "public"
            return web.json_response([item])

        app = web.Application()
        app.router.add_get(
            "/apis/admin/v1/users/team:role/permissions/storage", listing
        )
        app.router.add_get(
            "/apis/admin/v1/users/team:role/permissions/storage/shared", listing
        )
        server = await aiohttp_server(app)
        async with make_client(
            server.make_url("/api/v1"), admin_url=server.make_url("/apis/admin/v1")
        ) as client:
            assert await client.users.get_acl("team/role", uri=uri, admin=True) == [
                Permission(uri, Action.READ)
            ]
            assert await client.users.get_shares("team/role", uri=uri, admin=True) == [
                Share("public", Permission(uri, Action.READ))
            ]

    async def test_admin_acl_writes_require_storage_or_role(
        self, make_client: _MakeClient
    ) -> None:
        uri = URL("job://bob/resource")
        async with make_client("https://dev.example.com") as client:
            with pytest.raises(ValueError, match="Use a Storage URI or role link"):
                await client.users.share(
                    "public", Permission(uri, Action.READ), admin=True
                )
            with pytest.raises(ValueError, match="Use a Storage URI or role link"):
                await client.users.revoke("public", uri, admin=True)

    async def test_acl_writes_do_not_retry_an_unsupported_admin_route(
        self, aiohttp_server: _TestServerFactory, make_client: _MakeClient
    ) -> None:
        async def list_permissions(request: web.Request) -> web.Response:
            return web.json_response({"permissions": []})

        async def legacy_write(request: web.Request) -> NoReturn:
            pytest.fail("The SDK must not retry the write against Auth.")

        app = web.Application()
        app.router.add_get("/apis/admin/v1/users/public/permissions", list_permissions)
        app.router.add_route("*", "/api/v1/users/public/permissions", legacy_write)
        server = await aiohttp_server(app)
        uri = URL("storage://bob/resource")
        async with make_client(
            server.make_url("/api/v1"), admin_url=server.make_url("/apis/admin/v1")
        ) as client:
            with pytest.raises(ClientError, match="Method Not Allowed"):
                await client.users.share(
                    "public", Permission(uri, Action.READ), admin=True
                )
            with pytest.raises(ClientError, match="Method Not Allowed"):
                await client.users.revoke("public", uri, admin=True)

    async def test_add_role(self, mocked_add_role_client: Client) -> None:
        await mocked_add_role_client.users.add("mycompany/team/role")

    async def test_remove_role(self, mocked_remove_role_client: Client) -> None:
        await mocked_remove_role_client.users.remove("mycompany/team/role")

    async def test_get_subroles(self, mocked_get_subroles_client: Client) -> None:
        res = await mocked_get_subroles_client.users.get_subroles("test")
        assert set(res) == {"test/sub1", "test/sub2", "test/sub3"}

    async def test_remove_role_invalid_name(
        self, mocked_remove_role_client: Client
    ) -> None:
        with pytest.raises(ValueError):
            await mocked_remove_role_client.users.remove("mycompany/team:role")
