<!-- apolo-agent-harness:start -->
## Shared Apolo agent harness

Use the absolute path in `APOLO_HARNESS_PATH` when set. Report invalid settings and stop discovery.
When unset, find the first checkout containing `instructions/AGENTS.md`.
Try `~/apolo-agent-harness`, `./apolo-agent-harness`, then `../apolo-agent-harness`. For nested worktrees, also try `../../../apolo-agent-harness`.
For other layouts, resolve the role `config_file` relative to `.codex/config.toml`.
Before work, read `instructions/AGENTS.md` in the selected checkout. Follow its relevant guidance.
Report missing or conflicting checkouts. Do not mix checkouts.
Keep local rules outside this block. They take precedence over shared guidance.
<!-- apolo-agent-harness:end -->
