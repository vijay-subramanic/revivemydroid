# Contributing

The most useful contribution is a **tested device list**: see [`devices/README.md`](devices/README.md).

## Package knowledge (`lists/`)

Add a package to `lists/common/` or `lists/oem/` only if you have seen it on a real phone and know what
it does (`dumpsys package <name>`, or its own screen). Tag it (see [`lists/README.md`](lists/README.md))
and say what stops working without it. When you're not sure, add the line commented out with `[caution]`.

## The core list (`revivemydroid/safety.py`)

If a package stopped a phone booting, calling or installing apps, add it to `CORE_RE` with a comment
linking the issue. Don't remove entries without an issue showing it is safe on every firmware where the
package exists.

## Code

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/ruff check . && .venv/bin/pytest
```

Tests run against `tests/fake_device.py`, an in-memory phone that answers the shell commands droidclean
sends. A new command needs an answer there and a test that restores cleanly. Every change to the device
must be recorded with `session.add(...)` **before** it is sent, together with the value it replaces.

The launcher (`launcher/`) builds with `./gradlew assembleDebug` (JDK 17+, Android SDK). Keep it free of
dependencies. It is small because it uses only the Android framework.
