# Admin API is experimental,
# remove underscore prefix after stabilizing and making public
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
from multidict import CIMultiDict
from neuro_admin_client import (
    AdminClientBase,
    BackfillQuotaSchedulesRequest as _BackfillQuotaSchedulesRequest,
    Balance as _Balance,
    Cluster as _Cluster,
    ClusterQuotaDefault as _ClusterQuotaDefault,
    ClusterSKU as _ClusterSKU,
    ClusterUser as _ClusterUser,
    ClusterUserRoleType as _ClusterUserRoleType,
    ClusterUserWithInfo as _ClusterUserWithInfo,
    Org as _Org,
    OrgCluster as _OrgCluster,
    OrgUser as _OrgUser,
    OrgUserRoleType as _OrgUserRoleType,
    OrgUserWithInfo as _OrgUserWithInfo,
    ProfileDefinition as _ProfileDefinition,
    ProfileQuota as _ProfileQuota,
    Project as _Project,
    ProjectUser as _ProjectUser,
    ProjectUserRoleType as _ProjectUserRoleType,
    ProjectUserWithInfo as _ProjectUserWithInfo,
    Quota as _Quota,
    QuotaAssignment as _QuotaAssignment,
    QuotaAssignmentChange as _QuotaAssignmentChange,
    QuotaAssignmentPage as _QuotaAssignmentPage,
    QuotaAssignmentPair as _QuotaAssignmentPair,
    QuotaAssignmentSummary as _QuotaAssignmentSummary,
    QuotaBackfillResult as _QuotaBackfillResult,
    QuotaPolicyAudit as _QuotaPolicyAudit,
    QuotaPreview as _QuotaPreview,
    QuotaProfile as _QuotaProfile,
    QuotaProfileAudit as _QuotaProfileAudit,
    QuotaProfileReference as _QuotaProfileReference,
    QuotaProfileView as _QuotaProfileView,
    QuotaSchedule as _QuotaSchedule,
    QuotaScheduleView as _QuotaScheduleView,
    QuotaWindow as _QuotaWindow,
    ReplaceQuotaScheduleRequest as _ReplaceQuotaScheduleRequest,
    SetClusterQuotaDefaultRequest as _SetClusterQuotaDefaultRequest,
    SKUDefinition as _SKUDefinition,
    SKUMetric as _SKUMetric,
    SKUSelector as _SKUSelector,
    UserInfo as _UserInfo,
)
from yarl import URL, Query

from ._config import Config
from ._core import _Core
from ._errors import NotSupportedError
from ._rewrite import rewrite_module
from ._utils import NoPublicConstructor

# Explicit __all__ to re-export neuro_admin_client entities

__all__ = [
    "_Admin",
    "_BackfillQuotaSchedulesRequest",
    "_Balance",
    "_Cluster",
    "_ClusterQuotaDefault",
    "_ClusterSKU",
    "_ClusterUser",
    "_ClusterUserRoleType",
    "_ClusterUserWithInfo",
    "_Org",
    "_OrgCluster",
    "_OrgUser",
    "_OrgUserRoleType",
    "_OrgUserWithInfo",
    "_ProfileDefinition",
    "_ProfileQuota",
    "_Project",
    "_ProjectUser",
    "_ProjectUserRoleType",
    "_ProjectUserWithInfo",
    "_Quota",
    "_QuotaAssignment",
    "_QuotaAssignmentChange",
    "_QuotaAssignmentPage",
    "_QuotaAssignmentPair",
    "_QuotaAssignmentSummary",
    "_QuotaBackfillResult",
    "_QuotaPolicyAudit",
    "_QuotaPreview",
    "_QuotaProfile",
    "_QuotaProfileAudit",
    "_QuotaProfileReference",
    "_QuotaProfileView",
    "_QuotaSchedule",
    "_QuotaScheduleView",
    "_QuotaWindow",
    "_ReplaceQuotaScheduleRequest",
    "_SKUDefinition",
    "_SKUMetric",
    "_SKUSelector",
    "_SetClusterQuotaDefaultRequest",
    "_UserInfo",
]


@rewrite_module
class _Admin(AdminClientBase, metaclass=NoPublicConstructor):
    def __init__(self, core: _Core, config: Config) -> None:
        self._core = core
        self._config = config

    @property
    def _admin_url(self) -> URL:
        url = self._config.admin_url
        if not url:
            raise NotSupportedError("admin API is not supported by server")
        else:
            return url

    @asynccontextmanager
    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | list[dict[str, Any]] | None = None,
        params: Query | None = None,
        headers: CIMultiDict[str] | None = None,
        raise_for_status: bool = True,
    ) -> AsyncIterator[aiohttp.ClientResponse]:
        url = self._admin_url / path
        auth = await self._config._api_auth()
        # The SDK core maps HTTP failures to SDK exceptions, including when
        # inherited client methods request deferred aiohttp error handling.
        async with self._core.request(
            method=method,
            url=url,
            params=params,
            json=json,
            auth=auth,
            headers=headers,
        ) as resp:
            yield resp
