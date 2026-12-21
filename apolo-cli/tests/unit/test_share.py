from typing import Any
from unittest.mock import AsyncMock

import pytest
from click.testing import CliRunner
from yarl import URL

from apolo_sdk import Action, Permission

from apolo_cli.share import acl


def test_grant_app(root: Any) -> None:
    permission = Permission(URL("app://default/org/project"), Action.READ)
    root.client.users.share = AsyncMock(return_value=permission)

    result = CliRunner().invoke(acl, ["grant", "app:", "bob", "read"], obj=root)

    assert result.exit_code == 0
    root.client.users.share.assert_awaited_once_with("bob", permission)


def test_revoke_app(root: Any) -> None:
    root.client.users.revoke = AsyncMock()

    result = CliRunner().invoke(acl, ["revoke", "app:/proj", "bob"], obj=root)

    assert result.exit_code == 0
    root.client.users.revoke.assert_awaited_once_with(
        "bob", URL("app://default/org/proj")
    )


@pytest.mark.parametrize(
    "args, expected",
    [
        (["app:"], "app://default/org/project"),
        (["--shared", "app:/proj"], "app://default/org/proj"),
        (["app://c/o/p"], "app://c/o/p"),
        (["app://"], "app:"),
        (["APP://"], "app:"),
        (["storage://"], "storage:"),
        (["image:repo"], "image:repo"),
    ],
)
def test_list_app(root: Any, args: list[str], expected: str) -> None:
    fetch = AsyncMock(return_value=[])
    if "--shared" in args:
        root.client.users.get_shares = fetch
    else:
        root.client.users.get_acl = fetch

    result = CliRunner().invoke(acl, ["list", *args], obj=root)

    assert result.exit_code == 0
    fetch.assert_awaited_once_with(root.client.username, scheme=None, uri=URL(expected))


@pytest.mark.parametrize("command", ["grant", "revoke"])
def test_app_name_rejected(root: Any, command: str) -> None:
    root.client.users.share = AsyncMock()
    root.client.users.revoke = AsyncMock()
    args = [command, "app://c/o/p/name", "bob"]
    if command == "grant":
        args.append("read")

    result = CliRunner().invoke(acl, args, obj=root)

    assert result.exit_code != 0
    assert "apps are shared per project" in str(result.exception)
    root.client.users.share.assert_not_awaited()
    root.client.users.revoke.assert_not_awaited()


def test_list_app_name_rejected(root: Any) -> None:
    root.client.users.get_acl = AsyncMock()
    result = CliRunner().invoke(acl, ["list", "app:name"], obj=root)

    assert result.exit_code == 1
    assert result.output.strip() == (
        "Error: Could not list resource 'app:name': apps are shared per project; "
        "use app:, app:/<project> or app://<cluster>/<org>/<project>"
    )
    root.client.users.get_acl.assert_not_awaited()


def test_list_app_projects(root: Any) -> None:
    root.client.users.get_acl = AsyncMock(
        return_value=[
            Permission(URL("app://default/org/project"), Action.READ),
            Permission(URL("app://default/org/proj"), Action.READ),
            Permission(URL("app://c/o/p"), Action.READ),
        ]
    )

    result = CliRunner().invoke(acl, ["list"], obj=root)

    assert result.exit_code == 0
    assert result.output.split() == [
        "app://c/o/p",
        "read",
        "app:/proj",
        "read",
        "app:/project",
        "read",
    ]
