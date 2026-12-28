# How it works

```
Waybar (every minute) ──> ascii-quota waybar ───┐
                                                ├──> cache ──> lib/providers.py ──> each service
Click ──> ascii-quota toggle ──> panel ─────────┘    (only when the numbers are old)
```

Nothing runs in the background. Waybar starts the script, which prints and exits.
The panel is a Quickshell window that quits when it closes.

| File | What it does |
|---|---|
| `bin/ascii-quota` | Commands, config, cache and the text for the bar |
| `lib/providers.py` | Everything that reads a login or talks to a service |
| `panel/shell.qml` | The panel. It only calls `ascii-quota` and draws the answer |
| `config.example.json` | The defaults |
| `icons/` | Logos, and the script that turns them into a font |
| `tests/` | Tests, without network or real logins |

## Reading the quotas

Waybar asks every minute, but a service is only asked when its numbers are older than
`refresh_minutes`. A failure counts as an attempt too, so an outage is not retried
every minute. The panel also checks every minute while it is open, and `r` skips the wait.

A lock keeps the bar and the panel from asking at the same time.

When a service fails, its last numbers stay next to the error, and the bar adds a `!`.
When a period ends before there are new numbers, it shows `--`, since the old number
no longer applies.

## Files it writes

| File | Contents |
|---|---|
| `~/.config/ascii-quota/config.json` | Your settings. Created the first time you change something in the panel |
| `~/.cache/ascii-quota/state.json` | Percentages, plan, reset times and errors. Only your user can read it |
| `~/.cache/ascii-quota/state.lock` | The lock. Always empty |

The panel saves the whole config, defaults included. After that, a new default in
`config.example.json` does not change your setup.

## Security

- Logins are only read. Renewing one could sign you out of the tool that owns it.
- An expired login is reported without sending it.
- Each token goes to one fixed HTTPS address, and redirects are refused.
- Answers from the services are never shown as errors, since they could have private data.
- Antigravity goes through `agy`, because Google only allows its login in its own tools.

## Decisions

- **No CodexBar CLI.** The first version used it. Reading the quotas here means less
  code to trust, at the cost of fixing it when a service changes.
- **Logos as a font.** The same file works in Waybar and in the panel, and takes the
  color and opacity of the text.
- **The compositor fades the panel.** If the panel faded itself, its blur would stay
  behind for a moment, like a ghost. It only animates what is inside, and the slide in.
- **Namespace `widget-quota`.** Compositors use it to put blur behind the panel.
