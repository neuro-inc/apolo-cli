import json
from collections.abc import Callable
from pathlib import Path
from unittest import mock
from uuid import UUID

import pytest

from apolo_sdk import (
    Config,
    IllegalArgumentError,
    _Admin,
    _BackfillQuotaSchedulesRequest,
    _Balance,
    _Cluster,
    _ClusterQuotaDefault,
    _ClusterUserRoleType,
    _OrgCluster,
    _Quota,
    _QuotaAssignmentChange,
    _QuotaBackfillResult,
    _QuotaPolicyAudit,
    _QuotaScheduleView,
    _ReplaceQuotaScheduleRequest,
    _SetClusterQuotaDefaultRequest,
)

from .conftest import SysCapWithCode

_RunCli = Callable[[list[str]], SysCapWithCode]
PROFILE_ID = UUID(int=1)
DEFAULT = _ClusterQuotaDefault(
    cluster_name="default", revision=1, profile_id=PROFILE_ID
)
SCHEDULE = _QuotaScheduleView.model_validate(
    {
        "cluster_name": "default",
        "org_name": "org",
        "revision": 2,
        "assignments": [
            {"profile_id": str(PROFILE_ID), "starts_at": "2026-12-10T00:00:00Z"}
        ],
        "next_transition": "2030-01-01T00:00:00Z",
    }
)


@pytest.mark.parametrize(
    ("org_args", "selected_orgs"),
    [
        ([], {"org"}),
        (["--org", "team"], {"team"}),
        (["--org", "team", "--org", "org", "--org", "team"], {"org", "team"}),
        (["--org", "absent"], {"absent"}),
        (["--all-orgs"], {"org", "team", "extra"}),
        (["--org", "absent", "--all-orgs"], {"org", "team", "extra"}),
    ],
)
@pytest.mark.parametrize(
    ("cluster_args", "selected_clusters"),
    [
        ([], ["default"]),
        (["--cluster", "other"], ["other"]),
        (
            ["--cluster", "other", "--cluster", "default", "--cluster", "other"],
            ["default", "other"],
        ),
        (["--all-clusters"], ["default", "other"]),
        (["--cluster", "ignored", "--all-clusters"], ["default", "other"]),
    ],
)
def test_assignment_list_filters(
    run_cli: _RunCli,
    org_args: list[str],
    selected_orgs: set[str],
    cluster_args: list[str],
    selected_clusters: list[str],
) -> None:
    memberships = [
        _OrgCluster(
            cluster_name=cluster, org_name=org, balance=_Balance(), quota=_Quota()
        )
        for cluster, org in (
            ("other", "team"),
            ("default", "team"),
            ("other", "extra"),
            ("default", "org"),
        )
    ]
    clusters = [
        _Cluster(
            name=name,
            default_credits=None,
            default_quota=_Quota(),
            default_role=_ClusterUserRoleType.USER,
        )
        for name in ("other", "default")
    ]

    async def list_memberships(cluster_name: str) -> list[_OrgCluster]:
        return [item for item in memberships if item.cluster_name == cluster_name]

    async def get_schedule(cluster_name: str, org_name: str) -> _QuotaScheduleView:
        return _QuotaScheduleView(cluster_name=cluster_name, org_name=org_name)

    with (
        mock.patch.object(_Admin, "list_clusters", return_value=clusters) as listing,
        mock.patch.object(
            _Admin, "list_org_clusters", side_effect=list_memberships
        ) as membership_listing,
        mock.patch.object(
            _Admin, "get_org_quota_schedule", side_effect=get_schedule
        ) as method,
    ):
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "assignments",
                "list",
                *org_args,
                *cluster_args,
                "-o",
                "json",
            ]
        )
    assert cap.code == 0, cap.err
    if "--all-clusters" in cluster_args:
        listing.assert_awaited_once_with()
    else:
        listing.assert_not_awaited()
    assert membership_listing.await_args_list == [
        mock.call(name) for name in selected_clusters
    ]
    expected = []
    expected_calls = []
    for cluster, org in (
        ("default", "org"),
        ("default", "team"),
        ("other", "extra"),
        ("other", "team"),
    ):
        if cluster in selected_clusters and org in selected_orgs:
            expected.append(
                _QuotaScheduleView(cluster_name=cluster, org_name=org).model_dump(
                    mode="json"
                )
            )
            expected_calls.append(mock.call(cluster, org))
    assert json.loads(cap.out) == expected
    assert method.await_args_list == expected_calls


@pytest.mark.parametrize("command", ["list", "ls"])
@pytest.mark.parametrize("output", ["pretty", "json", "quiet"])
def test_assignment_list_output(run_cli: _RunCli, command: str, output: str) -> None:
    membership = _OrgCluster(
        cluster_name="default", org_name="org", balance=_Balance(), quota=_Quota()
    )
    args = ["admin", "quota-profiles", "assignments", command]
    if output == "quiet":
        args.insert(0, "-q")
    else:
        args.extend(["-o", output])
    with (
        mock.patch.object(_Admin, "list_org_clusters", return_value=[membership]),
        mock.patch.object(_Admin, "get_org_quota_schedule", return_value=SCHEDULE),
    ):
        cap = run_cli(args)
    assert cap.code == 0, cap.err
    if output == "json":
        assert json.loads(cap.out) == [SCHEDULE.model_dump(mode="json")]
    elif output == "quiet":
        assert cap.out.strip() == "default/org"
    else:
        for heading in (
            "Quota Profile Assignments",
            "Cluster",
            "Organization",
            "Revision",
            "Effective profile",
            "Next transition",
        ):
            assert heading in cap.out
        assert "2030-01-01" in cap.out


@pytest.mark.parametrize("org_args", [[], ["--org", "org"], ["--all-orgs"]])
def test_assignment_list_without_current_org(
    run_cli: _RunCli, org_args: list[str]
) -> None:
    with (
        mock.patch.object(
            Config, "org_name", new_callable=mock.PropertyMock, return_value=None
        ),
        mock.patch.object(_Admin, "list_org_clusters", return_value=[]) as listing,
        mock.patch.object(_Admin, "get_org_quota_schedule") as method,
    ):
        cap = run_cli(
            ["admin", "quota-profiles", "assignments", "ls", *org_args, "-o", "json"]
        )
    method.assert_not_awaited()
    if org_args:
        assert cap.code == 0, cap.err
        assert json.loads(cap.out) == []
        listing.assert_awaited_once_with("default")
    else:
        assert cap.code != 0
        assert "No organization selected. Specify --org ORG." in cap.err
        listing.assert_not_awaited()


def test_assignment_list_no_clusters(run_cli: _RunCli) -> None:
    with (
        mock.patch.object(_Admin, "list_clusters", return_value=[]),
        mock.patch.object(_Admin, "list_org_clusters") as listing,
        mock.patch.object(_Admin, "get_org_quota_schedule") as method,
    ):
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "assignments",
                "ls",
                "--all-clusters",
                "-o",
                "json",
            ]
        )
    assert cap.code == 0, cap.err
    assert json.loads(cap.out) == []
    listing.assert_not_awaited()
    method.assert_not_awaited()


@pytest.mark.parametrize(
    "failing_method", ["list_clusters", "list_org_clusters", "get_org_quota_schedule"]
)
def test_assignment_list_failure(run_cli: _RunCli, failing_method: str) -> None:
    cluster = _Cluster(
        name="default",
        default_credits=None,
        default_quota=_Quota(),
        default_role=_ClusterUserRoleType.USER,
    )
    membership = _OrgCluster(
        cluster_name="default", org_name="org", balance=_Balance(), quota=_Quota()
    )
    with (
        mock.patch.object(_Admin, "list_clusters", return_value=[cluster]),
        mock.patch.object(_Admin, "list_org_clusters", return_value=[membership]),
        mock.patch.object(_Admin, "get_org_quota_schedule", return_value=SCHEDULE),
        mock.patch.object(
            _Admin, failing_method, side_effect=IllegalArgumentError("Lookup failed")
        ),
    ):
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "assignments",
                "ls",
                "--all-clusters",
                "-o",
                "json",
            ]
        )
    assert cap.code != 0
    assert "Lookup failed" in cap.err
    assert not cap.out


@pytest.mark.parametrize("command", ["list", "ls"])
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_default_list_all(run_cli: _RunCli, command: str, output: str) -> None:
    defaults = [DEFAULT, _ClusterQuotaDefault(cluster_name="other")]
    clusters = [
        _Cluster(
            name=name,
            default_credits=None,
            default_quota=_Quota(),
            default_role=_ClusterUserRoleType.USER,
        )
        for name in ("other", "default")
    ]
    with (
        mock.patch.object(_Admin, "list_clusters", return_value=clusters) as listing,
        mock.patch.object(
            _Admin, "get_cluster_quota_default", side_effect=defaults
        ) as method,
    ):
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "defaults",
                command,
                "--all-clusters",
                "-o",
                output,
            ]
        )
    assert cap.code == 0, cap.err
    listing.assert_awaited_once_with()
    assert method.await_args_list == [mock.call("default"), mock.call("other")]
    if output == "json":
        assert json.loads(cap.out) == [
            item.model_dump(mode="json") for item in defaults
        ]
    else:
        for heading in ("Cluster", "Revision", "Profile ID"):
            assert heading in cap.out
        assert "default" in cap.out
        assert "other" in cap.out
        assert "—" in cap.out


def test_default_list_empty(run_cli: _RunCli) -> None:
    with (
        mock.patch.object(_Admin, "list_clusters", return_value=[]),
        mock.patch.object(_Admin, "get_cluster_quota_default") as method,
    ):
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "defaults",
                "ls",
                "--all-clusters",
                "-o",
                "json",
            ]
        )
    assert cap.code == 0, cap.err
    assert json.loads(cap.out) == []
    method.assert_not_awaited()


@pytest.mark.parametrize("command", ["list", "ls"])
@pytest.mark.parametrize("cluster_name", [None, "other"])
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_default_list_one(
    run_cli: _RunCli, command: str, cluster_name: str | None, output: str
) -> None:
    default = _ClusterQuotaDefault(cluster_name=cluster_name or "default")
    args = ["admin", "quota-profiles", "defaults", command]
    if cluster_name is not None:
        args.append(cluster_name)
    with (
        mock.patch.object(_Admin, "list_clusters") as listing,
        mock.patch.object(
            _Admin, "get_cluster_quota_default", return_value=default
        ) as method,
    ):
        cap = run_cli([*args, "-o", output])
    assert cap.code == 0, cap.err
    listing.assert_not_awaited()
    method.assert_awaited_once_with(cluster_name or "default")
    if output == "json":
        assert json.loads(cap.out) == [default.model_dump(mode="json")]
    else:
        assert default.cluster_name in cap.out
        assert "Revision" in cap.out


def test_default_list_conflicting_scope(run_cli: _RunCli) -> None:
    with (
        mock.patch.object(_Admin, "list_clusters") as listing,
        mock.patch.object(_Admin, "get_cluster_quota_default") as method,
    ):
        cap = run_cli(
            ["admin", "quota-profiles", "defaults", "list", "other", "--all-clusters"]
        )
    assert cap.code != 0
    assert "Use either CLUSTER_NAME or --all-clusters" in cap.err
    listing.assert_not_awaited()
    method.assert_not_awaited()


@pytest.mark.parametrize("action", ["set", "clear"])
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_default_writes(run_cli: _RunCli, action: str, output: str) -> None:
    args = ["admin", "quota-profiles", "defaults", action]
    profile_id = PROFILE_ID if action == "set" else None
    default = _ClusterQuotaDefault(
        cluster_name="default", revision=1, profile_id=profile_id
    )
    if action == "set":
        args += [str(PROFILE_ID)]
    with mock.patch.object(
        _Admin, "set_cluster_quota_default", return_value=default
    ) as method:
        cap = run_cli(args + ["--expected-revision", "0", "-o", output])
    assert cap.code == 0, cap.err
    method.assert_awaited_once_with(
        "default",
        _SetClusterQuotaDefaultRequest(expected_revision=0, profile_id=profile_id),
    )
    if output == "json":
        assert json.loads(cap.out) == default.model_dump(mode="json")
    elif action == "set":
        assert (
            cap.out.strip()
            == f"Set quota default for cluster default to {PROFILE_ID} (revision 1)."
        )
    else:
        assert (
            cap.out.strip() == "Cleared quota default for cluster default (revision 1)."
        )


@pytest.mark.parametrize("assigned", [0, 3])
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_backfill(run_cli: _RunCli, assigned: int, output: str) -> None:
    with mock.patch.object(
        _Admin,
        "backfill_cluster_quota_default",
        return_value=_QuotaBackfillResult(assigned=assigned),
    ) as method:
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "defaults",
                "backfill",
                "--expected-revision",
                "1",
                "-o",
                output,
            ]
        )
    assert cap.code == 0, cap.err
    if output == "json":
        assert json.loads(cap.out) == {"assigned": assigned}
    else:
        assert (
            cap.out.strip()
            == f"Memberships assigned the default quota profile: {assigned}."
        )
    method.assert_awaited_once_with(
        "default", _BackfillQuotaSchedulesRequest(expected_revision=1)
    )


@pytest.mark.parametrize("action", ["get", "set"])
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_schedule(run_cli: _RunCli, action: str, output: str) -> None:
    method_name = (
        "get_org_quota_schedule" if action == "get" else "replace_org_quota_schedule"
    )
    args = ["admin", "quota-profiles", "assignments", action, "--org", "org"]
    if action == "set":
        args += [str(PROFILE_ID), "--expected-revision", "1"]
    with mock.patch.object(_Admin, method_name, return_value=SCHEDULE) as method:
        cap = run_cli(args + ["-o", output])
    assert cap.code == 0, cap.err
    if action == "get":
        method.assert_awaited_once_with("default", "org")
    else:
        method.assert_awaited_once_with(
            "default",
            "org",
            _ReplaceQuotaScheduleRequest(
                expected_revision=1,
                assignments=(_QuotaAssignmentChange(profile_id=PROFILE_ID),),
            ),
        )
    if output == "json":
        assert json.loads(cap.out) == SCHEDULE.model_dump(mode="json")
    else:
        assert "Revision" in cap.out
        assert "Quota Profile" in cap.out
        assert "Quota Profile Schedule" in cap.out
        assert "Effective profile" in cap.out
        assert "Next transition" in cap.out
        assert "Starts at" in cap.out


def test_replace_schedule_file(run_cli: _RunCli, tmp_path: Path) -> None:
    request = _ReplaceQuotaScheduleRequest.model_validate(
        {
            "expected_revision": 2,
            "assignments": [
                {"profile_id": str(PROFILE_ID), "ends_at": "2030-01-01T00:00:00Z"},
                {"profile_id": str(UUID(int=2)), "starts_at": "2030-01-01T00:00:00Z"},
            ],
        }
    )
    file = tmp_path / "schedule.json"
    file.write_text(request.model_dump_json())
    with mock.patch.object(
        _Admin, "replace_org_quota_schedule", return_value=SCHEDULE
    ) as method:
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "assignments",
                "replace",
                "--org",
                "org",
                str(file),
                "--cluster",
                "other",
                "-o",
                "json",
            ]
        )
    assert cap.code == 0, cap.err
    method.assert_awaited_once_with("other", "org", request)


@pytest.mark.parametrize(
    "content",
    [
        "{broken",
        '{"expected_revision": 0, "assignments": []}',
        '{"expected_revision": true, "assignments": []}',
    ],
)
def test_invalid_schedule(run_cli: _RunCli, tmp_path: Path, content: str) -> None:
    file = tmp_path / "schedule.json"
    file.write_text(content)
    with mock.patch.object(_Admin, "replace_org_quota_schedule") as method:
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "assignments",
                "replace",
                "--org",
                "org",
                str(file),
            ]
        )
    assert cap.code != 0
    method.assert_not_awaited()


@pytest.mark.parametrize(
    "group,method_name",
    [
        ("defaults", "get_cluster_quota_default_audit"),
        ("assignments", "get_org_quota_schedule_audit"),
    ],
)
@pytest.mark.parametrize("output", ["pretty", "json"])
def test_audit_page(
    run_cli: _RunCli, group: str, method_name: str, output: str
) -> None:
    org = group == "assignments"
    entry = _QuotaPolicyAudit.model_validate(
        {
            "id": 5,
            "actor": "[bold]user[/bold]",
            "action": "replace",
            "cluster_name": "default",
            "org_name": "org" if org else None,
            "recorded_at": "2026-12-10T00:00:00Z",
            "before": None,
            "after": (
                SCHEDULE.model_dump(exclude={"effective_profile", "next_transition"})
                if org
                else DEFAULT.model_dump()
            ),
        }
    )
    args = ["admin", "quota-profiles", group, "audit"] + (
        ["--org", "org"] if org else []
    )
    with mock.patch.object(_Admin, method_name, return_value=[entry]) as method:
        cap = run_cli(args + ["--after-id", "4", "--limit", "2", "-o", output])
    assert cap.code == 0, cap.err
    method.assert_awaited_once_with(
        *(["default", "org"] if org else ["default"]), after_id=4, limit=2
    )
    if output == "json":
        assert json.loads(cap.out) == [entry.model_dump(mode="json")]
    else:
        assert "Before" in cap.out
        assert "After" in cap.out
        assert "[bold]user[/bold]" in cap.out


def test_conflict_not_retried(run_cli: _RunCli) -> None:
    with mock.patch.object(
        _Admin,
        "set_cluster_quota_default",
        side_effect=IllegalArgumentError("Stale revision"),
    ) as method:
        cap = run_cli(
            [
                "admin",
                "quota-profiles",
                "defaults",
                "set",
                str(PROFILE_ID),
                "--expected-revision",
                "0",
            ]
        )
    assert cap.code != 0
    assert "Stale revision" in cap.err
    assert method.await_count == 1


def test_revision_required(run_cli: _RunCli) -> None:
    with mock.patch.object(_Admin, "set_cluster_quota_default") as method:
        cap = run_cli(["admin", "quota-profiles", "defaults", "set", str(PROFILE_ID)])
    assert cap.code != 0
    assert "--expected-revision" in cap.err
    method.assert_not_awaited()


@pytest.mark.parametrize("action", ["get", "set", "replace", "audit"])
@pytest.mark.parametrize("explicit_org", [None, "chosen-org"])
@pytest.mark.parametrize("current_org", [None, "current-org"])
def test_assignment_organization_scope(
    run_cli: _RunCli,
    tmp_path: Path,
    action: str,
    explicit_org: str | None,
    current_org: str | None,
) -> None:
    method_name = {
        "get": "get_org_quota_schedule",
        "set": "replace_org_quota_schedule",
        "replace": "replace_org_quota_schedule",
        "audit": "get_org_quota_schedule_audit",
    }[action]
    args = ["admin", "quota-profiles", "assignments", action]
    if explicit_org is not None:
        args += ["--org", explicit_org]
    if action == "set":
        args += [str(PROFILE_ID), "--expected-revision", "0"]
    elif action == "replace":
        file = tmp_path / "schedule.json"
        file.write_text(
            _ReplaceQuotaScheduleRequest(
                expected_revision=0,
                assignments=(_QuotaAssignmentChange(profile_id=PROFILE_ID),),
            ).model_dump_json()
        )
        args += [str(file)]
    with (
        mock.patch.object(
            Config, "org_name", new_callable=mock.PropertyMock, return_value=current_org
        ),
        mock.patch.object(
            _Admin, method_name, return_value=[] if action == "audit" else SCHEDULE
        ) as method,
    ):
        cap = run_cli(args)
    selected_org = explicit_org or current_org
    if selected_org is None:
        assert cap.code != 0
        assert "No organization selected. Specify --org ORG." in cap.err
        method.assert_not_awaited()
    else:
        assert cap.code == 0, cap.err
        assert method.await_count == 1
        assert method.await_args is not None
        assert method.await_args.args[:2] == ("default", selected_org)
