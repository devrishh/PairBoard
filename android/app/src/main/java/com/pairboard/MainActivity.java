package com.pairboard;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.InputMethodInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Setup and pairing screen: where to point the laptop helper, what is switched on, and the keys to know. */
public class MainActivity extends Activity {
    private final Handler h = new Handler(Looper.getMainLooper());
    private LinearLayout pill;
    private View pillDot;
    private TextView pillText, addrMain, addrPort, addrExtra;
    private LinearLayout keyRow;
    private Row ctl;
    private TextView restricted;
    private Switch power;
    private String addrCopy = "";

    private static final class Row {
        ImageView icon; TextView status; Button action; LinearLayout view;
    }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(20), dp(28), dp(20), dp(32));
        int width = Math.min(getResources().getDisplayMetrics().widthPixels, dp(560));
        scroll.addView(col, new FrameLayout.LayoutParams(width, -2, Gravity.CENTER_HORIZONTAL));

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.addView(text("Pairboard", 30, R.color.text, true), new LinearLayout.LayoutParams(0, -2, 1f));
        power = new Switch(this);
        power.setContentDescription("Pairboard on or off");
        power.setMinimumHeight(dp(48));
        power.setThumbTintList(new ColorStateList(new int[][]{{android.R.attr.state_checked}, {}},
                new int[]{getColor(R.color.accent), getColor(R.color.text_muted)}));
        power.setTrackTintList(new ColorStateList(new int[][]{{android.R.attr.state_checked}, {}},
                new int[]{getColor(R.color.accent_soft), getColor(R.color.line)}));
        power.setOnCheckedChangeListener((v, on) -> {
            if (on == Hub.enabled(this)) return;
            Hub.setEnabled(this, on);
            refresh();
        });
        head.addView(power);
        col.addView(head);
        TextView lead = text("Use your laptop keyboard on this phone. Your own keyboard stays as it is. When you are done, switch this off: it turns Accessibility off too.", 15, R.color.text_muted, false);
        lead.setPadding(0, dp(4), 0, dp(14));
        col.addView(lead);

        pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(14), dp(8), dp(16), dp(8));
        pillDot = new View(this);
        LinearLayout.LayoutParams pd = new LinearLayout.LayoutParams(dp(8), dp(8));
        pd.rightMargin = dp(10);
        pill.addView(pillDot, pd);
        pillText = text("", 14, R.color.text, true);
        pill.addView(pillText);
        col.addView(pill, new LinearLayout.LayoutParams(-2, -2));

        col.addView(pairCard());
        col.addView(setupCard());
        col.addView(shortcutsCard());

        Button fresh = textButton("Make a new secret");
        fresh.setOnClickListener(v -> new AlertDialog.Builder(this)
                .setTitle("Make a new secret?")
                .setMessage("Your laptop disconnects until you enter the new secret in the helper.")
                .setPositiveButton("Make new secret", (d, w) -> {
                    getSharedPreferences("pairboard", MODE_PRIVATE).edit().putString("secret", Proto.newSecret()).apply();
                    refresh();
                })
                .setNegativeButton("Cancel", null).show());
        LinearLayout.LayoutParams fp = new LinearLayout.LayoutParams(-2, dp(48));
        fp.topMargin = dp(12);
        fp.gravity = Gravity.CENTER_HORIZONTAL;
        col.addView(fresh, fp);

        setContentView(scroll);
        if (android.os.Build.VERSION.SDK_INT >= 30) {   // older versions take this from AppTheme
            boolean night = (getResources().getConfiguration().uiMode & android.content.res.Configuration.UI_MODE_NIGHT_MASK)
                    == android.content.res.Configuration.UI_MODE_NIGHT_YES;
            int bars = android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(night ? 0 : bars, bars);
        }
    }

    @Override protected void onResume() { super.onResume(); askPhotos(); loop(); }

    /** One permission prompt, shown the first time the app opens (and again if the laptop asks for photos while access is missing). */
    private void askPhotos() {
        if (PhotoList.allowed(this)) return;
        android.content.SharedPreferences sp = getSharedPreferences("pairboard", MODE_PRIVATE);
        if (sp.getBoolean("photosAsked", false) && !Hub.photoWanted) return;
        sp.edit().putBoolean("photosAsked", true).apply();
        Hub.photoWanted = false;
        requestPermissions(new String[]{android.os.Build.VERSION.SDK_INT >= 33
                ? android.Manifest.permission.READ_MEDIA_IMAGES : android.Manifest.permission.READ_EXTERNAL_STORAGE}, 7);
    }
    @Override protected void onPause() { h.removeCallbacksAndMessages(null); super.onPause(); }

    private void loop() { refresh(); h.postDelayed(this::loop, 1500); }

    // ---- cards --------------------------------------------------------------------------------

    private LinearLayout card(String title, String sub) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackgroundResource(R.drawable.card);
        c.setPadding(dp(20), dp(20), dp(20), dp(20));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(16);
        c.setLayoutParams(lp);
        c.addView(text(title, 18, R.color.text, true));
        if (sub != null) {
            TextView s = text(sub, 14, R.color.text_muted, false);
            s.setPadding(0, dp(4), 0, 0);
            c.addView(s);
        }
        return c;
    }

    private View pairCard() {
        LinearLayout c = card("Pair with your laptop", "Enter this address and secret in the Pairboard helper.");

        LinearLayout addr = new LinearLayout(this);
        addr.setOrientation(LinearLayout.HORIZONTAL);
        addr.setGravity(Gravity.CENTER_VERTICAL);
        addrMain = text("", 24, R.color.text, false);
        addrMain.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        addrPort = text("", 24, R.color.text_muted, false);
        addrPort.setTypeface(Typeface.MONOSPACE);
        addr.addView(addrMain);
        addr.addView(addrPort);
        View grow = new View(this);
        addr.addView(grow, new LinearLayout.LayoutParams(0, 1, 1f));
        ImageButton copy = iconButton(R.drawable.ic_copy, "Copy address");
        copy.setOnClickListener(v -> copyText("Address", addrCopy));
        addr.addView(copy, new LinearLayout.LayoutParams(dp(48), dp(48)));
        LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(-1, -2);
        ap.topMargin = dp(16);
        c.addView(addr, ap);

        addrExtra = text("", 12.5f, R.color.text_muted, false);
        c.addView(addrExtra);

        keyRow = new LinearLayout(this);
        keyRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams kp = new LinearLayout.LayoutParams(-1, -2);
        kp.topMargin = dp(16);
        c.addView(keyRow, kp);

        final Button copySecret = primaryButton("Copy secret");
        copySecret.setOnClickListener(v -> {
            copyText("Secret", PairboardIme.secret(this));
            copySecret.setText("Copied");
            h.postDelayed(() -> copySecret.setText("Copy secret"), 1600);
        });
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-1, dp(52));
        cp.topMargin = dp(16);
        c.addView(copySecret, cp);

        TextView hint = text("Same Wi-Fi, or this phone's hotspot.", 13, R.color.text_muted, false);
        hint.setPadding(0, dp(12), 0, 0);
        c.addView(hint);
        return c;
    }

    private View setupCard() {
        LinearLayout c = card("Setup", null);
        ctl = row("Accessibility");
        ctl.action.setOnClickListener(v -> {
            if (controlsOn() && Hub.access != null) {
                Hub.access.disableSelf();   // an accessibility service may turn itself off
                h.postDelayed(this::refresh, 400);
            } else startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        });
        c.addView(ctl.view);
        restricted = text("Switch greyed out? Allow restricted settings", 13, R.color.accent, true);
        restricted.setMinHeight(dp(48));
        restricted.setGravity(Gravity.CENTER_VERTICAL);
        restricted.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + getPackageName()))));
        c.addView(restricted);
        TextView note = text("Banking and other secure apps may refuse to open while this is on. Turn it off when you are done: the Pairboard switch at the top does that for you.",
                13, R.color.text_muted, false);
        note.setPadding(0, dp(8), 0, 0);
        c.addView(note);
        return c;
    }

    private Row row(String title) {
        Row r = new Row();
        r.view = new LinearLayout(this);
        r.view.setOrientation(LinearLayout.HORIZONTAL);
        r.view.setGravity(Gravity.CENTER_VERTICAL);
        r.view.setPadding(0, dp(12), 0, dp(12));
        r.icon = new ImageView(this);
        r.icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(dp(24), dp(24));
        ip.rightMargin = dp(16);
        r.view.addView(r.icon, ip);
        LinearLayout t = new LinearLayout(this);
        t.setOrientation(LinearLayout.VERTICAL);
        t.addView(text(title, 16, R.color.text, true));
        r.status = text("", 14, R.color.text_muted, false);
        t.addView(r.status);
        r.view.addView(t, new LinearLayout.LayoutParams(0, -2, 1f));
        r.action = textButton("");
        r.action.setTextColor(getColor(R.color.accent));
        r.view.addView(r.action, new LinearLayout.LayoutParams(-2, dp(48)));
        return r;
    }

    private View shortcutsCard() {
        LinearLayout c = card("Laptop shortcuts", "While you are typing on the phone.");
        String[][] keys = {
                {"Ctrl|Alt|F12", "Send keys to the phone, or take them back"},
                {"Ctrl|Alt|F11", "Pointer mode: arrows move, Enter taps"},
                {"T", "Back to typing from pointer mode"},
                {"Alt|Space", "Open an app"},
                {"Alt|E", "Emoji"},
                {"Esc", "Back"},
                {"Alt|F4", "Home"},
                {"Alt|Tab", "Recent apps"},
                {"PgDn|PgUp", "Next and previous reel"},
                {"Enter", "Send. Shift+Enter is a new line"},
        };
        for (String[] k : keys) {
            LinearLayout r = new LinearLayout(this);
            r.setOrientation(LinearLayout.HORIZONTAL);
            r.setGravity(Gravity.CENTER_VERTICAL);
            r.setMinimumHeight(dp(40));
            LinearLayout chips = new LinearLayout(this);
            chips.setOrientation(LinearLayout.HORIZONTAL);
            for (String cap : k[0].split("\\|")) chips.addView(chip(cap));
            r.addView(chips, new LinearLayout.LayoutParams(dp(138), -2));
            TextView d = text(k[1], 14, R.color.text, false);
            r.addView(d, new LinearLayout.LayoutParams(0, -2, 1f));
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, -2);
            rp.topMargin = dp(6);
            c.addView(r, rp);
        }
        return c;
    }

    // ---- live state ---------------------------------------------------------------------------

    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        refresh();
    }

    private void refresh() {
        boolean on0 = Hub.enabled(this);
        if (power.isChecked() != on0) power.setChecked(on0);
        boolean up = on0 && Hub.connected;
        String mode = Hub.mode;
        pill.setBackgroundResource(!on0 ? R.drawable.pill_off : up ? R.drawable.pill_ok : R.drawable.pill_warn);
        pillDot.setBackgroundResource(!on0 ? R.drawable.dot_off : up ? R.drawable.dot_ok : R.drawable.dot_warn);
        pillText.setTextColor(getColor(!on0 ? R.color.text_muted : up ? R.color.ok : R.color.warn));
        pillText.setText(!on0 ? "Off. Accessibility released"
                : !up ? "Waiting for laptop"
                : mode.equals("pointer") ? "Connected, pointer mode"
                : mode.equals("phone") ? "Connected, typing from laptop" : "Connected");

        List<String[]> ips = ips();
        String primary = ips.isEmpty() ? "no network" : ips.get(0)[0];
        addrMain.setText(primary);
        addrPort.setText(ips.isEmpty() ? "" : ":" + Server.PORT);
        addrCopy = ips.isEmpty() ? "" : primary + ":" + Server.PORT;
        StringBuilder extra = new StringBuilder();
        for (int i = 1; i < ips.size(); i++) extra.append(i > 1 ? ", " : "Also: ").append(ips.get(i)[0]).append(" (").append(ips.get(i)[1]).append(")");
        addrExtra.setText(extra);
        addrExtra.setVisibility(extra.length() == 0 ? View.GONE : View.VISIBLE);

        String secret = PairboardIme.secret(this);
        keyRow.removeAllViews();
        for (int i = 0; i < 4; i++) {
            TextView k = new TextView(this);
            k.setText(secret.substring(i * 4, i * 4 + 4));
            k.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            k.setTextSize(18);
            k.setTextColor(getColor(R.color.text));
            k.setGravity(Gravity.CENTER);
            k.setBackgroundResource(R.drawable.keycap);
            k.setPadding(0, 0, 0, dp(4));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(56), 1f);
            lp.leftMargin = i == 0 ? 0 : dp(6);
            keyRow.addView(k, lp);
        }
        keyRow.setContentDescription("Secret " + secret.replaceAll("(.)", "$1 ").trim());

        boolean on = controlsOn();
        setRow(ctl, on, on ? "On: typing, Back, Home, swipes, pointer, Send" : "Off. Needed for typing, Back, Home, swipes, pointer and Send",
                on ? "Turn off" : "Turn on");
        restricted.setVisibility(on ? View.GONE : View.VISIBLE);
    }

    private void setRow(Row r, boolean done, String status, String action) {
        r.icon.setImageResource(done ? R.drawable.ic_check_circle : R.drawable.ic_circle);
        r.icon.setImageTintList(ColorStateList.valueOf(getColor(done ? R.color.ok : R.color.text_muted)));
        r.status.setText(status);
        r.action.setText(action);
    }

    private boolean controlsOn() {
        String e = Settings.Secure.getString(getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        return e != null && e.contains(getPackageName() + "/");
    }

    /** Usable IPv4 addresses as {address, interface}, Wi-Fi and hotspot interfaces first. */
    private static List<String[]> ips() {
        List<String[]> wifi = new ArrayList<>(), other = new ArrayList<>();
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                String n = ni.getName();
                boolean w = n.startsWith("wlan") || n.startsWith("swlan") || n.startsWith("ap") || n.startsWith("softap");
                for (InetAddress a : Collections.list(ni.getInetAddresses()))
                    if (a instanceof Inet4Address && !a.isLoopbackAddress()) (w ? wifi : other).add(new String[]{a.getHostAddress(), n});
            }
        } catch (Exception ignored) {}
        wifi.addAll(other);
        return wifi;
    }

    // ---- small view helpers -------------------------------------------------------------------

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private TextView text(String s, float sp, int color, boolean medium) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(getColor(color));
        if (medium) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private TextView chip(String cap) {
        TextView t = new TextView(this);
        t.setText(cap);
        t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        t.setTextSize(12);
        t.setTextColor(getColor(R.color.text));
        t.setGravity(Gravity.CENTER);
        t.setBackgroundResource(R.drawable.keycap_s);
        t.setPadding(dp(8), dp(3), dp(8), dp(5));
        t.setMinWidth(dp(30));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.rightMargin = dp(4);
        t.setLayoutParams(lp);
        return t;
    }

    private View divider() {
        View v = new View(this);
        v.setBackgroundColor(getColor(R.color.line));
        v.setLayoutParams(new LinearLayout.LayoutParams(-1, Math.max(1, dp(1))));
        return v;
    }

    private Button primaryButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(16);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(getColor(R.color.on_accent));
        b.setBackgroundResource(R.drawable.btn_primary);
        b.setStateListAnimator(null);
        return b;
    }

    private Button textButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(14);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextColor(getColor(R.color.text_muted));
        b.setBackgroundResource(R.drawable.btn_text);
        b.setStateListAnimator(null);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setPadding(dp(12), 0, dp(12), 0);
        return b;
    }

    private ImageButton iconButton(int res, String desc) {
        ImageButton b = new ImageButton(this);
        b.setImageResource(res);
        b.setImageTintList(ColorStateList.valueOf(getColor(R.color.text_muted)));
        b.setBackgroundResource(R.drawable.btn_text);
        b.setContentDescription(desc);
        return b;
    }

    private void copyText(String label, String value) {
        ((ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText(label, value));
    }
}
