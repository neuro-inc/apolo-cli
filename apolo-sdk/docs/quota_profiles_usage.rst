SKUs and quota profiles
======================

Cluster SKU catalogs
--------------------

The experimental ``client._admin`` API supports cluster SKU management.
Definitions use frozen Pydantic models. SKU IDs use ``uuid.UUID``.

.. code-block:: python

   import apolo_sdk

   sku_definition = apolo_sdk._SKUDefinition(
       name="cpu-allocation",
       service="compute",
       tier="default",
       metric=apolo_sdk._SKUMetric(name="cpu", unit="count"),
       internal_metric=apolo_sdk._SKUMetric(name="cpu", unit="count"),
   )

   async with apolo_sdk.get() as client:
       sku = await client._admin.create_cluster_sku("default", sku_definition)
       catalog = await client._admin.list_cluster_skus("default")
       editable_sku = sku.as_definition()

Available methods are ``list_cluster_skus``, ``get_cluster_sku``,
``create_cluster_sku``, ``update_cluster_sku``, and ``delete_cluster_sku``.
Each method takes the cluster name first. Get, update, and delete also take a SKU ID.
Create and update take a ``_SKUDefinition``. Update replaces the complete definition.
Responses use ``_ClusterSKU``. List returns a list of these models.

Reads require cluster billing-read permission. Writes require cluster billing-write permission.
The server rejects metric unit changes and deletion of SKUs used by price catalogs.
Registering a SKU does not configure metering or pricing.

Quota profiles
--------------

The experimental ``client._admin`` API exposes quota profile management through
``neuro-admin-client``. Profile definitions use frozen Pydantic models.
Limits use ``Decimal`` or decimal strings. Serialization preserves their precision.
Omitted selector fields impose no restriction. Selectors require at least one field.
An exact SKU ID cannot be combined with template fields.
Exact SKU selectors require a cluster profile.
A selector's cluster must match the profile's cluster.

.. code-block:: python

   from decimal import Decimal

   import apolo_sdk

   definition = apolo_sdk._ProfileDefinition(
       name="cpu-quota",
       cluster_name="default",
       quotas=(
           apolo_sdk._ProfileQuota(
               name="cpu",
               selectors=(apolo_sdk._SKUSelector(service="compute", metric="cpu"),),
               expected_unit="count",
               limit=Decimal("4"),
               mode="hard",
           ),
       ),
   )

   async with apolo_sdk.get() as client:
       profile = await client._admin.create_quota_profile(definition)
       editable = profile.as_definition()
       history = await client._admin.get_quota_profile_audit(profile.id)

Available methods are ``list_quota_profiles``, ``get_quota_profile``,
``create_quota_profile``, ``update_quota_profile``, ``delete_quota_profile``,
``duplicate_quota_profile``, ``confirm_quota_profile``, and
``get_quota_profile_audit``. Profile IDs use ``uuid.UUID``.

Create and update take a ``_ProfileDefinition``. Update replaces the entire draft.
Read and write responses include per-quota SKU previews. List returns a list of
``_QuotaProfileView`` models. Audit returns ``_QuotaProfileAudit`` models with
before and after snapshots. ``duplicate_quota_profile`` accepts an optional
keyword argument, ``name``.

System readers can inspect profiles. System managers can modify drafts.
Confirmed profiles are immutable. Duplicate a profile to edit its quotas.
The SDK preserves its standard authentication, authorization, validation, and
not-found exceptions. Profile creation and confirmation do not assign or enforce
an organization's quotas.

Selector previews
-----------------

``_SKUSelector.matches(sku)`` uses Admin's exact, case-sensitive matching rules.
Supplied fields are combined with AND. Metric selectors compare names, not units.
The client does not expand wildcards. An exact SKU ID cannot contain template fields.

To preview a selector with the CLI, omit the SKU ID and supply selector options:

.. code-block:: console

   apolo admin skus get --service compute --metric cpu
   apolo admin skus get --cluster default --tier default --internal-metric ram -o json

Preview reads the selected cluster's catalog and filters it locally. It returns a
list, including an empty list when no SKU matches. These commands do not create
profiles or validate quota limits and units. ``get SKU_ID`` retains its single-SKU
response and supports ``--definition``.

Cluster defaults and organization assignments
--------------------------------------------

Cluster defaults apply to future organization joins. Changing or clearing a default
preserves existing assignments. Backfill explicitly assigns the default to every
unassigned membership in the cluster. Applying a draft profile confirms it.

Read the relevant revision before each write. Default revisions belong to clusters;
assignment revisions belong to org-cluster memberships. Neither is a profile version.
The server returns HTTP 409 for stale revisions. The SDK reports these conflicts as
``IllegalArgumentError`` and does not retry them. Read and review the latest state
before submitting another change.

.. code-block:: python

   from uuid import UUID

   import apolo_sdk

   async def set_default(profile_id: UUID) -> apolo_sdk._ClusterQuotaDefault:
       async with apolo_sdk.get() as client:
           current = await client._admin.get_cluster_quota_default("default")
           return await client._admin.set_cluster_quota_default(
               "default",
               apolo_sdk._SetClusterQuotaDefaultRequest(
                   expected_revision=current.revision,
                   profile_id=profile_id,
               ),
           )

Pass ``profile_id=None`` to clear a default. To backfill, call
``backfill_cluster_quota_default(cluster_name, request)``
with a ``_BackfillQuotaSchedulesRequest`` and the default's expected revision.
The result contains ``assigned``, the number
of newly assigned memberships.

Use ``get_org_quota_schedule(cluster_name, org_name)`` to read an organization's
schedule, effective profile, and next transition. To replace its current and future
assignments, call ``replace_org_quota_schedule`` with a ``_ReplaceQuotaScheduleRequest``.
The request contains ``expected_revision`` and one to 100 ``_QuotaAssignmentChange``
entries. Each entry contains ``profile_id``, ``starts_at``, and ``ends_at``.

Times accept UTC-aware Python datetimes or UTC ISO datetime strings. Numeric
Unix timestamps are rejected. Null ``starts_at`` starts the first interval at the
database time. Intervals must be contiguous, and the last interval must remain open.
Admin validates schedule boundaries and profile compatibility. Past intervals remain
in history. An immediate replacement removes previously scheduled future changes.

``get_cluster_quota_default_audit`` and ``get_org_quota_schedule_audit`` return one
page of ``_QuotaPolicyAudit`` records. Both accept keyword arguments ``after_id``
(default zero) and ``limit`` (one to 100, default 100). Pass the final record's ID
as ``after_id`` to read the next page. Stop when a page has fewer than ``limit`` records.
Audit IDs are independent of policy revisions.
