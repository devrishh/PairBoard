package com.pairboard;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.PersistableBundle;

/** Clipboard text shared with the laptop. `last` is the text most recently received or sent, so it is never echoed back. */
final class Clip {
    static final int MAX = 50_000;
    static volatile String last;

    private static ClipboardManager watched;
    private static final ClipboardManager.OnPrimaryClipChangedListener listener = () -> {
        if (Hub.mode.equals("laptop") || !Hub.connected || watched == null) return;
        String t = outgoing(Hub.appContext);
        if (t != null) Hub.sendToLaptop("Y" + t);
    };

    private Clip() {}

    /** Sends the phone's copies to the laptop while the laptop is driving. Reads are allowed while a Pairboard service is active. */
    static synchronized void watch(Context app) {
        if (watched != null) return;
        watched = (ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE);
        watched.addPrimaryClipChangedListener(listener);
    }

    static synchronized void unwatch() {
        if (watched != null) watched.removePrimaryClipChangedListener(listener);
        watched = null;
    }

    static void set(Context c, String text) {
        if (text.isEmpty() || text.length() > MAX) return;
        last = text;
        ClipData d = ClipData.newPlainText("Pairboard", text);
        PersistableBundle extras = new PersistableBundle();
        extras.putBoolean("android.content.extra.IS_SENSITIVE", true);      // hides the clipboard preview on Android 13+
        d.getDescription().setExtras(extras);
        ((ClipboardManager) c.getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(d);
    }

    /** The new clipboard text worth sending to the laptop, or null. */
    static String outgoing(Context c) {
        ClipData d = ((ClipboardManager) c.getSystemService(Context.CLIPBOARD_SERVICE)).getPrimaryClip();
        if (d == null || d.getItemCount() == 0) return null;
        CharSequence t = d.getItemAt(0).coerceToText(c);
        if (t == null) return null;
        String s = t.toString();
        if (s.isEmpty() || s.length() > MAX || s.equals(last)) return null;
        last = s;
        return s;
    }
}
