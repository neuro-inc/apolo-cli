from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from rich.console import RenderableType

from apolo_sdk import (
    _ClusterSKU,
    _ProfileQuota,
    _QuotaPreview,
    _QuotaProfileAudit,
    _QuotaProfileView,
    _QuotaWindow,
    _SKUMetric,
    _SKUSelector,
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
    rich_cmp(QuotaProfilesFormatter()([make_profile()]))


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
    rich_cmp(QuotaProfilesFormatter()([]))


def test_empty_sku_list(rich_cmp: RichCmp) -> None:
    rich_cmp(ClusterSKUsFormatter()([]))
