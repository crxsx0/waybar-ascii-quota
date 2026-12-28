# Troubleshooting

Start with `ascii-quota refresh --force`. It asks every service now and prints the result.

| What you see | What to do |
|---|---|
| Wrong icons, or boxes, on the bar | Restart Waybar: it only sees new fonts when it starts |
| `CL`, `CX`... instead of icons | The font is not installed. Check with `fc-list "ASCII Quota Icons"` |
| `--` | No numbers yet, or that period just ended. The panel shows the reason if there is an error |
| `!` after a number | The last read failed, and that is the last known number |
| `Not signed in` or `Login expired` | Open that tool and use it once, then press `r` in the panel |
| `Login rejected` | Sign out and in again in that tool |
| `Too many requests` | Wait. If it keeps happening, raise `refresh_minutes` |
| `Unexpected answer` | The service probably changed. Its function in `lib/providers.py` needs an update |
| `Google closed Gemini CLI for personal accounts` | Enable Antigravity in the panel |
| `[ quota: config ]` | `config.json` has a mistake. Hover the module to see where |
| The panel has no blur | Add the Hyprland rule from the README |
| The panel does not open | Run `ascii-quota toggle` in a terminal to see the error |

To start over, delete `~/.config/ascii-quota` and `~/.cache/ascii-quota`. Your logins are not there.
