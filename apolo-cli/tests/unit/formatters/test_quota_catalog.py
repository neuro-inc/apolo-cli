from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from rich.console import Group, RenderableType

from apolo_sdk import (
    _ClusterQuotaDefault,
    _ClusterSKU,
    _ProfileQuota,
    _QuotaAssignment,
    _QuotaAssignmentSummary,
    _QuotaBackfillResult,
    _QuotaPolicyAudit,
    _QuotaPreview,
    _QuotaProfileAudit,
    _QuotaProfileReference,
    _QuotaProfileView,
    _QuotaSchedule,
    _QuotaScheduleView,
    _QuotaWindow,
    _SKUMetric,
    _SKUSelector,
)

from apolo_cli.formatters.quota_assignments import (
    ClusterQuotaDefaultChangeFormatter,
    ClusterQuotaDefaultsFormatter,
    QuotaBackfillFormatter,
    QuotaPolicyAuditFormatter,
    QuotaScheduleFormatter,
    QuotaSchedulesFormatter,
)
from apolo_cli.formatters.quota_profiles import (
    QuotaProfileAuditFormatter,
    QuotaProfileFormatter,
    QuotaProfilesFormatter,
)
from apolo_cli.formatters.skus import ClusterSKUFormatter, ClusterSKUsFormatter

RichCmp = Callable[[RenderableType], None]
SKU_ID = UUID("00000000-0000-0000-0000-000000000123")
PROFILE_ID = UUID("00000000-0000-0000-0000-000000000456")
STAMP = datetime(2026, 12, 3, tzinfo=timezone.utc)


def make_profile() -> _QuotaProfileView:
    return _QuotaProfileView(
        id=PROFILE_ID,
        name="cpu[bold]literal[/bold]",
        cluster_name="dev",
        version=2,
        status="draft",
        created_at=STAMP,
        updated_at=STAMP,
        quotas=(
            _ProfileQuota(
                name="cpu",
                selectors=(_SKUSelector(service="compute", metric="cpu"),),
                expected_unit="count",
                limit=Decimal("4.000000000000000001"),
                mode="hard",
            ),
            _ProfileQuota(
                name="ram",
                selectors=(_SKUSelector(sku_id=SKU_ID), _SKUSelector(metric="ram")),
                expected_unit="gib",
                limit=Decimal("16"),
                mode="soft",
                window=_QuotaWindow(kind="fixed", duration_seconds=86400, anchor=STAMP),
            ),
        ),
        preview=(
            _QuotaPreview(
                quota="cpu",
                sku_ids=(SKU_ID,),
                empty_selector_indexes=(),
                incompatible_sku_ids=(),
            ),
            _QuotaPreview(
                quota="ram",
                sku_ids=(SKU_ID,),
                empty_selector_indexes=(1,),
                incompatible_sku_ids=(SKU_ID,),
            ),
        ),
    )


def test_profile_list_table(rich_cmp: RichCmp) -> None:
    rich_cmp(
        QuotaProfilesFormatter()(
            [make_profile()],
            _ClusterQuotaDefault(cluster_name="dev", revision=1, profile_id=PROFILE_ID),
        )
    )


def test_profile_details_table(rich_cmp: RichCmp) -> None:
    rich_cmp(QuotaProfileFormatter()(make_profile()))


def test_profile_audit_table(rich_cmp: RichCmp) -> None:
    profile = make_profile()
    entries = [
        _QuotaProfileAudit(
            id=1,
            profile_id=profile.id,
            actor="admin[bold]literal[/bold]",
            action="delete",
            recorded_at=STAMP,
            before=profile,
            after=None,
        )
    ]
    rich_cmp(QuotaProfileAuditFormatter()(entries))


def test_sku_list_table(rich_cmp: RichCmp) -> None:
    sku = _ClusterSKU(
        id=SKU_ID,
        cluster_name="dev",
        name="CPU[bold]literal[/bold]",
        service="compute",
        tier="default",
        metric=_SKUMetric(name="cpu", unit="count"),
        internal_metric=_SKUMetric(name="millicpu", unit="count"),
    )
    rich_cmp(ClusterSKUsFormatter()([sku]))


def test_sku_detail_table(rich_cmp: RichCmp) -> None:
    sku = _ClusterSKU(
        id=SKU_ID,
        cluster_name="dev",
        name="RAM",
        service="compute",
        tier="default",
        metric=_SKUMetric(name="ram", unit="gib"),
        internal_metric=_SKUMetric(name="ram", unit="gb"),
        description="RAM allocation [literal]",
    )
    rich_cmp(ClusterSKUFormatter()(sku))


def test_empty_profile_list(rich_cmp: RichCmp) -> None:
    rich_cmp(QuotaProfilesFormatter()([], _ClusterQuotaDefault(cluster_name="dev")))


def test_profile_list_without_cluster_marker(rich_cmp: RichCmp) -> None:
    rich_cmp(QuotaProfilesFormatter()([make_profile()], None))


def test_empty_sku_list(rich_cmp: RichCmp) -> None:
    rich_cmp(ClusterSKUsFormatter()([]))


def test_quota_assignment_list(rich_cmp: RichCmp) -> None:
    rich_cmp(
        QuotaSchedulesFormatter()(
            [
                _QuotaAssignmentSummary(
                    cluster_name="dev[bold]literal[/bold]",
                    org_name="org[bold]literal[/bold]",
                    revision=2,
                    effective_profile=_QuotaProfileReference(
                        id=make_profile().id, name=make_profile().name
                    ),
                    next_transition=datetime(2027, 1, 1, tzinfo=timezone.utc),
                ),
                _QuotaAssignmentSummary(cluster_name="dev", org_name="unassigned"),
                _QuotaAssignmentSummary(
                    cluster_name="other",
                    org_name="org",
                    revision=1,
                    effective_profile=_QuotaProfileReference(
                        id=make_profile().id, name=make_profile().name
                    ),
                ),
            ]
        )
    )


def test_empty_quota_assignment_list(rich_cmp: RichCmp) -> None:
    rich_cmp(QuotaSchedulesFormatter()([]))


def test_quota_assignment_schedule(rich_cmp: RichCmp) -> None:
    transition = datetime(2027, 1, 1, tzinfo=timezone.utc)
    profile = make_profile()
    schedule = _QuotaScheduleView(
        cluster_name="dev",
        org_name="org[bold]literal[/bold]",
        revision=2,
        effective_profile=profile,
        next_transition=transition,
        assignments=(
            _QuotaAssignment(
                profile_id=profile.id, starts_at=STAMP, ends_at=transition
            ),
            _QuotaAssignment(profile_id=UUID(int=2), starts_at=transition),
        ),
    )
    rich_cmp(QuotaScheduleFormatter()(schedule))


def test_empty_quota_assignment_schedule(rich_cmp: RichCmp) -> None:
    rich_cmp(
        QuotaScheduleFormatter()(
            _QuotaScheduleView(cluster_name="dev", org_name="unassigned")
        )
    )


@pytest.mark.parametrize("profile_id", [PROFILE_ID, None], ids=["set", "cleared"])
def test_cluster_quota_default(rich_cmp: RichCmp, profile_id: UUID | None) -> None:
    rich_cmp(
        ClusterQuotaDefaultChangeFormatter()(
            _ClusterQuotaDefault(
                cluster_name="dev[bold]literal[/bold]",
                revision=2,
                profile_id=profile_id,
            )
        )
    )


def test_cluster_quota_defaults_list(rich_cmp: RichCmp) -> None:
    rich_cmp(
        ClusterQuotaDefaultsFormatter()(
            [
                _ClusterQuotaDefault(
                    cluster_name="dev", revision=1, profile_id=PROFILE_ID
                ),
                _ClusterQuotaDefault(cluster_name="unassigned"),
            ]
        )
    )


def test_empty_cluster_quota_defaults(rich_cmp: RichCmp) -> None:
    rich_cmp(ClusterQuotaDefaultsFormatter()([]))


def test_cluster_quota_default_audit(rich_cmp: RichCmp) -> None:
    default = _ClusterQuotaDefault(
        cluster_name="dev", revision=1, profile_id=PROFILE_ID
    )
    cleared = _ClusterQuotaDefault(cluster_name="dev", revision=2)
    rich_cmp(
        QuotaPolicyAuditFormatter()(
            [
                _QuotaPolicyAudit(
                    id=1,
                    cluster_name="dev",
                    org_name=None,
                    actor="admin[bold]literal[/bold]",
                    action="set_default",
                    recorded_at=STAMP,
                    before=None,
                    after=default,
                ),
                _QuotaPolicyAudit(
                    id=2,
                    cluster_name="dev",
                    org_name=None,
                    actor="admin",
                    action="set_default",
                    recorded_at=STAMP,
                    before=default,
                    after=cleared,
                ),
            ]
        )
    )


def test_quota_assignment_audit(rich_cmp: RichCmp) -> None:
    transition = datetime(2027, 1, 1, tzinfo=timezone.utc)
    before = _QuotaSchedule(
        cluster_name="dev",
        org_name="org",
        revision=1,
        assignments=(_QuotaAssignment(profile_id=PROFILE_ID, starts_at=STAMP),),
    )
    after = _QuotaSchedule(
        cluster_name="dev",
        org_name="org",
        revision=2,
        assignments=(
            _QuotaAssignment(
                profile_id=PROFILE_ID, starts_at=STAMP, ends_at=transition
            ),
            _QuotaAssignment(profile_id=UUID(int=2), starts_at=transition),
        ),
    )
    rich_cmp(
        QuotaPolicyAuditFormatter()(
            [
                _QuotaPolicyAudit(
                    id=1,
                    cluster_name="dev",
                    org_name="org",
                    actor="admin",
                    action="replace",
                    recorded_at=STAMP,
                    before=before,
                    after=after,
                ),
                _QuotaPolicyAudit(
                    id=2,
                    cluster_name="dev",
                    org_name="org",
                    actor="admin",
                    action="leave",
                    recorded_at=transition,
                    before=after,
                    after=None,
                ),
            ]
        )
    )


def test_empty_quota_policy_audit(rich_cmp: RichCmp) -> None:
    rich_cmp(QuotaPolicyAuditFormatter()([]))


@pytest.mark.parametrize("assigned", [0, 3])
def test_quota_backfill_result(rich_cmp: RichCmp, assigned: int) -> None:
    rich_cmp(QuotaBackfillFormatter()(_QuotaBackfillResult(assigned=assigned)))


def test_profile_list_without_default(rich_cmp: RichCmp) -> None:
    rich_cmp(
        QuotaProfilesFormatter()(
            [make_profile()], _ClusterQuotaDefault(cluster_name="dev")
        )
    )


def test_global_profile_blank_cluster(rich_cmp: RichCmp) -> None:
    profile = make_profile()
    definition = profile.model_dump()
    definition["cluster_name"] = None
    # Global profiles use template selectors, not exact cluster SKU IDs.
    definition["quotas"][1]["selectors"] = ({"metric": "ram"},)
    profile = _QuotaProfileView.model_validate(definition)
    rich_cmp(
        Group(
            QuotaProfilesFormatter()(
                [profile], _ClusterQuotaDefault(cluster_name="dev")
            ),
            QuotaProfileFormatter()(profile),
        )
    )
