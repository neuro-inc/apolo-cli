Add cluster SKU CRUD to the admin client and SDK, exposed through `apolo admin skus`.
Add `apolo admin quota-profiles` commands for draft CRUD, duplication, confirmation, SKU previews, and audit history.
Both command groups display tables by default, with `--output json` for complete responses and `get --definition` for editable JSON.
Use `-o pretty|json` to select the output format, `ls` as an alias for `list`, and `rm` as an alias for `delete`.
SKU commands use the selected CLI cluster by default; `--cluster NAME` overrides it without changing the saved context.
