from collections.abc import Callable
from uuid import UUID

import pytest
from aiohttp import web
from yarl import URL

from apolo_sdk import (
    AuthError,
    AuthorizationError,
    Client,
    IllegalArgumentError,
    NotSupportedError,
    ResourceNotFound,
    _ProfileDefinition,
    _QuotaAssignmentChange,
    _ReplaceQuotaScheduleRequest,
    _SetClusterQuotaDefaultRequest,
    _SKUDefinition,
    _SKUMetric,
)

from tests import _TestServerFactory

_MakeClient = Callable[..., Client]


async def test_not_supported_admin_api(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    app = web.Application()

    srv = await aiohttp_server(app)

    async with make_client(srv.make_url("/api/v1"), admin_url=URL()) as client:
        with pytest.raises(
            NotSupportedError, match="admin API is not supported by server"
        ):
            await client._admin.get_cluster_user("default", "test")


async def test_quota_profile_inherited_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    definition = _ProfileDefinition.model_validate(
        {
            "name": "dev-cpu",
            "cluster_name": "dev",
            "quotas": [
                {
                    "name": "cpu",
                    "selectors": [{"service": "compute", "metric": "cpu"}],
                    "expected_unit": "count",
                    "limit": "4.0000000000000000001",
                    "mode": "hard",
                }
            ],
        }
    )
    profile_id = UUID("bb850b7a-5a39-4a06-bc72-91e415187b2f")

    async def create(request: web.Request) -> web.Response:
        payload = await request.json()
        assert payload == definition.model_dump(mode="json", exclude_none=True)
        assert request.headers["Authorization"].startswith("Bearer ")
        return web.json_response(
            {
                **payload,
                "id": str(profile_id),
                "version": 1,
                "status": "draft",
                "created_at": "2026-12-01T00:00:00Z",
                "updated_at": "2026-12-01T00:00:00Z",
                "preview": [],
            },
            status=201,
        )

    app = web.Application()
    app.router.add_post("/apis/admin/v1/quota_profiles", create)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    ) as client:
        profile = await client._admin.create_quota_profile(definition)
    assert profile.id == profile_id
    assert profile.as_definition() == definition


@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_quota_profile_sdk_errors(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient, status: int
) -> None:
    async def fail(request: web.Request) -> web.Response:
        return web.json_response({"error": "profile access denied"}, status=status)

    app = web.Application()
    app.router.add_post("/quota_profiles/{id}/confirm", fail)
    srv = await aiohttp_server(app)
    error = {
        400: IllegalArgumentError,
        401: AuthError,
        403: AuthorizationError,
        404: ResourceNotFound,
    }[status]
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/")
    ) as client:
        with pytest.raises(error, match="profile access denied"):
            await client._admin.confirm_quota_profile(
                UUID("bb850b7a-5a39-4a06-bc72-91e415187b2f")
            )


async def test_sku_inherited_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    definition = _SKUDefinition(
        name="cpu",
        service="compute",
        tier="default",
        metric=_SKUMetric(name="cpu", unit="count"),
        internal_metric=_SKUMetric(name="millicpu", unit="count"),
    )
    sku_id = UUID("00000000-0000-0000-0000-000000000123")

    async def create(request: web.Request) -> web.Response:
        payload = await request.json()
        assert payload == definition.model_dump(mode="json")
        assert request.headers["Authorization"].startswith("Bearer ")
        return web.json_response(
            {**payload, "id": str(sku_id), "cluster_name": "dev"}, status=201
        )

    app = web.Application()
    app.router.add_post("/apis/admin/v1/clusters/dev/skus", create)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    ) as client:
        sku = await client._admin.create_cluster_sku("dev", definition)
    assert sku.id == sku_id
    assert sku.as_definition() == definition


async def test_sku_sdk_authorization_error(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    async def fail(request: web.Request) -> web.Response:
        return web.json_response({"error": "Cluster billing access denied"}, status=403)

    app = web.Application()
    app.router.add_get("/clusters/dev/skus", fail)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/")
    ) as client:
        with pytest.raises(AuthorizationError, match="Cluster billing access denied"):
            await client._admin.list_cluster_skus("dev")


async def test_quota_default_and_schedule_inherited_client(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    calls: list[str] = []

    async def handler(request: web.Request) -> web.Response:
        calls.append(request.path)
        assert request.headers["Authorization"].startswith("Bearer ")
        if request.path.endswith("/audit"):
            assert dict(request.query) == {"after_id": "7", "limit": "10"}
            return web.json_response([])
        assert await request.json() == {"expected_revision": 2, "profile_id": None}
        return web.json_response(
            {"cluster_name": "dev", "revision": 3, "profile_id": None}
        )

    app = web.Application()
    app.router.add_route("*", "/apis/admin/v1/{path:.*}", handler)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    ) as client:
        result = await client._admin.set_cluster_quota_default(
            "dev", _SetClusterQuotaDefaultRequest(expected_revision=2, profile_id=None)
        )
        assert result.revision == 3
        assert (
            await client._admin.get_org_quota_schedule_audit(
                "dev", "org", after_id=7, limit=10
            )
            == []
        )
    assert calls == [
        "/apis/admin/v1/clusters/dev/quota_profile_default",
        "/apis/admin/v1/clusters/dev/orgs/org/quota_profiles/audit",
    ]


async def test_assignment_conflict_is_not_retried(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    calls = 0

    async def conflict(request: web.Request) -> web.Response:
        nonlocal calls
        calls += 1
        return web.json_response(
            {"error": "Quota schedule revision conflict"}, status=409
        )

    app = web.Application()
    app.router.add_put("/clusters/dev/orgs/org/quota_profiles", conflict)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/")
    ) as client:
        with pytest.raises(
            IllegalArgumentError, match="Quota schedule revision conflict"
        ):
            await client._admin.replace_org_quota_schedule(
                "dev",
                "org",
                _ReplaceQuotaScheduleRequest(
                    expected_revision=0,
                    assignments=(_QuotaAssignmentChange(profile_id=UUID(int=1)),),
                ),
            )
    assert calls == 1


async def test_bulk_assignment_sdk_pages(
    aiohttp_server: _TestServerFactory, make_client: _MakeClient
) -> None:
    calls = 0

    async def handler(request: web.Request) -> web.Response:
        nonlocal calls
        calls += 1
        assert request.headers["Authorization"].startswith("Bearer ")
        assert request.query.getall("cluster_name") == ["dev", "other"]
        assert request.query.getall("org_name") == ["org"]
        assert request.query["page_size"] == "1"
        if calls == 1:
            assert "next_org_name" not in request.query
            return web.json_response(
                {
                    "items": [
                        {
                            "cluster_name": "dev",
                            "org_name": "org",
                            "revision": 1,
                            "effective_profile": {
                                "id": str(UUID(int=1)),
                                "name": "CPU",
                            },
                        }
                    ],
                    "next_pair": {"cluster_name": "dev", "org_name": "org"},
                    "evaluated_at": "2026-12-15T00:00:00Z",
                }
            )
        assert request.query["next_cluster_name"] == "dev"
        assert request.query["next_org_name"] == "org"
        return web.json_response(
            {
                "items": [{"cluster_name": "other", "org_name": "org", "revision": 0}],
                "next_pair": None,
                "evaluated_at": "2026-12-15T00:00:01Z",
            }
        )

    app = web.Application()
    app.router.add_get("/apis/admin/v1/quota_profile_assignments", handler)
    srv = await aiohttp_server(app)
    async with make_client(
        srv.make_url("/api/v1"), admin_url=srv.make_url("/apis/admin/v1")
    ) as client:
        first = await client._admin.list_quota_assignments(
            cluster_names=("dev", "other"), org_names=("org",), page_size=1
        )
        assert first.items[0].effective_profile is not None
        assert first.items[0].effective_profile.name == "CPU"
        second = await client._admin.list_quota_assignments(
            cluster_names=("dev", "other"),
            org_names=("org",),
            page_size=1,
            next_pair=first.next_pair,
        )
        assert second.items[0].effective_profile is None
        assert second.next_pair is None
    assert calls == 2
