# Security

- droidclean runs shell commands on your phone over ADB. List entries and tweak values are validated
  against strict patterns before they reach a shell (`lists.PKG_RE`, `tweaks.SAFE_VALUE_RE`), and a list
  with a single bad line is refused whole. Please report any way past that.
- Network ADB (port 5555, or Wireless debugging) gives a shell to whoever can reach it, and on firmware
  with `ro.adb.secure=0` it doesn't ask first. Turn debugging off when you're done.
  `droidclean connect` warns when `ro.adb.secure` is 0 or unset.
- The launcher has no INTERNET permission and stores only your dock order.

Report vulnerabilities privately through GitHub's "Report a vulnerability" on this repository.
