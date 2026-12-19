import io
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
    _ClusterQuotaDefault,
    _ProfileDefinition,
    _QuotaProfileView,
)

from .conftest import SysCapWithCode

_RunCli = Callable[[list[str]], SysCapWithCode]
PROFILE_ID = UUID("bb850b7a-5a39-4a06-bc72-91e415187b2f")
DEFINITION = """{
  "name": "dev-[bold]cpu[/bold]", "cluster_name": "dev",
  "quotas": [{"name": "cpu", "selectors": [{"service": "compute", "metric": "cpu"}],
              "expected_unit": "count", "limit": "4.0000000000000000001", "mode": "hard"}]
}"""


@pytest.fixture
def profile() -> _QuotaProfileView:
    return _QuotaProfileView.model_validate(
        {
            **json.loads(DEFINITION),
            "id": str(PROFILE_ID),
            "version": 1,
            "status": "draft",
            "created_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-01T00:00:00Z",
            "preview": [
                {
                    "quota": "cpu",
                    "sku_ids": [],
                    "empty_selector_indexes": [0],
                    "incompatible_sku_ids": [],
                }
            ],
        }
    )


@pytest.mark.parametrize("action", ["create", "update"])
def test_write_definition(
    run_cli: _RunCli, tmp_path: Path, profile: _QuotaProfileView, action: str
) -> None:
    file = tmp_path / "profile.json"
    file.write_text(DEFINITION)
    with mock.patch.object(
        _Admin, f"{action}_quota_profile", return_value=profile
    ) as method:
        args = ["admin", "quota-profiles", action]
        if action == "update":
            args.append(str(PROFILE_ID))
        capture = run_cli([*args, str(file), "--output", "json"])
    assert capture.code == 0, capture.err
    payload = json.loads(capture.out)
    assert payload["name"] == "dev-[bold]cpu[/bold]"
    assert payload["quotas"][0]["limit"] == "4.0000000000000000001"
    assert "no matching SKUs" in capture.err
    definition = _ProfileDefinition.model_validate_json(DEFINITION)
    method.assert_awaited_once_with(
        *([PROFILE_ID] if action == "update" else []), definition
    )


@pytest.mark.parametrize(
    "content",
    [
        "{broken",
        DEFINITION.replace('"4.0000000000000000001"', "4"),
        DEFINITION.replace('"name": "dev-', '"typo": "dev-'),
    ],
)
def test_invalid_file_is_not_sent(
    run_cli: _RunCli, tmp_path: Path, content: str
) -> None:
    file = tmp_path / "profile.json"
    file.write_text(content)
    with mock.patch.object(_Admin, "create_quota_profile") as method:
        capture = run_cli(["admin", "quota-profiles", "create", str(file)])
    assert capture.code != 0
    method.assert_not_awaited()


def test_get_editable_definition(run_cli: _RunCli, profile: _QuotaProfileView) -> None:
    with mock.patch.object(_Admin, "get_quota_profile", return_value=profile) as method:
        capture = run_cli(
            ["admin", "quota-profiles", "get", str(PROFILE_ID), "--definition"]
        )
    assert capture.code == 0, capture.err
    assert json.loads(capture.out) == json.loads(DEFINITION)
    method.assert_awaited_once_with(PROFILE_ID)


@pytest.mark.parametrize("action", ["get", "confirm", "duplicate"])
def test_profile_actions(
    run_cli: _RunCli, profile: _QuotaProfileView, action: str
) -> None:
    with mock.patch.object(
        _Admin, f"{action}_quota_profile", return_value=profile
    ) as method:
        capture = run_cli(
            ["admin", "quota-profiles", action, str(PROFILE_ID), "--output", "json"]
        )
    assert capture.code == 0, capture.err
    payload = json.loads(capture.out)
    metadata = payload["status"] if action == "get" else payload
    assert metadata["id"] == str(PROFILE_ID)
    if action == "duplicate":
        method.assert_awaited_once_with(PROFILE_ID, name=None)
    else:
        method.assert_awaited_once_with(PROFILE_ID)


def test_duplicate_name(run_cli: _RunCli, profile: _QuotaProfileView) -> None:
    with mock.patch.object(
        _Admin, "duplicate_quota_profile", return_value=profile
    ) as method:
        capture = run_cli(
            ["admin", "quota-profiles", "duplicate", str(PROFILE_ID), "--name", "copy"]
        )
    assert capture.code == 0
    method.assert_awaited_once_with(PROFILE_ID, name="copy")


@pytest.mark.parametrize("command", ["list", "ls"])
@pytest.mark.parametrize("output_option", ["-o", "--output"])
def test_list(
    run_cli: _RunCli, profile: _QuotaProfileView, command: str, output_option: str
) -> None:
    with mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile]):
        capture = run_cli(["admin", "quota-profiles", command, output_option, "json"])
    assert capture.code == 0, capture.err
    assert json.loads(capture.out)[0]["id"] == str(PROFILE_ID)


@pytest.mark.parametrize("command", ["delete", "rm"])
def test_delete_and_audit(run_cli: _RunCli, command: str) -> None:
    with mock.patch.object(_Admin, "delete_quota_profile") as method:
        capture = run_cli(["admin", "quota-profiles", command, str(PROFILE_ID)])
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with(PROFILE_ID)
    with mock.patch.object(
        _Admin, "get_quota_profile_audit", return_value=[]
    ) as method:
        capture = run_cli(
            ["admin", "quota-profiles", "audit", str(PROFILE_ID), "--output", "json"]
        )
    assert capture.code == 0, capture.err
    assert json.loads(capture.out) == []
    method.assert_awaited_once_with(PROFILE_ID)


def test_rejected_confirmation(run_cli: _RunCli) -> None:
    with mock.patch.object(
        _Admin,
        "confirm_quota_profile",
        side_effect=IllegalArgumentError("incompatible SKU units"),
    ):
        capture = run_cli(["admin", "quota-profiles", "confirm", str(PROFILE_ID)])
    assert capture.code != 0
    assert "incompatible SKU units" in capture.err


def test_invalid_id(run_cli: _RunCli) -> None:
    with mock.patch.object(_Admin, "get_quota_profile") as method:
        capture = run_cli(["admin", "quota-profiles", "get", "../other"])
    assert capture.code != 0
    method.assert_not_awaited()


def test_definition_from_stdin(
    run_cli: _RunCli, monkeypatch: pytest.MonkeyPatch, profile: _QuotaProfileView
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(DEFINITION))
    with mock.patch.object(
        _Admin, "create_quota_profile", return_value=profile
    ) as method:
        capture = run_cli(["admin", "quota-profiles", "create", "-"])
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with(_ProfileDefinition.model_validate_json(DEFINITION))


def test_incompatible_preview(run_cli: _RunCli, profile: _QuotaProfileView) -> None:
    payload = profile.model_dump(mode="json")
    payload["preview"][0]["incompatible_sku_ids"] = [str(PROFILE_ID)]
    incompatible = _QuotaProfileView.model_validate(payload)
    with mock.patch.object(_Admin, "get_quota_profile", return_value=incompatible):
        capture = run_cli(
            ["admin", "quota-profiles", "get", str(PROFILE_ID), "--output", "json"]
        )
    assert capture.code == 0
    assert json.loads(capture.out)["status"]["preview"][0]["incompatible_sku_ids"] == [
        str(PROFILE_ID)
    ]
    assert "Confirmation will fail" in capture.err


@pytest.mark.parametrize("action", ["list", "get", "confirm", "duplicate"])
@pytest.mark.parametrize("output_args", [[], ["--output", "pretty"]])
def test_default_profile_tables(
    run_cli: _RunCli, profile: _QuotaProfileView, action: str, output_args: list[str]
) -> None:
    method_name = (
        "list_quota_profiles" if action == "list" else f"{action}_quota_profile"
    )
    result = [profile] if action == "list" else profile
    args = ["admin", "quota-profiles", action]
    if action != "list":
        args.append(str(PROFILE_ID))
    with (
        mock.patch.object(_Admin, method_name, return_value=result),
        mock.patch.object(
            _Admin,
            "get_cluster_quota_default",
            return_value=_ClusterQuotaDefault(cluster_name="default"),
        ),
    ):
        capture = run_cli([*args, *output_args])
    assert capture.code == 0, capture.err
    assert "Status" in capture.out
    assert "draft" in capture.out
    assert "dev-[bold]cpu[/bold]" in capture.out
    assert "4.0000000000000000001" in capture.out
    assert "no matching SKUs" in capture.err


def test_quiet_profile_ids(run_cli: _RunCli, profile: _QuotaProfileView) -> None:
    with mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile]):
        capture = run_cli(["-q", "admin", "quota-profiles", "list"])
    assert capture.code == 0
    assert capture.out.strip() == str(PROFILE_ID)
    assert not capture.err


def test_profile_export_options_conflict(run_cli: _RunCli) -> None:
    with mock.patch.object(_Admin, "get_quota_profile") as method:
        capture = run_cli(
            [
                "admin",
                "quota-profiles",
                "get",
                str(PROFILE_ID),
                "--definition",
                "--output",
                "json",
            ]
        )
    assert capture.code != 0
    method.assert_not_awaited()


@pytest.mark.parametrize("action", ["create", "update"])
@pytest.mark.parametrize(
    "selector",
    [
        {"service": "compute", "metric": "cpu", "tier": None},
        {"service": "compute", "metric": "cpu", "cluster_name": None},
        {"service": "compute", "metric": "cpu", "sku_id": None},
        {"service": "compute", "metric": None},
        {"service": None, "metric": "cpu"},
        {"metric": "cpu", "internal_metric": None},
        {"metric": "cpu", "tier": " "},
        {"metric": "cpu", "cluster_name": "other"},
        {"metric": "cpu", "sku_id": str(PROFILE_ID)},
        {},
    ],
)
def test_invalid_selector_is_not_sent(
    run_cli: _RunCli,
    tmp_path: Path,
    action: str,
    selector: dict[str, object],
) -> None:
    payload = json.loads(DEFINITION)
    payload["quotas"][0]["selectors"] = [selector]
    file = tmp_path / "profile.json"
    file.write_text(json.dumps(payload))
    args = ["admin", "quota-profiles", action]
    if action == "update":
        args.append(str(PROFILE_ID))
    with mock.patch.object(_Admin, f"{action}_quota_profile") as method:
        capture = run_cli([*args, str(file)])
    assert capture.code != 0
    assert "validation error" in capture.err
    method.assert_not_awaited()


@pytest.mark.parametrize("global_profile", [False, True])
@pytest.mark.parametrize("action", ["create", "update"])
def test_get_json_definition_round_trip(
    run_cli: _RunCli,
    tmp_path: Path,
    profile: _QuotaProfileView,
    global_profile: bool,
    action: str,
) -> None:
    if global_profile:
        profile = profile.model_copy(update={"cluster_name": None})
    with mock.patch.object(_Admin, "get_quota_profile", return_value=profile):
        capture = run_cli(
            ["admin", "quota-profiles", "get", str(profile.id), "-o", "json"]
        )
    assert capture.code == 0, capture.err
    payload = json.loads(capture.out)
    assert set(payload) == {"definition", "status"}
    definition = _ProfileDefinition.model_validate(payload["definition"])
    assert definition == profile.as_definition()
    assert payload["definition"] == definition.model_dump(
        mode="json", exclude_none=True
    )
    assert payload["definition"]["quotas"][0]["limit"] == "4.0000000000000000001"
    assert payload["status"] == profile.model_dump(
        mode="json", exclude=set(_ProfileDefinition.model_fields)
    )
    assert payload["status"]["status"] == "draft"
    assert "no matching SKUs" in capture.err
    file = tmp_path / "definition.json"
    file.write_text(json.dumps(payload["definition"]))
    args = ["admin", "quota-profiles", action]
    if action == "update":
        args.append(str(profile.id))
    with mock.patch.object(
        _Admin, f"{action}_quota_profile", return_value=profile
    ) as method:
        capture = run_cli([*args, str(file)])
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with(
        *([profile.id] if action == "update" else []), definition
    )


@pytest.mark.parametrize("command", ["list", "ls"])
@pytest.mark.parametrize("default_id", [PROFILE_ID, None])
def test_list_current_cluster_default(
    run_cli: _RunCli, profile: _QuotaProfileView, command: str, default_id: UUID | None
) -> None:
    other = profile.model_copy(update={"id": UUID(int=2), "name": "not-default"})
    with (
        mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile, other]),
        mock.patch.object(_Admin, "list_clusters") as clusters,
        mock.patch.object(
            _Admin,
            "get_cluster_quota_default",
            return_value=_ClusterQuotaDefault(
                cluster_name="default", revision=1, profile_id=default_id
            ),
        ) as default,
    ):
        cap = run_cli(["admin", "quota-profiles", command])
    assert cap.code == 0, cap.err
    default.assert_awaited_once_with("default")
    clusters.assert_not_awaited()
    assert "Default (default)" in cap.out
    assert cap.out.count("*") == (1 if default_id else 0)


@pytest.mark.parametrize("options", [["-o", "json"], ["-q"]])
def test_profile_list_non_table_skips_default_lookup(
    run_cli: _RunCli, profile: _QuotaProfileView, options: list[str]
) -> None:
    args = ["admin", "quota-profiles", "ls"]
    args = ["-q", *args] if options == ["-q"] else [*args, *options]
    with (
        mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile]),
        mock.patch.object(_Admin, "get_cluster_quota_default") as default,
    ):
        cap = run_cli(args)
    assert cap.code == 0, cap.err
    default.assert_not_awaited()


def test_profile_list_default_failure_is_reported(
    run_cli: _RunCli, profile: _QuotaProfileView
) -> None:
    with (
        mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile]),
        mock.patch.object(
            _Admin,
            "get_cluster_quota_default",
            side_effect=IllegalArgumentError("Default lookup failed"),
        ),
    ):
        cap = run_cli(["admin", "quota-profiles", "ls"])
    assert cap.code == 0, cap.err
    assert "could not read the cluster default" in cap.err
    assert "Quota Profiles" in cap.out
    assert str(profile.id) in cap.out
    assert "Default (" not in cap.out


def test_profile_list_without_clusters(
    run_cli: _RunCli, profile: _QuotaProfileView
) -> None:
    with (
        mock.patch.object(_Admin, "list_quota_profiles", return_value=[profile]),
        mock.patch.object(
            Config, "clusters", new_callable=mock.PropertyMock, return_value={}
        ),
        mock.patch.object(_Admin, "get_cluster_quota_default") as default,
    ):
        cap = run_cli(["admin", "quota-profiles", "ls"])
    assert cap.code == 0, cap.err
    assert str(profile.id) in cap.out
    assert "Default (" not in cap.out
    default.assert_not_awaited()
