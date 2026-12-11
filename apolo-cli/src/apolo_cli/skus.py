"""Cluster SKU catalog management."""

import json
from typing import TextIO
from uuid import UUID

import click
from pydantic import ValidationError

from apolo_sdk import _ClusterSKU, _SKUDefinition, _SKUSelector

from .click_types import CLUSTER_ALLOW_UNKNOWN
from .formatters.skus import ClusterSKUFormatter, ClusterSKUsFormatter
from .root import Root
from .utils import alias, argument, group, option


def _read_definition(file: TextIO) -> _SKUDefinition:
    try:
        return _SKUDefinition.model_validate_json(file.read())
    except ValidationError as exc:
        raise click.ClickException(str(exc)) from exc


def _sku_export(sku: _ClusterSKU) -> dict[str, object]:
    return {
        "definition": sku.as_definition().model_dump(mode="json"),
        "status": sku.model_dump(mode="json", exclude=set(_SKUDefinition.model_fields)),
    }


def _print_sku(root: Root, sku: _ClusterSKU, output: str) -> None:
    if output == "json":
        click.echo(sku.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(sku.id))
    else:
        root.print(ClusterSKUFormatter()(sku))


def _print_skus(root: Root, entries: list[_ClusterSKU], output: str) -> None:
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
    _print_skus(root, entries, output)


@skus.command(name="get")
@option(
    "--cluster",
    "cluster_name",
    type=CLUSTER_ALLOW_UNKNOWN,
    default=None,
    help="Use this cluster instead of the current CLI cluster.",
)
@argument("sku_id", type=click.UUID, required=False)
@option("--service", default=None, help="Match the selector service exactly.")
@option("--tier", default=None, help="Match the selector tier exactly.")
@option("--metric", default=None, help="Match the metric name exactly, not its unit.")
@option(
    "--internal-metric", default=None, help="Match the internal metric name exactly."
)
@option(
    "--definition", is_flag=True, help="Export editable JSON without ID and cluster."
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON separates definition and status fields.",
)
async def get_sku(
    root: Root,
    cluster_name: str | None,
    sku_id: UUID | None,
    service: str | None,
    tier: str | None,
    metric: str | None,
    internal_metric: str | None,
    definition: bool,
    output: str,
) -> None:
    """Get a SKU or preview selector matches.

    Supply SKU_ID for one SKU, or selector options for a matching list.
    Selectors use exact, case-sensitive values combined with AND. Wildcards are
    not expanded. An SKU ID cannot be combined with template filters.
    --cluster selects the catalog; otherwise use the current CLI cluster.
    Preview filters that catalog locally with quota selector validation.
    JSON returns an object for SKU_ID and an array for selector matches.
    Each object contains an editable definition and status with its ID and cluster.
    Extract definition for create or update, or use --definition for a single SKU.
    --definition requires SKU_ID. Preview does not validate quota units or limits.
    """
    if definition and output == "json":
        raise click.UsageError("Use either --definition or --output json.")
    if definition and sku_id is None:
        raise click.UsageError("--definition requires SKU_ID.")
    fields: dict[str, str | UUID] = {}
    for key, value in (
        ("service", service),
        ("tier", tier),
        ("metric", metric),
        ("internal_metric", internal_metric),
    ):
        if value is not None:
            fields[key] = value
    if sku_id is not None:
        fields["sku_id"] = sku_id
    elif cluster_name is not None:
        fields["cluster_name"] = cluster_name
    if not fields:
        raise click.UsageError("Supply SKU_ID or at least one selector option.")
    try:
        selector = _SKUSelector.model_validate(fields)
    except ValidationError as exc:
        raise click.ClickException(str(exc)) from exc
    selected_cluster = cluster_name or root.client.config.cluster_name
    if sku_id is None:
        catalog = await root.client._admin.list_cluster_skus(selected_cluster)
        matches = []
        for sku in catalog:
            if selector.matches(sku):
                matches.append(sku)
        if output == "json":
            click.echo(json.dumps([_sku_export(sku) for sku in matches], indent=2))
        else:
            _print_skus(root, matches, output)
        return
    sku = await root.client._admin.get_cluster_sku(selected_cluster, sku_id)
    if definition:
        click.echo(sku.as_definition().model_dump_json(indent=2))
    elif output == "json":
        click.echo(json.dumps(_sku_export(sku), indent=2))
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
