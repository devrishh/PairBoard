package com.pairboard;

import android.content.Context;
import android.widget.Toast;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.os.Handler;
import android.os.Looper;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Owns the single TCP server and routes each laptop message to the keyboard or the accessibility service. */
public final class Hub {
    static volatile PairboardIme ime;
    static volatile PairboardAccess access;
    static volatile boolean connected;
    static volatile Context appContext;
    static volatile boolean photoWanted;     // the laptop asked for photos but access is missing: ask again next time the app opens
    static volatile String mode = "laptop";   // what the laptop is doing with its keys: laptop | phone | pointer
    private static Server server;
    private static final Handler main = new Handler(Looper.getMainLooper());

    private static final java.util.concurrent.ExecutorService out = java.util.concurrent.Executors.newSingleThreadExecutor();

    private Hub() {}

    /** Sends right now on the calling thread (a background one). False when no laptop is connected or the link broke. */
    static boolean sendNow(String m) {
        final Server s = server;
        return s != null && connected && s.send(m);
    }

    /** Sends one message to the laptop, in order with every other message sent this way. Dropped when no laptop is connected. */
    static void sendToLaptop(String m) {
        final Server s = server;
        if (s != null && connected) out.execute(() -> s.send(m));
    }

    static boolean enabled(Context c) {
        return c.getSharedPreferences("pairboard", Context.MODE_PRIVATE).getBoolean("enabled", true);
    }

    /** Master switch: off closes the server and drops the laptop; on starts listening again if a service is alive. */
    static synchronized void setEnabled(Context c, boolean on) {
        c.getSharedPreferences("pairboard", Context.MODE_PRIVATE).edit().putBoolean("enabled", on).apply();
        if (on) {
            if (ime != null || access != null) ensure(c);
        } else {
            if (server != null) { server.stop(); server = null; }
            FileReceiver.abort(c);
            Clip.unwatch();
            connected = false;
            mode = "laptop";
            main.post(() -> {      // kill switch: leave nothing running, keyboard back to the user's own
                if (ime != null) { ime.showStatus(); ime.switchBack(); }
                if (access != null) { access.pointerHide(); access.disableSelf(); }
            });
        }
    }

    static synchronized void ensure(Context c) {
        if (server != null || !enabled(c)) return;
        final Context app = c.getApplicationContext();
        appContext = app;
        server = new Server(() -> PairboardIme.secret(app), new Server.Listener() {
            @Override public void onMessage(String m) { main.post(() -> route(app, m)); }
            @Override public void onState(boolean up) {
                connected = up;
                final boolean wasActive = !mode.equals("laptop");
                if (!up) FileReceiver.abort(app);
                if (!up) mode = "laptop";
                main.post(() -> {
                    announce();
                    if (ime != null) { ime.showStatus(); if (!up && wasActive) ime.switchBack(); }
                    if (!up && access != null) access.pointerHide();
                });
            }
        });
        server.start();
        Clip.watch(app);
    }

    static synchronized void release() {
        if (ime == null && access == null && server != null) { server.stop(); server = null; }
    }

    private static void route(Context app, String m) {
        if (m.isEmpty()) return;
        switch (m.charAt(0)) {
            case 'T': case 'K': case 'C':      // the Pairboard keyboard when it is in use, otherwise type through Controls
                if (ime != null && ime.inputActive()) ime.apply(m); else if (access != null) access.type(m);
                break;
            case 'L': listApps(app); break;
            case 'F': if (!mode.equals("laptop")) FileReceiver.feed(app, m); break;
            case 'R': {
                if (mode.equals("laptop")) break;
                if (m.startsWith("RL")) {
                    if (!PhotoList.allowed(app)) { photoWanted = true; Toast.makeText(app, "Allow photo access in the Pairboard app", Toast.LENGTH_LONG).show(); }
                    new Thread(() -> sendNow(PhotoList.list(app))).start();
                }
                else if (m.startsWith("RG")) {
                    try { final long id = Long.parseLong(m.substring(2).trim()); new Thread(() -> PhotoList.stream(app, id)).start(); }
                    catch (NumberFormatException ignored) {}
                }
                break;
            }
            case 'Y': if (!mode.equals("laptop")) Clip.set(app, m.substring(1)); break;
            case 'M': {
                String was = mode;
                mode = m.substring(1);
                if (!was.equals(mode)) announce();
                if (ime != null) {
                    ime.showStatus();
                    if (!was.equals("laptop") && mode.equals("laptop")) ime.switchBack();   // laptop took its keys back
                }
                if (was.equals("laptop") && !mode.equals("laptop")) wake(app);
                break;
            }
            default: if (access != null) access.handle(m); break;   // G..., P..., A...
        }
    }

    /** Tells the person at the phone what changed, in a pill at the top of the screen. */
    static void announce() {
        if (access == null) return;
        if (!connected) access.flash("Laptop disconnected", 0xFF8E8E93);
        else if (mode.equals("phone")) access.flash("Typing from laptop", 0xFFFF9F0A);
        else if (mode.equals("pointer")) access.flash("Pointer mode", 0xFF0A84FF);
        else access.flash("Laptop connected", 0xFF34C759);
    }

    /** Turns the screen on (does not unlock) when the laptop starts driving the phone. */
    @SuppressWarnings("deprecation")
    static void wake(Context c) {
        android.os.PowerManager pm = (android.os.PowerManager) c.getSystemService(Context.POWER_SERVICE);
        android.os.PowerManager.WakeLock wl = pm.newWakeLock(android.os.PowerManager.SCREEN_BRIGHT_WAKE_LOCK
                | android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP, "pairboard:wake");
        wl.acquire(3000);
    }

    private static void listApps(Context app) {
        PackageManager pm = app.getPackageManager();
        Intent q = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> l = pm.queryIntentActivities(q, 0);
        StringBuilder sb = new StringBuilder("L");
        Set<String> seen = new HashSet<>();
        for (ResolveInfo ri : l) {
            String pkg = ri.activityInfo.packageName;
            if (pkg.equals(app.getPackageName()) || !seen.add(pkg)) continue;
            String label = String.valueOf(ri.loadLabel(pm)).replace('\t', ' ').replace('\n', ' ');
            if (sb.length() + label.length() + pkg.length() + 2 > 60000) break;
            sb.append(label).append('\t').append(pkg).append('\n');
        }
        final String reply = sb.toString();
        final Server s = server;
        if (s != null) new Thread(() -> s.send(reply)).start();   // network off the main thread
    }
}
