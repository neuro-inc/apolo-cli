"""Cluster defaults and organization quota schedules."""

import asyncio
import json
from typing import TextIO
from uuid import UUID

import click
from pydantic import ValidationError

from apolo_sdk import (
    _BackfillQuotaSchedulesRequest,
    _ClusterQuotaDefault,
    _QuotaAssignmentChange,
    _QuotaAssignmentSummary,
    _QuotaPolicyAudit,
    _QuotaScheduleView,
    _ReplaceQuotaScheduleRequest,
    _SetClusterQuotaDefaultRequest,
)

from .click_types import CLUSTER_ALLOW_UNKNOWN, ORG_ALLOW_UNKNOWN
from .formatters.quota_assignments import (
    ClusterQuotaDefaultChangeFormatter,
    ClusterQuotaDefaultsFormatter,
    QuotaBackfillFormatter,
    QuotaPolicyAuditFormatter,
    QuotaScheduleFormatter,
    QuotaSchedulesFormatter,
)
from .root import Root
from .utils import alias, argument, group, option

_QUOTA_READ_BATCH_SIZE = 10


def _resolve_org(root: Root, org_name: str | None) -> str:
    resolved = root.client.config.org_name if org_name is None else org_name
    if not resolved:
        raise click.UsageError("No organization selected. Specify --org ORG.")
    return resolved


def _print_default(root: Root, default: _ClusterQuotaDefault, output: str) -> None:
    if output == "json":
        click.echo(default.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(default.profile_id) if default.profile_id else "")
    else:
        root.print(ClusterQuotaDefaultChangeFormatter()(default))


def _print_schedule(root: Root, schedule: _QuotaScheduleView, output: str) -> None:
    if output == "json":
        click.echo(schedule.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(schedule.revision))
    else:
        with root.pager():
            root.print(QuotaScheduleFormatter()(schedule))


def _print_audit(root: Root, entries: list[_QuotaPolicyAudit], output: str) -> None:
    if output == "json":
        click.echo(
            json.dumps([entry.model_dump(mode="json") for entry in entries], indent=2)
        )
    elif root.quiet:
        for entry in entries:
            click.echo(str(entry.id))
    else:
        with root.pager():
            root.print(QuotaPolicyAuditFormatter()(entries))


@group(name="defaults")
def quota_default() -> None:
    """Manage the cluster default quota profile.

    These commands require system administration permissions. The default applies
    to future organization joins. Existing assignments do not change.
    Backfill explicitly assigns the default to all unassigned memberships.
    Setting or applying a default confirms its draft profile.

    Writes require the cluster revision returned by list. Conflicts require another read
    and review; commands do not retry stale revisions.
    """


@group(name="assignments")
def quota_assignments() -> None:
    """Manage organization quota schedules.

    Organization managers and administrators can use get for their own organization.
    Other commands require system administration permissions. Use set for an
    immediate replacement, or replace for scheduled changes from a JSON file.
    Revisions belong to each org-cluster membership, independently of profile
    versions. An unassigned membership has revision zero.
    The set command requires an explicit organization argument.
    Other commands use the current CLI organization unless --org is supplied.
    """


@quota_default.command(name="list")
@argument("cluster_name", type=CLUSTER_ALLOW_UNKNOWN, required=False)
@option("--all-clusters", is_flag=True, help="List defaults for every cluster.")
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def list_defaults(
    root: Root, cluster_name: str | None, all_clusters: bool, output: str
) -> None:
    """List cluster default profiles.

    Use the current cluster unless CLUSTER_NAME or --all-clusters is supplied.
    Include clusters without a default profile. Each row shows the default revision.
    """
    if cluster_name is not None and all_clusters:
        raise click.UsageError("Use either CLUSTER_NAME or --all-clusters.")
    if all_clusters:
        clusters = await root.client._admin.list_clusters()
        cluster_names = sorted(cluster.name for cluster in clusters)
    else:
        cluster_names = [cluster_name or root.client.config.cluster_name]
    defaults = []
    for offset in range(0, len(cluster_names), _QUOTA_READ_BATCH_SIZE):
        batch = cluster_names[offset : offset + _QUOTA_READ_BATCH_SIZE]
        defaults.extend(
            await asyncio.gather(
                *[root.client._admin.get_cluster_quota_default(name) for name in batch]
            )
        )
    if output == "json":
        click.echo(
            json.dumps([item.model_dump(mode="json") for item in defaults], indent=2)
        )
    elif root.quiet:
        for item in defaults:
            click.echo(item.cluster_name)
    else:
        with root.pager():
            root.print(ClusterQuotaDefaultsFormatter()(defaults))


@quota_default.command(name="set")
@argument("profile_id", type=click.UUID)
@option(
    "--expected-revision",
    type=click.IntRange(min=0),
    required=True,
    help="Revision returned by list. A stale revision causes a conflict.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def set_default(
    root: Root,
    profile_id: UUID,
    expected_revision: int,
    cluster_name: str | None,
    output: str,
) -> None:
    """Set the default for future joins.

    Existing assignments stay unchanged."""
    default = await root.client._admin.set_cluster_quota_default(
        cluster_name or root.client.config.cluster_name,
        _SetClusterQuotaDefaultRequest(
            expected_revision=expected_revision, profile_id=profile_id
        ),
    )
    _print_default(root, default, output)


@quota_default.command(name="clear")
@option(
    "--expected-revision",
    type=click.IntRange(min=0),
    required=True,
    help="Revision returned by list. A stale revision causes a conflict.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def clear_default(
    root: Root, expected_revision: int, cluster_name: str | None, output: str
) -> None:
    """Clear the cluster default.

    Existing assignments stay unchanged."""
    default = await root.client._admin.set_cluster_quota_default(
        cluster_name or root.client.config.cluster_name,
        _SetClusterQuotaDefaultRequest(
            expected_revision=expected_revision, profile_id=None
        ),
    )
    _print_default(root, default, output)


@quota_default.command(name="backfill")
@option(
    "--expected-revision",
    type=click.IntRange(min=0),
    required=True,
    help="Revision returned by list. A stale revision causes a conflict.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def backfill_default(
    root: Root, expected_revision: int, cluster_name: str | None, output: str
) -> None:
    """Backfill unassigned memberships.

    Assign the default to ALL unassigned memberships in the cluster.

    Existing assignments remain unchanged. The expected revision belongs to the
    cluster default. Repeating a completed backfill assigns zero memberships.
    """
    result = await root.client._admin.backfill_cluster_quota_default(
        cluster_name or root.client.config.cluster_name,
        _BackfillQuotaSchedulesRequest(expected_revision=expected_revision),
    )
    if output == "json":
        click.echo(result.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(result.assigned))
    else:
        root.print(QuotaBackfillFormatter()(result))


@quota_assignments.command(name="list")
@option(
    "--org",
    "org_names",
    type=ORG_ALLOW_UNKNOWN,
    multiple=True,
    help="Filter by organization. Repeat to select multiple organizations.",
)
@option(
    "--cluster",
    "cluster_names",
    type=CLUSTER_ALLOW_UNKNOWN,
    multiple=True,
    help="Filter by cluster. Repeat to select multiple clusters.",
)
@option("--all-orgs", is_flag=True, help="Include all organizations. Override --org.")
@option(
    "--all-clusters", is_flag=True, help="Include all clusters. Override --cluster."
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def list_assignments(
    root: Root,
    org_names: tuple[str, ...],
    cluster_names: tuple[str, ...],
    all_orgs: bool,
    all_clusters: bool,
    output: str,
) -> None:
    """List organization quota assignments.

    Use the current organization and cluster for omitted filters.
    Include existing memberships that match both filters, even without a profile.
    Each --all-* flag overrides its corresponding filter.
    """
    selected_orgs = (
        () if all_orgs else tuple(sorted(set(org_names or (_resolve_org(root, None),))))
    )
    selected_clusters = (
        ()
        if all_clusters
        else tuple(sorted(set(cluster_names or (root.client.config.cluster_name,))))
    )
    if len(selected_orgs) > 100 or len(selected_clusters) > 100:
        raise click.UsageError("Supply at most 100 organizations and 100 clusters.")
    schedules: list[_QuotaAssignmentSummary] = []
    next_pair = None
    while True:
        page = await root.client._admin.list_quota_assignments(
            cluster_names=selected_clusters,
            org_names=selected_orgs,
            next_pair=next_pair,
        )
        schedules.extend(page.items)
        if page.next_pair is None:
            break
        next_pair = page.next_pair

    if output == "json":
        click.echo(
            json.dumps([item.model_dump(mode="json") for item in schedules], indent=2)
        )
    elif root.quiet:
        for item in schedules:
            click.echo(f"{item.cluster_name}/{item.org_name}")
    else:
        with root.pager():
            root.print(QuotaSchedulesFormatter()(schedules))


@quota_assignments.command(name="get")
@option(
    "--org",
    "org_name",
    type=ORG_ALLOW_UNKNOWN,
    default=None,
    help="Use this organization instead of the current CLI organization.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def get_schedule(
    root: Root, org_name: str | None, cluster_name: str | None, output: str
) -> None:
    """Get the schedule and effective profile."""
    schedule = await root.client._admin.get_org_quota_schedule(
        cluster_name or root.client.config.cluster_name, _resolve_org(root, org_name)
    )
    _print_schedule(root, schedule, output)


@quota_assignments.command(name="set")
@argument("org_name", type=ORG_ALLOW_UNKNOWN)
@argument("profile_id", type=click.UUID)
@option(
    "--expected-revision",
    type=click.IntRange(min=0),
    required=True,
    help="Revision returned by get. A stale revision causes a conflict.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def set_schedule(
    root: Root,
    org_name: str,
    profile_id: UUID,
    expected_revision: int,
    cluster_name: str | None,
    output: str,
) -> None:
    """Assign one profile immediately.

    Replace current and future assignments with this profile.

    Admin selects the start time from its database clock. Past intervals remain
    in history. This operation also removes previously scheduled future changes.
    """
    schedule = await root.client._admin.replace_org_quota_schedule(
        cluster_name or root.client.config.cluster_name,
        org_name,
        _ReplaceQuotaScheduleRequest(
            expected_revision=expected_revision,
            assignments=(_QuotaAssignmentChange(profile_id=profile_id),),
        ),
    )
    _print_schedule(root, schedule, output)


@quota_assignments.command(name="replace")
@option(
    "--org",
    "org_name",
    type=ORG_ALLOW_UNKNOWN,
    default=None,
    help="Use this organization instead of the current CLI organization.",
)
@argument("file", type=click.File("r", encoding="utf-8"))
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def replace_schedule(
    root: Root,
    org_name: str | None,
    file: TextIO,
    cluster_name: str | None,
    output: str,
) -> None:
    """Replace assignments from a JSON file.

    FILE contains expected_revision and assignments. Each assignment contains
    profile_id and optional starts_at and ends_at. Use '-' to read stdin.
    Times must be UTC ISO strings. Null starts_at starts the first interval now.
    Intervals must be contiguous; the final ends_at must be null.
    Admin validates profile compatibility, boundaries, and revision conflicts.
    """
    try:
        request = _ReplaceQuotaScheduleRequest.model_validate_json(file.read())
    except ValidationError as exc:
        raise click.ClickException(str(exc)) from exc
    schedule = await root.client._admin.replace_org_quota_schedule(
        cluster_name or root.client.config.cluster_name,
        _resolve_org(root, org_name),
        request,
    )
    _print_schedule(root, schedule, output)


@quota_default.command(name="audit")
@option(
    "--after-id",
    type=click.IntRange(min=0, max=2**63 - 1),
    default=0,
    show_default=True,
    help="Return entries after this audit ID.",
)
@option(
    "--limit",
    type=click.IntRange(min=1, max=100),
    default=100,
    show_default=True,
    help="Maximum entries in this page.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def audit_default(
    root: Root, after_id: int, limit: int, cluster_name: str | None, output: str
) -> None:
    """Show one page of audit history, ordered by ID.

    To read the next page, pass its predecessor's final ID to --after-id.
    Continue until a page contains fewer entries than --limit.
    """
    entries = await root.client._admin.get_cluster_quota_default_audit(
        cluster_name or root.client.config.cluster_name,
        after_id=after_id,
        limit=limit,
    )
    _print_audit(root, entries, output)


@quota_assignments.command(name="audit")
@option(
    "--org",
    "org_name",
    type=ORG_ALLOW_UNKNOWN,
    default=None,
    help="Use this organization instead of the current CLI organization.",
)
@option(
    "--after-id",
    type=click.IntRange(min=0, max=2**63 - 1),
    default=0,
    show_default=True,
    help="Return entries after this audit ID.",
)
@option(
    "--limit",
    type=click.IntRange(min=1, max=100),
    default=100,
    show_default=True,
    help="Maximum entries in this page.",
)
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format.",
)
async def audit_schedule(
    root: Root,
    org_name: str | None,
    after_id: int,
    limit: int,
    cluster_name: str | None,
    output: str,
) -> None:
    """Show one page of audit history, ordered by ID.

    To read the next page, pass its predecessor's final ID to --after-id.
    Continue until a page contains fewer entries than --limit.
    """
    entries = await root.client._admin.get_org_quota_schedule_audit(
        cluster_name or root.client.config.cluster_name,
        _resolve_org(root, org_name),
        after_id=after_id,
        limit=limit,
    )
    _print_audit(root, entries, output)


quota_default.add_command(alias(list_defaults, "ls", deprecated=False))
quota_assignments.add_command(alias(list_assignments, "ls", deprecated=False))
