# Notes for coding agents

Follow [PROMPT.md](PROMPT.md) when the user wants their phone cleaned up.

- Use `droidclean` for every change to the device. Don't send `pm disable-user`, `pm uninstall`,
  `settings put`, `appops` or `set-home-activity` yourself: changes made that way bypass the safety checks
  and are not in the change record, so `droidclean restore` can't undo them. Read-only commands through
  `droidclean sh` (`dumpsys package`, `pm list packages`, `getprop`) are fine.
- When droidclean refuses something, tell the user what and why. Don't edit `safety.py` or the lists to
  get past a refusal during a session.
- Ask the user before anything listed as "ask" in `discover`'s draft, before `--allow-risky`,
  `--uninstall-for-user`, `--force-home`, the aggressive profile and Private DNS.
- Check what is on screen with `droidclean screenshot` after each batch.
- In this repo: `.venv/bin/ruff check . && .venv/bin/pytest` before committing; `tests/fake_device.py`
  must answer any new shell command you add.
