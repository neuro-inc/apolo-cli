# SKU and quota profile management

`apolo admin skus` manages each cluster's SKU catalog.
SKU commands use the selected CLI cluster by default. Use `--cluster NAME` to override it without changing the saved context.
SKU reads require cluster billing-read permission. SKU writes require cluster billing-write permission.
SKU and quota-profile commands use `-o/--output pretty|json`, with `pretty` tables as the default.
Use `-o json` or `--output json` for complete JSON responses.
Both command groups accept `ls` for `list` and `rm` for `delete`.
Use `get --definition` to export editable JSON. Use global `--quiet` to print IDs only.

`apolo admin quota-profiles` manages profile definitions through the admin API.
A profile contains one or more named quotas with SKU selectors, units, limits,
and optional windows. These commands do not assign profiles to organizations or
activate enforcement. The existing org-cluster job quotas remain separate.

System readers can list profiles, inspect SKU previews, and read audit history.
System managers can create, replace, duplicate, confirm, and delete drafts.
Tenant managers cannot use these operations.

## Cluster SKUs

Set `CLUSTER` to the cluster name registered in platform-admin, or omit `--cluster` to use the selected CLI cluster.
Inspect the existing catalog before creating SKUs:

```sh
CLUSTER=default
apolo admin skus list --cluster "$CLUSTER"
apolo admin skus list --cluster "$CLUSTER" --output json
```

Save this CPU definition as `cpu-sku.json`:

```json
{
  "name": "cpu-allocation",
  "service": "compute",
  "tier": "default",
  "metric": {"name": "cpu", "unit": "count"},
  "internal_metric": {"name": "cpu", "unit": "count"},
  "description": "Allocated CPU cores"
}
```

Save this RAM definition as `ram-sku.json`:

```json
{
  "name": "ram-allocation",
  "service": "compute",
  "tier": "default",
  "metric": {"name": "ram", "unit": "gib"},
  "internal_metric": {"name": "ram", "unit": "gib"},
  "description": "Allocated RAM in GiB"
}
```

These allocation definitions match the profile selectors below. Registering a SKU does not configure a meter or convert its measurements.
For production catalogs, match metric names and units to the consuming meter.
Create only the missing SKUs:

```sh
apolo admin skus create --cluster "$CLUSTER" cpu-sku.json
apolo admin skus create --cluster "$CLUSTER" ram-sku.json
```

Copy a returned UUID into `SKU_ID`. Inspect and export its definition:

```sh
SKU_ID='replace-with-sku-uuid'
apolo admin skus get --cluster "$CLUSTER" "$SKU_ID"
apolo admin skus get --cluster "$CLUSTER" "$SKU_ID" --definition > sku-edit.json
```

Edit `sku-edit.json`, then replace the complete definition:

```sh
apolo admin skus update --cluster "$CLUSTER" "$SKU_ID" sku-edit.json
```

The server rejects changes to either metric unit. Definitions exclude `id` and `cluster_name`.
Create and update also accept `-` to read JSON from stdin.
To remove a SKU:

```sh
apolo admin skus delete --cluster "$CLUSTER" "$SKU_ID"
```

The server rejects deletion of SKUs used by price catalogs.

## Quota profiles

Save this definition as `profile.json`. Replace `default` with the actual cluster
name registered in platform-admin. Limits must be quoted decimal strings.

```json
{
  "name": "cpu-ram",
  "cluster_name": "default",
  "quotas": [
    {
      "name": "cpu",
      "selectors": [{"service": "compute", "metric": "cpu"}],
      "expected_unit": "count",
      "limit": "4",
      "mode": "hard"
    },
    {
      "name": "ram",
      "selectors": [{"service": "compute", "metric": "ram"}],
      "expected_unit": "gib",
      "limit": "16",
      "mode": "hard"
    }
  ]
}
```

Create a draft and copy its returned UUID into `PROFILE_ID`:

```sh
apolo admin quota-profiles create profile.json
PROFILE_ID='replace-with-profile-uuid'
apolo admin quota-profiles get "$PROFILE_ID"
apolo admin quota-profiles get "$PROFILE_ID" --definition > edit.json
```

Inspect `preview` before confirmation. Empty selectors produce warnings.
Incompatible SKU units prevent confirmation. Empty matches alone do not prevent
confirmation. The sample selectors match SKUs registered in the profile's cluster.

Edit a limit in `edit.json`, then replace the complete draft:

```sh
apolo admin quota-profiles update "$PROFILE_ID" edit.json
apolo admin quota-profiles audit "$PROFILE_ID"
```

A definition excludes IDs, versions, timestamps, status, and previews.
`get --definition` exports an editable file. `create -` and `update UUID -`
read the definition from stdin. Results use tables on stdout; warnings use stderr.
Add `--output json` to export complete responses, including audit snapshots:

```sh
apolo admin quota-profiles get "$PROFILE_ID" --output json
apolo admin quota-profiles audit "$PROFILE_ID" --output json
```

Confirm a draft when its definition and SKU matches are correct:

```sh
apolo admin quota-profiles confirm "$PROFILE_ID"
```

Confirmation makes the profile immutable. To change a confirmed profile, duplicate it into a new draft:

```sh
apolo admin quota-profiles duplicate "$PROFILE_ID" --name cpu-ram-copy
```

The duplicate has its own UUID and retains the original profile ID in `source_id`.
Use the duplicate's UUID for subsequent edits.

To delete an unconfirmed draft, use its UUID:

```sh
DRAFT_ID='replace-with-draft-uuid'
apolo admin quota-profiles delete "$DRAFT_ID"
apolo admin quota-profiles audit "$DRAFT_ID"
```

Audit history remains available after draft deletion. Confirmed profiles cannot be updated or deleted.
Creating or confirming a profile does not assign it to an organization or enable enforcement.
