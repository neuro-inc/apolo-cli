from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from io import StringIO
from uuid import UUID

import pytest
from rich.console import Console, RenderableType

from apolo_sdk import _QuotaAssignment, _QuotaPolicyAudit, _QuotaSchedule

from apolo_cli.formatters.quota_assignments import QuotaPolicyAuditFormatter

START = datetime(2026, 12, 11, 14, 27, 36, 673378, tzinfo=timezone.utc)
PROFILE_A = UUID("1d091133-ad47-48c4-8b96-595f3f52a2b2")
PROFILE_B = UUID("6dc02022-f420-4078-b32d-1c68b1092789")


def event(
    before: tuple[_QuotaAssignment, ...], after: tuple[_QuotaAssignment, ...]
) -> _QuotaPolicyAudit:
    return _QuotaPolicyAudit(
        id=14,
        cluster_name="default",
        org_name="testprofiles2",
        actor="ysem",
        action="replace",
        recorded_at=START,
        before=_QuotaSchedule(
            cluster_name="default",
            org_name="testprofiles2",
            revision=1,
            assignments=before,
        ),
        after=_QuotaSchedule(
            cluster_name="default",
            org_name="testprofiles2",
            revision=2,
            assignments=after,
        ),
    )


@pytest.mark.parametrize("color", [False, True], ids=["plain", "color"])
def test_audit_table_narrow_terminal(
    rich_cmp: Callable[[RenderableType | Console], None], color: bool
) -> None:
    current = _QuotaAssignment(profile_id=PROFILE_A, starts_at=START)
    transition = START + timedelta(minutes=10)
    ended = current.model_copy(update={"ends_at": transition})
    added = _QuotaAssignment(profile_id=PROFILE_B, starts_at=transition)
    output = StringIO()
    console = Console(
        file=output,
        width=80,
        force_terminal=color,
        color_system="standard" if color else None,
    )
    changed = event((current,), (ended, added)).model_copy(
        update={"recorded_at": START.astimezone(timezone(timedelta(hours=2)))}
    )
    console.print(QuotaPolicyAuditFormatter()([changed]))
    rich_cmp(console)


def test_onboarding_audit_table(rich_cmp: Callable[[RenderableType], None]) -> None:
    added = _QuotaAssignment(profile_id=PROFILE_A, starts_at=START)
    onboard = event((), (added,))
    onboard = onboard.model_copy(
        update={
            "action": "onboard",
            "before": _QuotaSchedule(
                cluster_name="default", org_name="testprofiles2", revision=0
            ),
            "after": _QuotaSchedule(
                cluster_name="default",
                org_name="testprofiles2",
                revision=1,
                assignments=(added,),
            ),
        }
    )
    rich_cmp(QuotaPolicyAuditFormatter()([onboard]))


def test_repeated_profile_audit_table(
    rich_cmp: Callable[[RenderableType], None],
) -> None:
    current = _QuotaAssignment(profile_id=PROFILE_A, starts_at=START)
    transition = START + timedelta(minutes=1)
    ended = current.model_copy(update={"ends_at": transition})
    continued = current.model_copy(update={"starts_at": transition})
    rich_cmp(QuotaPolicyAuditFormatter()([event((current,), (ended, continued))]))
