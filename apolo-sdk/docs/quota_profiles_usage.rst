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
