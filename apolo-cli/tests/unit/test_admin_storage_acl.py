from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
from click.testing import CliRunner
from yarl import URL

from apolo_sdk import Action, Permission

from apolo_cli.root import Root
from apolo_cli.share import grant, revoke


@pytest.mark.parametrize("admin", [False, True])
@pytest.mark.parametrize(
    "raw_uri", ["storage://default/examples", "role://demo/reader"]
)
def test_storage_acl_write_routing(root: Root, admin: bool, raw_uri: str) -> None:
    uri = URL(raw_uri)
    permission = Permission(uri, Action.READ)
    users = MagicMock(
        stage_storage_grant=AsyncMock(return_value=permission),
        revoke_staged_storage_grant=AsyncMock(),
        share=AsyncMock(return_value=permission),
        revoke=AsyncMock(),
    )
    options = ["--admin"] if admin else []
    runner = CliRunner()
    with patch.object(
        type(root.client), "users", new_callable=PropertyMock, return_value=users
    ):
        granted = runner.invoke(
            grant,
            [*options, str(uri), "public", "read"],
            obj=root,
            catch_exceptions=False,
        )
        revoked = runner.invoke(
            revoke, [*options, str(uri), "public"], obj=root, catch_exceptions=False
        )
    assert granted.exit_code == revoked.exit_code == 0

    if admin:
        users.stage_storage_grant.assert_awaited_once_with("public", permission)
        users.revoke_staged_storage_grant.assert_awaited_once_with("public", uri)
        users.share.assert_not_awaited()
        users.revoke.assert_not_awaited()
    else:
        users.share.assert_awaited_once_with("public", permission)
        users.revoke.assert_awaited_once_with("public", uri)
        users.stage_storage_grant.assert_not_awaited()
        users.revoke_staged_storage_grant.assert_not_awaited()
