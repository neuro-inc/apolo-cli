"""System administration of quota profile definitions."""

import json
from typing import TextIO
from uuid import UUID

import click
from pydantic import ValidationError

from apolo_sdk import _ProfileDefinition, _QuotaProfileView

from .formatters.quota_profiles import (
    QuotaProfileAuditFormatter,
    QuotaProfileFormatter,
    QuotaProfilesFormatter,
)
from .root import Root
from .utils import alias, argument, group, option


def _read_definition(file: TextIO) -> _ProfileDefinition:
    try:
        return _ProfileDefinition.model_validate_json(file.read())
    except ValidationError as exc:
        raise click.ClickException(str(exc)) from exc


def _print_profile(root: Root, profile: _QuotaProfileView, output: str) -> None:
    if output == "json":
        click.echo(profile.model_dump_json(indent=2))
    elif root.quiet:
        click.echo(str(profile.id))
    else:
        with root.pager():
            root.print(QuotaProfileFormatter()(profile))
    _warn_profile(root, profile)


def _warn_profile(root: Root, profile: _QuotaProfileView) -> None:
    if root.quiet:
        return
    for preview in profile.preview:
        if preview.empty_selector_indexes:
            click.echo(
                f"Warning: quota {preview.quota!r} has selectors with no matching "
                f"SKUs: {list(preview.empty_selector_indexes)}.",
                err=True,
            )
        if preview.incompatible_sku_ids:
            click.echo(
                f"Warning: quota {preview.quota!r} matches incompatible SKU units. "
                "Confirmation will fail.",
                err=True,
            )


@group()
def quota_profiles() -> None:
    """Manage quota profiles and their quotas.

    These commands require system administration permissions. Profiles contain
    quota definitions. Creating or confirming a profile does not assign it to
    an organization or enforce its limits.

    Commands show tables by default; use --output json for complete API responses.
    Create and update accept a definition file, or '-' for
    stdin. Limits must be decimal strings. Update replaces the entire draft.
    Confirmed profiles are immutable; duplicate a profile to change its quotas.
    """


@quota_profiles.command(name="list")
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def list_profiles(root: Root, output: str) -> None:
    """List profiles with SKU previews."""
    profiles = await root.client._admin.list_quota_profiles()
    if output == "json":
        click.echo(json.dumps([p.model_dump(mode="json") for p in profiles], indent=2))
    elif root.quiet:
        for profile in profiles:
            click.echo(str(profile.id))
    else:
        with root.pager():
            root.print(QuotaProfilesFormatter()(profiles))
    for profile in profiles:
        _warn_profile(root, profile)


@quota_profiles.command(name="get")
@argument("profile_id", type=click.UUID)
@option(
    "--definition", is_flag=True, help="Export an editable definition without metadata."
)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def get_profile(
    root: Root, profile_id: UUID, definition: bool, output: str
) -> None:
    """Get a profile or export its definition."""
    if definition and output == "json":
        raise click.UsageError("Use either --definition or --output json.")
    profile = await root.client._admin.get_quota_profile(profile_id)
    if definition:
        click.echo(profile.as_definition().model_dump_json(indent=2, exclude_none=True))
    else:
        _print_profile(root, profile, output)


@quota_profiles.command(name="create")
@argument("file", type=click.File("r", encoding="utf-8"))
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def create_profile(root: Root, file: TextIO, output: str) -> None:
    """Create a draft from a JSON definition."""
    profile = await root.client._admin.create_quota_profile(_read_definition(file))
    _print_profile(root, profile, output)


@quota_profiles.command(name="update")
@argument("profile_id", type=click.UUID)
@argument("file", type=click.File("r", encoding="utf-8"))
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def update_profile(
    root: Root, profile_id: UUID, file: TextIO, output: str
) -> None:
    """Replace a draft's JSON definition."""
    profile = await root.client._admin.update_quota_profile(
        profile_id, _read_definition(file)
    )
    _print_profile(root, profile, output)


@quota_profiles.command(name="duplicate")
@argument("profile_id", type=click.UUID)
@option("--name", default=None, help="Name for the duplicated draft.")
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def duplicate_profile(
    root: Root, profile_id: UUID, name: str | None, output: str
) -> None:
    """Duplicate a profile into a draft."""
    profile = await root.client._admin.duplicate_quota_profile(profile_id, name=name)
    _print_profile(root, profile, output)


@quota_profiles.command(name="confirm")
@argument("profile_id", type=click.UUID)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def confirm_profile(root: Root, profile_id: UUID, output: str) -> None:
    """Confirm a draft as immutable."""
    profile = await root.client._admin.confirm_quota_profile(profile_id)
    _print_profile(root, profile, output)


@quota_profiles.command(name="delete")
@argument("profile_id", type=click.UUID)
async def delete_profile(root: Root, profile_id: UUID) -> None:
    """Delete a draft and retain its audit."""
    await root.client._admin.delete_quota_profile(profile_id)
    if not root.quiet:
        click.echo(f"Deleted quota profile {profile_id}.")


@quota_profiles.command(name="audit")
@argument("profile_id", type=click.UUID)
@option(
    "-o",
    "--output",
    type=click.Choice(["pretty", "json"]),
    default="pretty",
    show_default=True,
    help="Output format. JSON includes the complete API response.",
)
async def audit_profile(root: Root, profile_id: UUID, output: str) -> None:
    """Show a profile's audit history."""
    entries = await root.client._admin.get_quota_profile_audit(profile_id)
    if output == "json":
        click.echo(
            json.dumps([entry.model_dump(mode="json") for entry in entries], indent=2)
        )
    elif root.quiet:
        for entry in entries:
            click.echo(str(entry.id))
    else:
        with root.pager():
            root.print(QuotaProfileAuditFormatter()(entries))


quota_profiles.add_command(alias(list_profiles, "ls", deprecated=False))
quota_profiles.add_command(alias(delete_profile, "rm", deprecated=False))
