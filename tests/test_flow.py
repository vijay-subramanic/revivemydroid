import json

import pytest
from fake_device import FakeDevice

from revivemydroid import background, bench, debloat, discover, launcher, report, restore, tweaks
from revivemydroid.backup import backup
from revivemydroid.record import NoSession, Session


def snapshot(dev):
    return (set(dev.disabled), set(dev.removed), json.dumps(dev.settings, sort_keys=True),
            dict(dev.appops) or {}, dict(dev.buckets), set(dev.whitelist), dict(dev.device_config), dev.home())


def baseline(dev):
    # appops absent and "default" are the same thing to Android; restore writes "default" back.
    s = list(snapshot(dev))
    s[3] = {}
    return s


def test_backup_writes_snapshot(dev, session):
    names = {p.name for p in session.path.iterdir()}
    assert {"session.json", "changes.json", "getprop.txt", "packages-all.txt", "settings-global.txt",
            "roles.json", "device-config.txt"} <= names
    assert session.info()["skin"].startswith("One UI")
    roles = json.loads((session.path / "roles.json").read_text())
    assert roles["home"] == "com.sec.android.app.launcher/.LauncherActivity"


def test_write_commands_need_a_backup(dev, tmp_path):
    with pytest.raises(NoSession):
        Session.latest(tmp_path, dev.serial)


def test_debloat_and_restore_round_trip(dev, session):
    before = snapshot(dev)
    res = debloat.debloat(dev, session, ["com.facebook.appmanager", "com.facebook.services",
                                         "com.samsung.android.bixby.agent", "com.not.installed"], batch=2)
    assert set(res["disabled"]) == {"com.facebook.appmanager", "com.facebook.services",
                                    "com.samsung.android.bixby.agent"}
    assert dev.disabled == set(res["disabled"])
    # one pm call per shell invocation
    assert all(cmd.count("pm ") <= 1 for cmd in dev.log)
    restore.restore(dev, [session])
    assert snapshot(dev) == before
    # running restore again is a no-op
    assert restore.restore(dev, [session]) == 0


def test_core_list_refused_whole(dev, session):
    with pytest.raises(debloat.Refused, match="core"):
        debloat.debloat(dev, session, ["com.facebook.appmanager", "com.google.android.gms"])
    assert dev.disabled == set() and session.changes() == []


def test_role_holders_skipped(dev, session, capsys):
    res = debloat.debloat(dev, session, ["com.samsung.android.honeyboard", "com.google.android.dialer",
                                         "com.facebook.system"])
    assert res["disabled"] == ["com.facebook.system"]
    err = capsys.readouterr().err
    assert "keyboard" in err and "dialer" in err


def test_home_guard(dev, session, capsys):
    res = debloat.debloat(dev, session, ["com.sec.android.app.launcher"])
    assert res["disabled"] == [] and "nothing else could answer Home" in capsys.readouterr().err
    # with a second launcher installed, the stock one may go
    launcher.install(dev, session, __file__)
    res = debloat.debloat(dev, session, ["com.sec.android.app.launcher"])
    assert res["disabled"] == ["com.sec.android.app.launcher"]


def test_risky_needs_flag(dev, session):
    dev.pkgs["com.samsung.android.app.updatecenter"] = "system"
    assert debloat.debloat(dev, session, ["com.samsung.android.app.updatecenter"])["disabled"] == []
    assert debloat.debloat(dev, session, ["com.samsung.android.app.updatecenter"],
                           allow_risky=True)["disabled"] == ["com.samsung.android.app.updatecenter"]


def test_uninstall_fallback_and_restore(dev, session):
    before = snapshot(dev)
    res = debloat.debloat(dev, session, ["com.samsung.android.protected"])
    assert res["disabled"] == [] and res["failed"]
    res = debloat.debloat(dev, session, ["com.samsung.android.protected"], uninstall_fallback=True)
    assert res["removed"] == ["com.samsung.android.protected"]
    restore.restore(dev, [session])
    assert snapshot(dev) == before


def test_dry_run_changes_nothing(dev, session):
    res = debloat.debloat(dev, session, ["com.facebook.appmanager"], dry_run=True)
    assert res["planned"] == ["com.facebook.appmanager"] and not dev.disabled and session.changes() == []


def test_tweaks_profiles_and_restore(dev, session):
    before = snapshot(dev)
    tweaks.apply(dev, session, tweaks.load("aggressive"))
    g = dev.settings["global"]
    assert g["window_animation_scale"] == "0" and g["ble_scan_always_enabled"] == "0"
    assert g["cached_apps_freezer"] == "enabled" and "activity_manager_constants" not in g  # SDK 33
    assert dev.device_config["activity_manager/max_cached_processes"] == "16"
    assert "pm trim-caches 999G" in dev.log
    restore.restore(dev, [session], only="tweaks")
    assert snapshot(dev) == before


def test_tweaks_sdk_gating(tmp_path):
    old = FakeDevice(sdk=27)
    s = backup(old, tmp_path)
    tweaks.apply(old, s, tweaks.load("aggressive"))
    assert old.settings["global"]["activity_manager_constants"] == "max_cached_processes=16"
    assert old.device_config == {} and "cached_apps_freezer" not in old.settings["global"]


def test_profile_validation(tmp_path):
    f = tmp_path / "evil.json"
    f.write_text(json.dumps({"settings": [{"ns": "global", "key": "x", "value": "1; reboot"}]}))
    with pytest.raises(tweaks.ProfileError):
        tweaks.load(str(f))
    assert set(tweaks.available()) >= {"safe", "aggressive", "private-dns-adguard"}


def test_background_and_restore(dev, session):
    before = baseline(dev)
    done = background.restrict(dev, session, ["com.whatsapp", "com.spotify.music", "com.google.android.gms",
                                              "com.google.android.dialer"])
    assert done == ["com.whatsapp", "com.spotify.music"]
    assert dev.appops[("com.whatsapp", "RUN_ANY_IN_BACKGROUND")] == "ignore"
    assert dev.buckets["com.spotify.music"] == 45 and "com.spotify.music" not in dev.whitelist
    restore.restore(dev, [session], only="background")
    after = list(snapshot(dev))
    assert all(v == "default" for v in after[3].values())
    after[3] = {}
    assert after == before


def test_background_suggest(dev):
    text = background.suggest(dev)
    assert "# com.whatsapp" in text and "# com.spotify.music" in text and "dialer" not in text.split("Left out")[0]


def test_launcher_set_home_and_restore(dev, session):
    launcher.install(dev, session, __file__)
    assert launcher.set_home(dev, session)
    assert dev.home() == launcher.COMPONENT
    restore.restore(dev, [session], only="launcher")
    assert dev.home() == "com.sec.android.app.launcher/.LauncherActivity"
    assert "io.github.revivemydroid.launcher" not in dev.pkgs


def test_bench_compare_and_report(dev, session, monkeypatch):
    monkeypatch.setattr(bench.time, "sleep", lambda s: None)
    b = bench.measure(dev, runs=1)
    session.write_json("bench-before-1.json", b)
    debloat.debloat(dev, session, ["com.facebook.appmanager", "com.facebook.services", "com.facebook.system"])
    a = bench.measure(dev, runs=1)
    session.write_json("bench-after-1.json", a)
    assert a["mem_available_mb"] > b["mem_available_mb"] and a["app_processes"] < b["app_processes"]
    assert set(b["cold_start_ms"]) == {"com.android.settings", "com.android.chrome", "com.google.android.dialer"}
    rows = dict((r[0], r) for r in bench.compare(b, a))
    assert rows["Available RAM (MB)"][3].endswith("better")
    md = report.build(session, [session])
    assert "com.facebook.system" in md and "| Available RAM (MB)" in md and "droidclean restore" in md


def test_discover(dev, tmp_path):
    (tmp_path / "oem").mkdir()
    (tmp_path / "oem" / "samsung.txt").write_text(
        "com.facebook.appmanager  # [preload] FB\ncom.samsung.android.bixby.agent  # [assistant] Bixby\n"
        "# com.samsung.android.game.gamehome  # [games] maybe\n")
    g = discover.classify(dev, tmp_path)
    assert [p for p, _ in g["removable"]] == ["com.facebook.appmanager"]
    assert [p for p, _ in g["ask"]] == ["com.samsung.android.bixby.agent"]
    assert [p for p, _ in g["risky"]] == ["com.samsung.android.game.gamehome"]
    assert "com.samsung.android.analytics.x" in [p for p, _ in g["review"]]
    crit = dict(g["critical"])
    assert "com.google.android.gms" in crit and "com.samsung.android.honeyboard" in crit
    text = discover.draft(dev, g)
    active = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert len(active) == 1 and active[0].startswith("com.facebook.appmanager")


def test_mainline_and_overlays(dev, session, tmp_path, capsys):
    dev.pkgs.update({"com.google.mainline.telemetry": "system", "com.google.android.adservices.api": "system",
                     "com.android.devicediagnostics.auto_generated_rro_product__": "system"})
    with pytest.raises(debloat.Refused, match="Mainline"):
        debloat.debloat(dev, session, ["com.google.mainline.telemetry"])
    with pytest.raises(debloat.Refused):
        debloat.debloat(dev, session, ["com.google.android.adservices.api"])
    res = debloat.debloat(dev, session, ["com.android.devicediagnostics.auto_generated_rro_product__"])
    assert res["disabled"] == [] and "overlays" in capsys.readouterr().err
    g = discover.classify(dev, tmp_path)
    crit = dict(g["critical"])
    assert "Mainline" in crit["com.google.mainline.telemetry"]
    assert "Mainline" in crit["com.google.android.adservices.api"]
    assert not any("auto_generated_rro" in p for grp in ("review", "critical") for p, _ in g[grp])


def test_tweak_action_survives_dropped_connection(dev, session, monkeypatch):
    from revivemydroid.device import DeviceError
    real = dev.answer

    def flaky(cmd):
        if cmd.startswith("cmd package bg-dexopt-job"):
            raise DeviceError("adb: device offline")
        return real(cmd)

    monkeypatch.setattr(dev, "answer", flaky)
    lines = tweaks.apply(dev, session, tweaks.load("safe"))
    assert any("lost the connection" in ln for ln in lines)
    assert dev.settings["global"]["window_animation_scale"] == "0.5"


def test_sessions_follow_the_phone_not_the_connection(dev, session, tmp_path):
    dev.props["ro.serialno"] = "ZX42"
    dev._props = None
    from revivemydroid.backup import backup as do_backup
    s1 = do_backup(dev, tmp_path / "b")
    dev.serial = "192.168.1.5:41234"  # same phone, now over Wireless debugging
    assert Session.latest(tmp_path / "b", dev.device_id).path == s1.path
