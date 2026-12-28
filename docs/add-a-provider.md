# Add a provider

1. Write its function in `lib/providers.py`:

   ```python
   def example():
       hint = "Open Example to sign in."
       login = read_login(Path.home() / ".example/auth.json", hint)
       check_expiry(login.get("expires"), "Open Example to renew it.")
       answer = request("https://api.example.com/usage", login["token"])
       return {
           "plan": answer.get("plan") or "",
           "windows": [window("session", answer["used_percent"], epoch(answer.get("resets_at")))],
       }
   ```

   - `window(label, used, resets)` takes the **used** percentage, 0 to 100, and the reset
     time in Unix seconds or `None`. `epoch()` converts ISO dates.
   - The first window is the one on the bar.
   - For a problem the user can fix, raise `QuotaError` with your own words. Do not
     include the answer from the service.
   - Only read the login. Never write to it.

2. Add it to `PROVIDERS`, at the end of the same file.

3. Add it to `providers` in `config.example.json`, and in your own
   `~/.config/ascii-quota/config.json` if you have one:

   ```json
   { "id": "example", "name": "Example", "label": "EX", "enabled": true }
   ```

4. Optional logo: put `example.svg` in `icons/`, give it the next free character in
   `icons.json` and build the font. Then restart Waybar.

   ```bash
   python3 -m venv /tmp/venv && /tmp/venv/bin/pip install fonttools
   /tmp/venv/bin/python icons/build.py
   fc-cache
   ```

   Without a logo, it shows its label on the bar and its name in the panel.

5. Add a test with a sample answer, without real data, and run them all:

   ```bash
   python3 -m unittest discover tests
   ```

To see the result: `bin/ascii-quota refresh --force`.
