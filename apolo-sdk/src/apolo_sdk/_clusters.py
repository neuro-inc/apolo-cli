# Clusters API is experimental,
# remove underscore prefix after stabilizing and making public
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
from neuro_config_client import (
    AMDGPU as _AMDGPU,
    AMDGPUPreset as _AMDGPUPreset,
    Cluster as _ConfigCluster,
    ConfigClientBase,
    EnergyConfig as _EnergyConfig,
    EnergySchedule as _EnergySchedule,
    EnergySchedulePeriod as _EnergySchedulePeriod,
    IntelGPU as _IntelGPU,
    IntelGPUPreset as _IntelGPUPreset,
    NvidiaGPU as _NvidiaGPU,
    NvidiaGPUPreset as _NvidiaGPUPreset,
    ResourcePoolType as _ResourcePoolType,
    ResourcePreset as _ResourcePreset,
    TPUPreset as _TPUPreset,
    TPUResource as _TPUResource,
)

from ._config import Config
from ._core import _Core
from ._rewrite import rewrite_module
from ._utils import NoPublicConstructor

# Explicit __all__ to re-export neuro_config_client entities

__all__ = [
    "_AMDGPU",
    "_AMDGPUPreset",
    "_Clusters",
    "_ConfigCluster",
    "_EnergyConfig",
    "_EnergySchedule",
    "_EnergySchedulePeriod",
    "_IntelGPU",
    "_IntelGPUPreset",
    "_NvidiaGPU",
    "_NvidiaGPUPreset",
    "_ResourcePoolType",
    "_ResourcePreset",
    "_TPUPreset",
    "_TPUResource",
]


class _ConfigClient(ConfigClientBase):
    def __init__(self, core: _Core, config: Config) -> None:
        super().__init__()

        self._core = core
        self._config = config

    @asynccontextmanager
    async def _request(
        self,
        method: str,
        path: str,
        json: dict[str, Any] | None = None,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> AsyncIterator[aiohttp.ClientResponse]:
        url = self._config.api_url / path
        auth = await self._config._api_auth()
        async with self._core.request(
            method=method,
            url=url,
            params=params,
            json=json,
            auth=auth,
            headers=headers,
        ) as resp:
            yield resp


@rewrite_module
class _Clusters(metaclass=NoPublicConstructor):
    def __init__(self, core: _Core, config: Config) -> None:
        self._client = _ConfigClient(core, config)

    async def list(self) -> list[_ConfigCluster]:
        clusters = await self._client.list_clusters()
        return list(clusters)

    async def add_resource_preset(
        self, cluster_name: str, preset: _ResourcePreset
    ) -> None:
        await self._client.add_resource_preset(cluster_name, preset)

    async def update_resource_preset(
        self, cluster_name: str, preset: _ResourcePreset
    ) -> None:
        await self._client.put_resource_preset(cluster_name, preset)

    async def remove_resource_preset(self, cluster_name: str, preset_name: str) -> None:
        await self._client.delete_resource_preset(cluster_name, preset_name)

    async def get_cluster(self, cluster_name: str) -> _ConfigCluster:
        return await self._client.get_cluster(cluster_name)
