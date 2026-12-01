import pytest

from revivemydroid import lists, safety


def test_parse_bom_crlf_comments_and_tags():
    text = "﻿# header\r\ncom.a.b   # [telemetry] tracks you\r\n\r\n  com.c.d\r\n# com.e.f  # [caution] maybe\r\n"
    es = lists.parse(text)
    assert [e.pkg for e in es] == ["com.a.b", "com.c.d"]
    assert es[0].tag == "telemetry" and es[0].note == "tracks you"
    withc = lists.parse(text, include_commented=True)
    assert [(e.pkg, e.active) for e in withc] == [("com.a.b", True), ("com.c.d", True), ("com.e.f", False)]
    assert withc[2].tag == "caution"


def test_prose_comments_are_not_entries():
    assert lists.parse("# Apply: droidclean debloat x\n# Everything is DISABLED", include_commented=True) == []


@pytest.mark.parametrize("bad", ["com.x;reboot", "com.x$(id)", "rm -rf /", "../etc", "nodots", "com.x|y"])
def test_injection_refused(tmp_path, bad):
    f = tmp_path / "l.txt"
    f.write_text(f"com.ok.one\n{bad}\n")
    with pytest.raises(lists.ListError, match="not a package name"):
        lists.load(f)


def test_empty_list_refused(tmp_path):
    f = tmp_path / "l.txt"
    f.write_text("# only comments\n\n")
    with pytest.raises(lists.ListError, match="no package names"):
        lists.load(f)


def test_missing_list(tmp_path):
    with pytest.raises(lists.ListError, match="cannot read"):
        lists.load(tmp_path / "nope.txt")


def test_dedupe_keeps_order(tmp_path):
    f = tmp_path / "l.txt"
    f.write_text("com.b.b\ncom.a.a\ncom.b.b\n")
    assert lists.load(f) == ["com.b.b", "com.a.a"]


@pytest.mark.parametrize("pkg", ["android", "com.android.systemui", "com.google.android.gms", "com.android.phone",
                                 "com.android.providers.telephony", "com.android.providers.contacts",
                                 "com.google.android.permissioncontroller", "com.miui.securitycenter",
                                 "com.android.networkstack.tethering", "com.google.android.webview",
                                 "com.sec.imsservice", "android.ext.services",
                                 "com.google.mainline.telemetry", "com.google.mainline.adservices"])
def test_core_refused(pkg):
    assert safety.core([pkg]) == [pkg]


@pytest.mark.parametrize("pkg", ["com.android.providers.calendar", "com.facebook.appmanager",
                                 "com.samsung.android.bixby.agent", "com.android.chrome"])
def test_not_core(pkg):
    assert safety.core([pkg]) == []


def test_risky():
    assert safety.risky(["com.samsung.android.app.updatecenter", "com.android.stk", "com.facebook.system"]) == \
        ["com.samsung.android.app.updatecenter", "com.android.stk"]
