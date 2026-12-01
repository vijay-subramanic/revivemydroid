package io.github.revivemydroid.launcher;

import android.content.Context;
import android.graphics.drawable.Drawable;
import android.util.LruCache;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.ImageView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** The app grid. Filtering is a plain substring match on the label, which is all a launcher search needs. */
final class AppAdapter extends BaseAdapter {
    private final LayoutInflater inflater;
    private final LruCache<String, Drawable> icons;
    private final int density;
    private List<HomeActivity.AppEntry> all = new ArrayList<>();
    private final List<HomeActivity.AppEntry> shown = new ArrayList<>();

    AppAdapter(Context context, LruCache<String, Drawable> icons) {
        this.inflater = LayoutInflater.from(context);
        this.icons = icons;
        this.density = context.getResources().getDisplayMetrics().densityDpi;
    }

    void setApps(List<HomeActivity.AppEntry> apps) {
        all = new ArrayList<>(apps);
    }

    void filter(String query) {
        String q = query.trim().toLowerCase(Locale.getDefault());
        shown.clear();
        for (HomeActivity.AppEntry a : all) {
            if (q.isEmpty() || a.labelLower.contains(q)) shown.add(a);
        }
        notifyDataSetChanged();
    }

    @Override public int getCount() { return shown.size(); }
    @Override public HomeActivity.AppEntry getItem(int i) { return shown.get(i); }
    @Override public long getItemId(int i) { return i; }

    @Override
    public View getView(int position, View convert, ViewGroup parent) {
        View v = convert != null ? convert : inflater.inflate(R.layout.item_app, parent, false);
        bind(v, getItem(position), icons, density);
        return v;
    }

    static void bind(View cell, HomeActivity.AppEntry app, LruCache<String, Drawable> icons, int density) {
        ImageView icon = cell.findViewById(R.id.icon);
        TextView label = cell.findViewById(R.id.label);
        Drawable d = icons.get(app.key());
        if (d == null) {
            d = app.info.getBadgedIcon(density);
            icons.put(app.key(), d);
        }
        icon.setImageDrawable(d);
        label.setText(app.label);
        cell.setContentDescription(app.label);
    }
}
