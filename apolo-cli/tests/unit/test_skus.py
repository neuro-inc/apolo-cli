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
        assert json.loads(capture.out) == sku.model_dump(mode="json")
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
