import io
import json
from collections.abc import Callable
from pathlib import Path
from unittest import mock
from uuid import UUID

import pytest

from apolo_sdk import (
    AuthorizationError,
    IllegalArgumentError,
    ResourceNotFound,
    _Admin,
    _ClusterSKU,
    _SKUDefinition,
)

from .conftest import SysCapWithCode

_RunCli = Callable[[list[str]], SysCapWithCode]
SKU_ID = UUID("00000000-0000-0000-0000-000000000123")
DEFINITION = {
    "name": "cpu[bold]literal[/bold]",
    "service": "compute",
    "tier": "default",
    "metric": {"name": "cpu", "unit": "count"},
    "internal_metric": {"name": "millicpu", "unit": "count"},
    "description": "CPU allocation",
}


@pytest.fixture
def sku() -> _ClusterSKU:
    return _ClusterSKU.model_validate(
        {**DEFINITION, "id": str(SKU_ID), "cluster_name": "dev"}
    )


@pytest.mark.parametrize("json_output", [False, True])
@pytest.mark.parametrize("command", ["list", "ls"])
def test_list_skus(
    run_cli: _RunCli, sku: _ClusterSKU, json_output: bool, command: str
) -> None:
    with mock.patch.object(_Admin, "list_cluster_skus", return_value=[sku]) as method:
        capture = run_cli(
            [
                "admin",
                "skus",
                command,
                "--cluster",
                "dev",
                *(["--output", "json"] if json_output else []),
            ]
        )
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with("dev")
    if json_output:
        assert json.loads(capture.out) == [sku.model_dump(mode="json")]
    else:
        assert "Internal metric" in capture.out
        assert "cpu[bold]literal[/bold]" in capture.out
        assert str(SKU_ID) in capture.out


@pytest.mark.parametrize(
    "option", [[], ["-o", "pretty"], ["-o", "json"], ["--definition"]]
)
def test_get_sku(run_cli: _RunCli, sku: _ClusterSKU, option: list[str]) -> None:
    with mock.patch.object(_Admin, "get_cluster_sku", return_value=sku) as method:
        capture = run_cli(
            ["admin", "skus", "get", "--cluster", "dev", str(SKU_ID), *option]
        )
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with("dev", SKU_ID)
    if option == ["--definition"]:
        assert json.loads(capture.out) == DEFINITION
    elif option == ["-o", "json"]:
        assert json.loads(capture.out) == {
            "definition": DEFINITION,
            "status": {"id": str(SKU_ID), "cluster_name": "dev"},
        }
    else:
        assert "Field" in capture.out
        assert "CPU allocation" in capture.out


@pytest.mark.parametrize("action", ["create", "update"])
@pytest.mark.parametrize("json_output", [False, True])
def test_write_sku(
    run_cli: _RunCli, tmp_path: Path, sku: _ClusterSKU, action: str, json_output: bool
) -> None:
    file = tmp_path / "sku.json"
    file.write_text(json.dumps(DEFINITION))
    args = ["admin", "skus", action, "--cluster", "dev"]
    positional: list[object] = ["dev"]
    if action == "update":
        args.append(str(SKU_ID))
        positional.append(SKU_ID)
    positional.append(_SKUDefinition.model_validate(DEFINITION))
    with mock.patch.object(_Admin, f"{action}_cluster_sku", return_value=sku) as method:
        capture = run_cli(
            [*args, str(file), *(["--output", "json"] if json_output else [])]
        )
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with(*positional)
    if json_output:
        assert json.loads(capture.out)["id"] == str(SKU_ID)
    else:
        assert "Field" in capture.out
        assert str(SKU_ID) in capture.out


def test_sku_stdin(
    run_cli: _RunCli, monkeypatch: pytest.MonkeyPatch, sku: _ClusterSKU
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(DEFINITION)))
    with mock.patch.object(_Admin, "create_cluster_sku", return_value=sku) as method:
        capture = run_cli(["admin", "skus", "create", "--cluster", "dev", "-"])
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with("dev", _SKUDefinition.model_validate(DEFINITION))


@pytest.mark.parametrize(
    "payload",
    ["{broken", '{"name":"missing"}', json.dumps({**DEFINITION, "id": str(SKU_ID)})],
)
def test_invalid_definition_not_sent(
    run_cli: _RunCli, tmp_path: Path, payload: str
) -> None:
    file = tmp_path / "sku.json"
    file.write_text(payload)
    with mock.patch.object(_Admin, "create_cluster_sku") as method:
        capture = run_cli(["admin", "skus", "create", "--cluster", "dev", str(file)])
    assert capture.code != 0
    method.assert_not_awaited()


@pytest.mark.parametrize(
    "error",
    [
        AuthorizationError("not allowed"),
        ResourceNotFound("not found"),
        IllegalArgumentError("SKU used by price catalog"),
    ],
)
def test_delete_errors(run_cli: _RunCli, error: Exception) -> None:
    with mock.patch.object(_Admin, "delete_cluster_sku", side_effect=error):
        capture = run_cli(["admin", "skus", "delete", "--cluster", "dev", str(SKU_ID)])
    assert capture.code != 0
    assert str(error) in capture.err


@pytest.mark.parametrize("command", ["delete", "rm"])
def test_delete_and_quiet(run_cli: _RunCli, sku: _ClusterSKU, command: str) -> None:
    with mock.patch.object(_Admin, "delete_cluster_sku") as method:
        capture = run_cli(["admin", "skus", command, "--cluster", "dev", str(SKU_ID)])
    assert capture.code == 0, capture.err
    assert "Deleted SKU" in capture.out
    method.assert_awaited_once_with("dev", SKU_ID)
    with mock.patch.object(_Admin, "list_cluster_skus", return_value=[sku]):
        capture = run_cli(["-q", "admin", "skus", "list", "--cluster", "dev"])
    assert capture.out.strip() == str(SKU_ID)


def test_conflicting_exports(run_cli: _RunCli) -> None:
    with mock.patch.object(_Admin, "get_cluster_sku") as method:
        capture = run_cli(
            [
                "admin",
                "skus",
                "get",
                "--cluster",
                "dev",
                str(SKU_ID),
                "--output",
                "json",
                "--definition",
            ]
        )
    assert capture.code != 0
    method.assert_not_awaited()


@pytest.mark.parametrize(
    "command", ["list", "ls", "get", "create", "update", "delete", "rm"]
)
def test_current_cluster(
    run_cli: _RunCli, tmp_path: Path, sku: _ClusterSKU, command: str
) -> None:
    action = {"ls": "list", "rm": "delete"}.get(command, command)
    method_name = "list_cluster_skus" if action == "list" else f"{action}_cluster_sku"
    args = ["admin", "skus", command]
    expected: list[object] = ["default"]
    if action in {"get", "update", "delete"}:
        args.append(str(SKU_ID))
        expected.append(SKU_ID)
    if action in {"create", "update"}:
        file = tmp_path / "sku.json"
        file.write_text(json.dumps(DEFINITION))
        args.append(str(file))
        expected.append(_SKUDefinition.model_validate(DEFINITION))
    with mock.patch.object(
        _Admin, method_name, return_value=[sku] if action == "list" else sku
    ) as method:
        capture = run_cli(args)
    assert capture.code == 0, capture.err
    method.assert_awaited_once_with(*expected)


@pytest.mark.parametrize("output", ["pretty", "json"])
@pytest.mark.parametrize("cluster", [None, "dev"])
def test_preview_selector(
    run_cli: _RunCli, sku: _ClusterSKU, output: str, cluster: str | None
) -> None:
    other = sku.model_copy(update={"id": UUID(int=2), "tier": "gpu"})
    args = [
        "admin",
        "skus",
        "get",
        "--service",
        "compute",
        "--tier",
        "default",
        "--metric",
        "cpu",
        "--internal-metric",
        "millicpu",
        "-o",
        output,
    ]
    if cluster is not None:
        args += ["--cluster", cluster]
    with (
        mock.patch.object(
            _Admin, "list_cluster_skus", return_value=[other, sku]
        ) as listing,
        mock.patch.object(_Admin, "get_cluster_sku") as get,
    ):
        cap = run_cli(args)
    assert cap.code == 0, cap.err
    listing.assert_awaited_once_with(cluster or "default")
    get.assert_not_awaited()
    if output == "json":
        assert json.loads(cap.out) == [
            {
                "definition": DEFINITION,
                "status": {"id": str(SKU_ID), "cluster_name": "dev"},
            }
        ]
    else:
        assert "Cluster SKUs" in cap.out
        assert str(sku.id) in cap.out
        assert str(other.id) not in cap.out


@pytest.mark.parametrize("metric", ["ram", "CPU", "c*", "count"])
def test_preview_no_matches(run_cli: _RunCli, sku: _ClusterSKU, metric: str) -> None:
    with mock.patch.object(_Admin, "list_cluster_skus", return_value=[sku]):
        cap = run_cli(["admin", "skus", "get", "--metric", metric, "-o", "json"])
    assert cap.code == 0, cap.err
    assert json.loads(cap.out) == []


def test_preview_cluster_selector(run_cli: _RunCli, sku: _ClusterSKU) -> None:
    with mock.patch.object(_Admin, "list_cluster_skus", return_value=[sku]) as method:
        cap = run_cli(["admin", "skus", "get", "--cluster", "dev", "-o", "json"])
    assert cap.code == 0, cap.err
    assert json.loads(cap.out) == [
        {
            "definition": DEFINITION,
            "status": {"id": str(SKU_ID), "cluster_name": "dev"},
        }
    ]
    method.assert_awaited_once_with("dev")


def test_preview_quiet(run_cli: _RunCli, sku: _ClusterSKU) -> None:
    with mock.patch.object(_Admin, "list_cluster_skus", return_value=[sku]):
        cap = run_cli(["-q", "admin", "skus", "get", "--metric", "cpu"])
    assert cap.code == 0, cap.err
    assert cap.out.strip() == str(sku.id)


@pytest.mark.parametrize(
    "options",
    [
        [],
        ["--service", "unknown"],
        ["--metric", ""],
        ["--tier", " "],
        ["--internal-metric", "x" * 257],
        [str(SKU_ID), "--metric", "cpu"],
        ["--metric", "cpu", "--definition"],
    ],
)
def test_invalid_selector_not_sent(run_cli: _RunCli, options: list[str]) -> None:
    with (
        mock.patch.object(_Admin, "list_cluster_skus") as listing,
        mock.patch.object(_Admin, "get_cluster_sku") as get,
    ):
        cap = run_cli(["admin", "skus", "get", *options])
    assert cap.code != 0
    listing.assert_not_awaited()
    get.assert_not_awaited()


def test_preview_permission_failure(run_cli: _RunCli) -> None:
    with mock.patch.object(
        _Admin, "list_cluster_skus", side_effect=AuthorizationError("Not allowed")
    ):
        cap = run_cli(["admin", "skus", "get", "--metric", "cpu"])
    assert cap.code != 0
    assert "Not allowed" in cap.err
    assert "Cluster SKUs" not in cap.out


@pytest.mark.parametrize("action", ["create", "update"])
@pytest.mark.parametrize("preview", [False, True])
@pytest.mark.parametrize("description", [None, "CPU allocation"])
def test_sku_json_definition_round_trip(
    run_cli: _RunCli,
    tmp_path: Path,
    sku: _ClusterSKU,
    action: str,
    preview: bool,
    description: str | None,
) -> None:
    sku = sku.model_copy(update={"description": description})
    method_name = "list_cluster_skus" if preview else "get_cluster_sku"
    query = ["--metric", "cpu"] if preview else [str(sku.id)]
    with mock.patch.object(_Admin, method_name, return_value=[sku] if preview else sku):
        cap = run_cli(
            ["admin", "skus", "get", *query, "--cluster", "dev", "-o", "json"]
        )
    assert cap.code == 0, cap.err
    result = json.loads(cap.out)
    exported = result[0] if preview else result
    assert set(exported) == {"definition", "status"}
    assert exported["status"] == {"id": str(sku.id), "cluster_name": "dev"}
    definition = _SKUDefinition.model_validate(exported["definition"])
    assert definition == sku.as_definition()
    file = tmp_path / "sku.json"
    file.write_text(json.dumps(exported["definition"]))
    args = ["admin", "skus", action, "--cluster", "dev"]
    if action == "update":
        args.append(str(sku.id))
    with mock.patch.object(_Admin, f"{action}_cluster_sku", return_value=sku) as method:
        cap = run_cli([*args, str(file)])
    assert cap.code == 0, cap.err
    method.assert_awaited_once_with(
        "dev", *([sku.id] if action == "update" else []), definition
    )
