from collections.abc import Iterable

from rich import box
from rich.console import Group
from rich.table import Table
from rich.text import Text

from apolo_sdk import (
    _ClusterQuotaDefault,
    _QuotaBackfillResult,
    _QuotaPolicyAudit,
    _QuotaSchedule,
    _QuotaScheduleView,
)


class ClusterQuotaDefaultsFormatter:
    def __call__(self, defaults: Iterable[_ClusterQuotaDefault]) -> Table:
        table = Table(
            "Cluster",
            "Revision",
            "Profile ID",
            title="Cluster Quota Defaults",
            title_justify="left",
            box=box.MINIMAL_HEAVY_HEAD,
        )
        for default in defaults:
            table.add_row(
                Text(default.cluster_name),
                str(default.revision),
                str(default.profile_id) if default.profile_id else "—",
            )
        return table


class ClusterQuotaDefaultChangeFormatter:
    def __call__(self, default: _ClusterQuotaDefault) -> Text:
        if default.profile_id is None:
            return Text(
                f"Cleared quota default for cluster {default.cluster_name} "
                f"(revision {default.revision})."
            )
        return Text(
            f"Set quota default for cluster {default.cluster_name} "
            f"to {default.profile_id} (revision {default.revision})."
        )


class QuotaBackfillFormatter:
    def __call__(self, result: _QuotaBackfillResult) -> Text:
        return Text(
            f"Memberships assigned the default quota profile: {result.assigned}."
        )


class QuotaSchedulesFormatter:
    def __call__(self, schedules: Iterable[_QuotaScheduleView]) -> Table:
        table = Table(
            title="Quota Profile Assignments",
            title_justify="left",
            box=box.MINIMAL_HEAVY_HEAD,
        )
        for heading in (
            "Cluster",
            "Organization",
            "Revision",
            "Effective profile",
            "Next transition",
        ):
            table.add_column(heading, overflow="fold")
        for schedule in schedules:
            profile = schedule.effective_profile
            table.add_row(
                Text(schedule.cluster_name),
                Text(schedule.org_name),
                str(schedule.revision),
                Text(f"{profile.name} ({profile.id})" if profile else "—"),
                (
                    schedule.next_transition.isoformat()
                    if schedule.next_transition
                    else "—"
                ),
            )
        return table


class QuotaScheduleFormatter:
    def __call__(self, schedule: _QuotaScheduleView) -> Group:
        metadata = Table(
            title="Quota Profile",
            title_justify="left",
            box=None,
            show_header=False,
            show_edge=False,
        )
        metadata.add_column()
        metadata.add_column(style="bold")
        profile = schedule.effective_profile
        for key, value in (
            ("Cluster", schedule.cluster_name),
            ("Organization", schedule.org_name),
            ("Revision", str(schedule.revision)),
            ("Effective profile", f"{profile.name} ({profile.id})" if profile else "—"),
            (
                "Next transition",
                (
                    schedule.next_transition.isoformat()
                    if schedule.next_transition
                    else "—"
                ),
            ),
        ):
            metadata.add_row(key, Text(value))
        intervals = Table(
            "Profile ID",
            "Starts at (UTC)",
            "Ends at (UTC)",
            title="Quota Profile Schedule",
            title_justify="left",
            box=box.MINIMAL_HEAVY_HEAD,
        )
        for item in schedule.assignments:
            intervals.add_row(
                str(item.profile_id),
                item.starts_at.isoformat(),
                item.ends_at.isoformat() if item.ends_at else "—",
            )
        return Group(metadata, intervals)


class QuotaPolicyAuditFormatter:
    @staticmethod
    def _snapshot(snapshot: _QuotaSchedule | _ClusterQuotaDefault | None) -> Text:
        if snapshot is None:
            return Text("—")
        lines = [f"Revision {snapshot.revision}"]
        if isinstance(snapshot, _ClusterQuotaDefault):
            lines.append(
                str(snapshot.profile_id) if snapshot.profile_id else "No default"
            )
        else:
            for item in snapshot.assignments:
                end = item.ends_at.isoformat() if item.ends_at else "—"
                lines.append(f"{item.profile_id}\n{item.starts_at.isoformat()} → {end}")
        return Text("\n".join(lines))

    def __call__(self, entries: Iterable[_QuotaPolicyAudit]) -> Table:
        table = Table(
            title="Quota Policy Audit", title_justify="left", box=box.MINIMAL_HEAVY_HEAD
        )
        for heading in ("ID", "Time", "Actor", "Action", "Before", "After"):
            table.add_column(heading, overflow="fold")
        for entry in entries:
            table.add_row(
                str(entry.id),
                entry.recorded_at.isoformat(),
                Text(entry.actor),
                Text(entry.action),
                self._snapshot(entry.before),
                self._snapshot(entry.after),
            )
        return table
