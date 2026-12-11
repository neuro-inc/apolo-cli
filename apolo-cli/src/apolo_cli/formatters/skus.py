from collections.abc import Iterable

from rich import box
from rich.table import Table
from rich.text import Text

from apolo_sdk import _ClusterSKU


class ClusterSKUsFormatter:
    def __call__(self, skus: Iterable[_ClusterSKU]) -> Table:
        table = Table(
            title="Cluster SKUs", title_justify="left", box=box.MINIMAL_HEAVY_HEAD
        )
        for heading in ("ID", "Name", "Service", "Tier", "Metric", "Internal metric"):
            table.add_column(heading, overflow="fold")
        for sku in skus:
            table.add_row(
                Text(str(sku.id)),
                Text(sku.name),
                Text(sku.service),
                Text(sku.tier),
                Text(f"{sku.metric.name} ({sku.metric.unit})"),
                Text(f"{sku.internal_metric.name} ({sku.internal_metric.unit})"),
            )
        return table


class ClusterSKUFormatter:
    def __call__(self, sku: _ClusterSKU) -> Table:
        table = Table(
            "Field",
            "Value",
            title="Cluster SKU",
            title_justify="left",
            box=box.MINIMAL_HEAVY_HEAD,
        )
        fields = (
            ("ID", str(sku.id)),
            ("Cluster", sku.cluster_name),
            ("Name", sku.name),
            ("Service", sku.service),
            ("Tier", sku.tier),
            ("Metric", f"{sku.metric.name} ({sku.metric.unit})"),
            (
                "Internal metric",
                f"{sku.internal_metric.name} ({sku.internal_metric.unit})",
            ),
            ("Description", sku.description or "—"),
        )
        for label, value in fields:
            table.add_row(label, Text(value, overflow="fold"))
        return table
