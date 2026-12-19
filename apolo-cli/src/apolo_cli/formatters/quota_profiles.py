from collections.abc import Iterable

from rich import box
from rich.console import Group
from rich.table import Table
from rich.text import Text

from apolo_sdk import (
    _ClusterQuotaDefault,
    _ProfileQuota,
    _QuotaProfile,
    _QuotaProfileAudit,
    _QuotaProfileView,
)


def _quota_summary(profile: _QuotaProfile) -> str:
    lines = []
    for quota in profile.quotas:
        lines.append(
            f"{quota.name}: {quota.limit} {quota.expected_unit} ({quota.mode})"
        )
    return "\n".join(lines)


def _selectors(quota: _ProfileQuota) -> str:
    selectors = []
    for selector in quota.selectors:
        fields = selector.model_dump(mode="json", exclude_none=True)
        selectors.append(
            " AND ".join(f"{key}={value}" for key, value in fields.items())
        )
    return "\nOR ".join(selectors)


class QuotaProfilesFormatter:
    def __call__(
        self,
        profiles: Iterable[_QuotaProfileView],
        default: _ClusterQuotaDefault | None,
    ) -> Table:
        table = Table(
            title="Quota Profiles", title_justify="left", box=box.MINIMAL_HEAVY_HEAD
        )
        for heading in ("ID", "Name", "Cluster", "Version", "Status"):
            table.add_column(heading, overflow="fold")
        if default is not None:
            table.add_column(Text(f"Default ({default.cluster_name})"), overflow="fold")
        table.add_column("Quotas", overflow="fold")
        for profile in profiles:
            cells = [
                Text(str(profile.id)),
                Text(profile.name),
                Text(profile.cluster_name or ""),
                Text(str(profile.version)),
                Text(profile.status),
            ]
            if default is not None:
                cells.append(Text("*" if profile.id == default.profile_id else ""))
            cells.append(Text(_quota_summary(profile)))
            table.add_row(*cells)
        return table


class QuotaProfileFormatter:
    def __call__(self, profile: _QuotaProfileView) -> Group:
        metadata = Table(
            "Field",
            "Value",
            box=box.MINIMAL_HEAVY_HEAD,
            title="Quota Profile",
            title_justify="left",
            title_style="bold",
        )
        fields = (
            ("ID", str(profile.id)),
            ("Name", profile.name),
            ("Cluster", profile.cluster_name or ""),
            ("Version", str(profile.version)),
            ("Status", profile.status),
            ("Created", profile.created_at.isoformat()),
            ("Updated", profile.updated_at.isoformat()),
            (
                "Confirmed",
                profile.confirmed_at.isoformat() if profile.confirmed_at else "—",
            ),
            ("Source", str(profile.source_id) if profile.source_id else "—"),
        )
        for label, value in fields:
            metadata.add_row(label, Text(value, overflow="fold"))
        quotas = Table(
            box=box.MINIMAL_HEAVY_HEAD,
            title="Quota Definitions",
            title_justify="left",
            title_style="bold",
        )
        for heading in ("Quota", "Limit", "Unit", "Mode", "Selectors", "Window"):
            quotas.add_column(heading, overflow="fold")
        for quota in profile.quotas:
            window = "—"
            if quota.window is not None:
                window = f"{quota.window.kind}: {quota.window.duration_seconds}s"
                if quota.window.anchor is not None:
                    window += f"\nAnchor: {quota.window.anchor.isoformat()}"
            quotas.add_row(
                Text(quota.name),
                str(quota.limit),
                quota.expected_unit,
                quota.mode,
                Text(_selectors(quota)),
                Text(window),
            )
        previews = Table(
            "Quota",
            "Matching SKU IDs",
            "Empty selectors",
            "Incompatible SKU IDs",
            box=box.MINIMAL_HEAVY_HEAD,
            title="SKU Matches",
            title_justify="left",
            title_style="bold",
        )
        for preview in profile.preview:
            previews.add_row(
                Text(preview.quota),
                Text("\n".join(str(id) for id in preview.sku_ids) or "—"),
                ", ".join(str(index) for index in preview.empty_selector_indexes)
                or "—",
                Text("\n".join(str(id) for id in preview.incompatible_sku_ids) or "—"),
            )
        return Group(metadata, quotas, previews)


class QuotaProfileAuditFormatter:
    @staticmethod
    def _snapshot(profile: _QuotaProfile | None) -> Text:
        if profile is None:
            return Text("—")
        return Text(
            f"{profile.name} v{profile.version} ({profile.status})\n{_quota_summary(profile)}"
        )

    def __call__(self, entries: Iterable[_QuotaProfileAudit]) -> Table:
        table = Table(
            title="Quota Profile Audit",
            title_justify="left",
            box=box.MINIMAL_HEAVY_HEAD,
        )
        for heading in ("ID", "Time", "Actor", "Action", "Before", "After"):
            table.add_column(heading, overflow="fold")
        for entry in entries:
            table.add_row(
                str(entry.id),
                entry.recorded_at.isoformat(),
                Text(entry.actor),
                entry.action,
                self._snapshot(entry.before),
                self._snapshot(entry.after),
            )
        return table
