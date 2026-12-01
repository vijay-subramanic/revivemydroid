# Dos and don'ts

**Do**
- Run `droidclean backup` first. The tool enforces it.
- Disable in small batches and check the dialer, keyboard and one app you use daily in between.
- Keep the backup folder until you are sure everything works for a week.
- Prefer `background` restriction over disabling for apps you use now and then.
- Charge the phone during `tweaks`: the compile job runs for a long time.

**Don't**
- Don't edit `safety.py` to get a package past the core check because a forum post said it was safe.
  The check exists because a phone failed to boot.
- Don't disable Play Services or the Play Store "for speed". Push, location, sign-in and security
  updates go with them.
- Don't run `pm uninstall` by hand. Use `--uninstall-for-user` so it is recorded and restorable.
- Don't launch packages named factory, test, diag or engineer mode to see what they do.
- Don't leave USB debugging and Wireless debugging on when you're done.
