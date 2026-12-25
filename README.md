# AI Usage for Herdr

A terminal popup that answers one question: **how much is left in each of my AI plans, and when does it renew?**

It is a [Herdr](https://github.com/herdrdev/herdr) plugin in plain Python, with no dependencies. It shows the 5-hour, weekly and per-model
limits of Claude (one row per account listed by [claude-swap](https://github.com/realiti4/claude-swap)),
plus optional rows for Codex and Antigravity.

- **Instant.** A timer writes a small cache every 2 minutes and the popup only reads it.
- **Free.** It never sends a request to a model; it only reads limits.
- **Private.** Only account aliases are stored, never emails or organization IDs. The cache is readable only by you.
- **Honest.** A reading that failed or is old is shown as unavailable or stale, never as 100% free.

`prefix+u` opens it, `r` refreshes, `q` or `Esc` closes. The labels are in Spanish.

## Install (Linux)

```bash
git clone https://github.com/MigueMercedes/herdr-ai-usage ~/projects/herdr-ai-usage
herdr plugin link ~/projects/herdr-ai-usage
mkdir -p ~/.config/herdr/plugins/config/miguel.ai-usage
cat > ~/.config/herdr/plugins/config/miguel.ai-usage/providers.json <<'JSON'
[
  {"label": "Codex", "command": ["python3", "codex_usage.py"]},
  {"label": "Antigravity", "command": ["python3", "agy_usage.py"]}
]
JSON
cp systemd/ai-usage.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now ai-usage.timer
```

Herdr keybinding (`~/.config/herdr/config.toml`):

```toml
[[keys.command]]
key = "prefix+u"
type = "plugin_action"
command = "miguel.ai-usage.open"
description = "AI usage per account"
```

## Extra providers

`$HERDR_PLUGIN_CONFIG_DIR/providers.json` — any command printing
`{"plan", "windows": [{"label", "used_percent", "resets_at"}]}` works. Relative `*.py` names resolve
to this folder.

## Tests

```bash
python3 -m unittest test_cswap test_usage test_agy_usage test_codex_usage
```

## License

MIT
