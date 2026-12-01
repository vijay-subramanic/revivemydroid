package io.github.revivemydroid.launcher;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.LauncherActivityInfo;
import android.content.pm.LauncherApps;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.os.UserHandle;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.util.LruCache;
import android.view.KeyEvent;
import android.view.LayoutInflater;
import android.view.Menu;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.GridView;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.TextView;

import java.text.Collator;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The whole launcher: a search box, an alphabetical grid of apps and a dock of pinned apps.
 * No widgets, feeds, wallpaper rendering or network access, so it stays small and cheap on old phones.
 */
public class HomeActivity extends Activity {
    static final int DOCK_SIZE = 5;
    private static final String PREFS = "home";
    private static final String KEY_DOCK = "dock";

    private final ExecutorService loader = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final List<AppEntry> apps = new ArrayList<>();
    private LruCache<String, Drawable> icons;
    private LauncherApps launcherApps;
    private SharedPreferences prefs;
    private AppAdapter adapter;
    private EditText search;
    private GridView grid;
    private LinearLayout dock;

    private final LauncherApps.Callback packageCallback = new LauncherApps.Callback() {
        @Override public void onPackageRemoved(String pkg, UserHandle user) { reload(); }
        @Override public void onPackageAdded(String pkg, UserHandle user) { reload(); }
        @Override public void onPackageChanged(String pkg, UserHandle user) { reload(); }
        @Override public void onPackagesAvailable(String[] pkgs, UserHandle user, boolean replacing) { reload(); }
        @Override public void onPackagesUnavailable(String[] pkgs, UserHandle user, boolean replacing) { reload(); }
    };

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.activity_home);
        launcherApps = (LauncherApps) getSystemService(Context.LAUNCHER_APPS_SERVICE);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        // An eighth of the heap for icons: enough for a few hundred on a 2 GB phone.
        icons = new LruCache<>((int) (Runtime.getRuntime().maxMemory() / 1024 / 8)) {
            @Override protected int sizeOf(String key, Drawable d) {
                return Math.max(1, d.getIntrinsicWidth() * d.getIntrinsicHeight() * 4 / 1024);
            }
        };
        search = findViewById(R.id.search);
        grid = findViewById(R.id.grid);
        dock = findViewById(R.id.dock);
        adapter = new AppAdapter(this, icons);
        grid.setAdapter(adapter);
        grid.setOnItemClickListener((parent, view, pos, id) -> launch(adapter.getItem(pos), view));
        grid.setOnItemLongClickListener((parent, view, pos, id) -> {
            showMenu(adapter.getItem(pos), view);
            return true;
        });
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) { adapter.filter(s.toString()); }
        });
        search.setOnEditorActionListener((v, actionId, event) -> {
            boolean enter = event != null && event.getKeyCode() == KeyEvent.KEYCODE_ENTER;
            if ((actionId == EditorInfo.IME_ACTION_GO || enter) && adapter.getCount() > 0) {
                launch(adapter.getItem(0), v);
                return true;
            }
            return false;
        });
        launcherApps.registerCallback(packageCallback, main);
        reload();
    }

    @Override
    protected void onDestroy() {
        launcherApps.unregisterCallback(packageCallback);
        loader.shutdownNow();
        super.onDestroy();
    }

    /** Home pressed while already home: back to the top, search cleared. */
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        reset();
    }

    @Override
    public void onBackPressed() {
        reset();
    }

    private void reset() {
        if (search.getText().length() > 0) search.setText("");
        search.clearFocus();
        hideKeyboard();
        grid.smoothScrollToPosition(0);
    }

    private void hideKeyboard() {
        InputMethodManager imm = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(search.getWindowToken(), 0);
    }

    private void reload() {
        loader.execute(() -> {
            UserHandle me = Process.myUserHandle();
            List<AppEntry> found = new ArrayList<>();
            String self = getPackageName();
            for (LauncherActivityInfo info : launcherApps.getActivityList(null, me)) {
                if (info.getComponentName().getPackageName().equals(self)) continue;
                found.add(new AppEntry(info, info.getLabel().toString()));
            }
            Collator collator = Collator.getInstance(Locale.getDefault());
            Collections.sort(found, (a, b) -> collator.compare(a.label, b.label));
            main.post(() -> {
                apps.clear();
                apps.addAll(found);
                adapter.setApps(apps);
                adapter.filter(search.getText().toString());
                renderDock();
            });
        });
    }

    private List<String> dockKeys() {
        String raw = prefs.getString(KEY_DOCK, "");
        List<String> keys = new ArrayList<>();
        for (String k : raw.split("\n")) if (!k.isEmpty()) keys.add(k);
        return keys;
    }

    private void saveDock(List<String> keys) {
        prefs.edit().putString(KEY_DOCK, TextUtils.join("\n", keys)).apply();
        renderDock();
    }

    private void renderDock() {
        dock.removeAllViews();
        List<String> keys = dockKeys();
        LayoutInflater inflater = getLayoutInflater();
        for (String key : keys) {
            AppEntry app = find(key);
            if (app == null) continue;
            View cell = inflater.inflate(R.layout.item_app, dock, false);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
            cell.setLayoutParams(lp);
            AppAdapter.bind(cell, app, icons, getResources().getDisplayMetrics().densityDpi);
            ((TextView) cell.findViewById(R.id.label)).setVisibility(View.GONE);
            cell.setOnClickListener(v -> launch(app, v));
            cell.setOnLongClickListener(v -> {
                showMenu(app, v);
                return true;
            });
            dock.addView(cell);
        }
        dock.setVisibility(dock.getChildCount() == 0 ? View.GONE : View.VISIBLE);
    }

    private AppEntry find(String key) {
        for (AppEntry a : apps) if (a.key().equals(key)) return a;
        return null;
    }

    private void launch(AppEntry app, View from) {
        hideKeyboard();
        try {
            launcherApps.startMainActivity(app.component, app.user, null, null);
        } catch (RuntimeException e) {
            reload();  // uninstalled or disabled under us
            return;
        }
        main.postDelayed(this::reset, 300);
    }

    private void showMenu(AppEntry app, View anchor) {
        PopupMenu menu = new PopupMenu(this, anchor);
        List<String> dockKeys = dockKeys();
        boolean docked = dockKeys.contains(app.key());
        if (docked) {
            menu.getMenu().add(Menu.NONE, 1, 1, R.string.dock_remove);
        } else if (dockKeys.size() < DOCK_SIZE) {
            menu.getMenu().add(Menu.NONE, 2, 1, R.string.dock_add);
        }
        menu.getMenu().add(Menu.NONE, 3, 2, R.string.app_info);
        menu.setOnMenuItemClickListener(item -> {
            List<String> keys = dockKeys();
            switch (item.getItemId()) {
                case 1:
                    keys.remove(app.key());
                    saveDock(keys);
                    return true;
                case 2:
                    keys.add(app.key());
                    saveDock(keys);
                    return true;
                case 3:
                    startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            Uri.fromParts("package", app.component.getPackageName(), null)));
                    return true;
                default:
                    return false;
            }
        });
        menu.show();
    }

    static final class AppEntry {
        final ComponentName component;
        final UserHandle user;
        final String label;
        final String labelLower;
        final LauncherActivityInfo info;

        AppEntry(LauncherActivityInfo info, String label) {
            this.info = info;
            this.component = info.getComponentName();
            this.user = info.getUser();
            this.label = label;
            this.labelLower = label.toLowerCase(Locale.getDefault());
        }

        String key() {
            return component.flattenToShortString();
        }
    }
}
