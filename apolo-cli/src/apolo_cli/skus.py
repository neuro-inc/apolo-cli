"""Cluster SKU catalog management."""

import json
from typing import TextIO
from uuid import UUID

import click
from pydantic import ValidationError

from apolo_sdk import _ClusterSKU, _SKUDefinition

from .click_types import CLUSTER_ALLOW_UNKNOWN
from .formatters.skus import ClusterSKUFormatter, ClusterSKUsFormatter
from .root import Root
from .utils import alias, argument, group, option


def _read_definition(file: TextIO) -> _SKUDefinition:
    try:
        return _SKUDefinition.model_validate_json(file.read())
    except ValidationError as exc:
        raise click.ClickException(str(exc)) from exc


def _print_sku(root: Root, sku: _ClusterSKU, output: str) -> None:
    if output == "json":
        click.echo(sku.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(sku.id))
    else:
        root.print(ClusterSKUFormatter()(sku))


@group()
def skus() -> None:
    """Manage cluster SKU catalogs.

    Use the current CLI cluster unless --cluster is supplied.
    Read operations require cluster billing
    read permission; writes require cluster billing write permission.
    Results use tables by default; --output json exports complete API responses.
    Create and update accept a JSON definition file, or '-' for stdin.
    Update replaces the full definition. The server protects metric units
    from changes and rejects deletion of SKUs used by price catalogs.
    """


@skus.command(name="list")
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
    help="Output format. JSON includes the complete API response.",
)
async def list_skus(root: Root, cluster_name: str | None, output: str) -> None:
    """List SKUs in a cluster."""
    cluster_name = cluster_name or root.client.config.cluster_name
    entries = await root.client._admin.list_cluster_skus(cluster_name)
    if output == "json":
        click.echo(
            json.dumps([sku.model_dump(mode="json") for sku in entries], indent=2)
        )
    elif root.quiet:
        for sku in entries:
            click.echo(str(sku.id))
    else:
        with root.pager():
            root.print(ClusterSKUsFormatter()(entries))


@skus.command(name="get")
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@argument("sku_id", type=click.UUID)
@option(
    "--definition", is_flag=True, help="Export editable JSON without ID and cluster."
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def get_sku(
    root: Root, cluster_name: str | None, sku_id: UUID, definition: bool, output: str
) -> None:
    """Get a SKU or export its definition."""
    cluster_name = cluster_name or root.client.config.cluster_name
    if definition and output == "json":
        raise click.UsageError("Use either --definition or --output json.")
    sku = await root.client._admin.get_cluster_sku(cluster_name, sku_id)
    if definition:
        click.echo(sku.as_definition().model_dump_json(indent=2))
    else:
        _print_sku(root, sku, output)


@skus.command(name="create")
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@argument("file", type=click.File("r", encoding="utf-8"))
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def create_sku(
    root: Root, cluster_name: str | None, file: TextIO, output: str
) -> None:
    """Create a SKU from a JSON definition."""
    cluster_name = cluster_name or root.client.config.cluster_name
    sku = await root.client._admin.create_cluster_sku(
        cluster_name, _read_definition(file)
    )
    _print_sku(root, sku, output)


@skus.command(name="update")
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@argument("sku_id", type=click.UUID)
@argument("file", type=click.File("r", encoding="utf-8"))
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def update_sku(
    root: Root, cluster_name: str | None, sku_id: UUID, file: TextIO, output: str
) -> None:
    """Replace a SKU's JSON definition."""
    cluster_name = cluster_name or root.client.config.cluster_name
    sku = await root.client._admin.update_cluster_sku(
        cluster_name, sku_id, _read_definition(file)
    )
    _print_sku(root, sku, output)


@skus.command(name="delete")
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@argument("sku_id", type=click.UUID)
async def delete_sku(root: Root, cluster_name: str | None, sku_id: UUID) -> None:
    """Delete a SKU from a cluster."""
    cluster_name = cluster_name or root.client.config.cluster_name
    await root.client._admin.delete_cluster_sku(cluster_name, sku_id)
    if not root.quiet:
        click.echo(f"Deleted SKU {sku_id} from {cluster_name}.")


skus.add_command(alias(list_skus, "ls", deprecated=False))
skus.add_command(alias(delete_sku, "rm", deprecated=False))
