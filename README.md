# waybar-ascii-quota

AI subscription quotas in Waybar, with a glass and ASCII panel on click.

![The bar and the panel on the desktop](docs/images/desktop.png)

| Quotas | Config |
|---|---|
| ![Quotas of each provider](docs/images/panel.png) | ![Choosing and sorting providers](docs/images/config.png) |

The numbers are examples. The desktop is [ascii-dotfiles](https://github.com/crxsx0/ascii-dotfiles).

Written from scratch with the Python standard library: no packages, no background service.

There is nothing to log in to here. It reuses the login each tool already saved:

| Provider | Reads | Asks |
|---|---|---|
| Claude | `~/.claude/.credentials.json` | `api.anthropic.com` |
| Codex | `~/.codex/auth.json` | `chatgpt.com` |
| Gemini | `~/.gemini/oauth_creds.json` | `cloudcode-pa.googleapis.com` |
| Antigravity | Nothing | The `agy usage --json` command |

- Logins are only read. If one expires, open its tool to renew it.
- Each token goes only to its own service, and redirects are refused.
- Only percentages, plan names, reset times and our own error messages are saved.

Claude, Codex and Gemini do not document these addresses for other programs, so they can
change without notice. Everything that talks to them is in `lib/providers.py`.

## Install

Needs Python 3.11+, Waybar and Quickshell.

```bash
git clone https://github.com/crxsx0/waybar-ascii-quota.git ~/waybar-ascii-quota
cd ~/waybar-ascii-quota
mkdir -p ~/.local/bin
ln -s "$PWD/bin/ascii-quota" ~/.local/bin/ascii-quota
mkdir -p ~/.local/share/fonts
ln -s "$PWD/icons/icons.otf" ~/.local/share/fonts/ascii-quota-icons.otf
fc-cache
```

The font has the provider logos for the bar. Without it, the bar shows the text labels.
Restart Waybar after installing it: a reload does not pick up new fonts.

Add `"custom/quota"` to a module list in `~/.config/waybar/config.jsonc`, and:

```jsonc
"custom/quota": {
    "exec": "~/.local/bin/ascii-quota waybar",
    "return-type": "json",
    "interval": 60,
    "signal": 9,
    "on-click": "~/.local/bin/ascii-quota toggle"
}
```

The module gets a `normal`, `warning`, `critical` or `empty` class for `style.css`:

```css
#custom-quota { padding: 0 10px; }
#custom-quota.critical { font-weight: bold; }
```

For the blur, in Hyprland (Lua config):

```lua
hl.layer_rule({
    name  = "glass-quota",
    match = { namespace = "^widget-quota$" },
    blur  = true,
    ignore_alpha = 0.02,
})
```

## Panel

| Key | Action |
|---|---|
| `r` | Read the quotas now |
| `u` | Switch between used and remaining |
| `c` | Enable, disable and reorder providers |
| `Esc`, `q` or a click outside | Close |

It only runs while open.

## Commands

| Command | What it does |
|---|---|
| `ascii-quota toggle` | Open or close the panel |
| `ascii-quota refresh [--force]` | Read the quotas that are due, or all of them |
| `ascii-quota state` | Print the saved quotas as JSON |
| `ascii-quota enable\|disable <id>` | Turn a provider on or off |
| `ascii-quota move <id> up\|down` | Reorder a provider |
| `ascii-quota show used\|remaining` | Choose which percentage to show |
| `ascii-quota waybar` | Print the Waybar module |

## Configure

The panel saves to `~/.config/ascii-quota/config.json`. To edit it by hand, start
from `config.example.json`; anything you leave out uses the default. If you include
`providers`, list all the ones you want.

| Option | What it does |
|---|---|
| `show` | `used` or `remaining` |
| `bar_window` | `session` shows the first quota of each provider, `highest` the most used one |
| `refresh_minutes` | How often the quotas are read, also while the panel is open |
| `warning`, `critical` | Used percentages that change the class |
| `providers` | Order, names and bar labels |
| `style` | Colors, font, size, transparency (`tint`), corners, bar characters and `animations` (`true` or `false`) |

**Gemini:** in June 2026 Google stopped serving Gemini CLI logins for personal, AI Pro and
Ultra accounts. For those, enable `antigravity` instead (needs `agy` 1.5.22+).
`gemini` still works with Code Assist Standard and Enterprise.

Claude and Codex are tested with real accounts. Gemini and Antigravity are only tested
with sample answers so far.

## Documentation

- [How it works](docs/how-it-works.md): files, cache, security and decisions
- [Add a provider](docs/add-a-provider.md)
- [Troubleshooting](docs/troubleshooting.md)

## Test

```bash
python3 -m unittest discover tests
```

## License

[MIT](LICENSE)

## Credits

The logo drawings come from [CodexBar](https://github.com/steipete/CodexBar), see `icons/NOTICE`.
