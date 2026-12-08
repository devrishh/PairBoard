package com.pairboard;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.view.Choreographer;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

/** Does what a mouse and nav bar would: back/home/recents, swipes, taps, a pointer dot, open apps, press Send. */
public class PairboardAccess extends AccessibilityService {
    private static final String[] MAIL_APPS = {"com.google.android.gm", "com.microsoft.office.outlook", "com.android.email",
            "com.samsung.android.email.provider", "ch.protonmail.android", "com.yahoo.mobile.client.android.mail"};
    private final Handler h = new Handler(Looper.getMainLooper());
    private WindowManager wm;
    private FrameLayout overlay;       // full-screen, touch-through; holds the cursor
    private CursorView dot;
    private float sx, sy, ox, oy;      // drawn position (eased) and the overlay's own offset from the real screen origin
    private boolean animating;
    private Typist typist;
    private StatusChip chip;
    private float px, py, density = 1f;     // px, py: where a tap lands, in real screen pixels

    @Override protected void onServiceConnected() {
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        density = getResources().getDisplayMetrics().density;
        typist = new Typist(this);
        chip = new StatusChip(this, wm);
        Hub.access = this;
        Hub.ensure(this);
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent e) {
        if (typist != null && e.getEventType() == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED && !getPackageName().contentEquals(String.valueOf(e.getPackageName())))
            typist.screenChanged();
    }
    @Override public void onInterrupt() {}

    @Override public boolean onUnbind(Intent i) { shutdown(); return super.onUnbind(i); }
    @Override public void onDestroy() { shutdown(); super.onDestroy(); }

    private void shutdown() {
        pointerHide();
        if (chip != null) chip.remove();
        if (Hub.access == this) Hub.access = null;
        Hub.release();
    }

    /** Real screen size, including the area under the navigation bar and cutout (getResources().getDisplayMetrics() leaves it out,
     *  which made the pointer sit high and stopped it reaching the bottom edge). */
    private DisplayMetrics dm() {
        DisplayMetrics d = new DisplayMetrics();
        d.setTo(getResources().getDisplayMetrics());
        android.graphics.Rect b = wm != null ? wm.getMaximumWindowMetrics().getBounds() : null;
        if (b != null && b.width() > 0) { d.widthPixels = b.width(); d.heightPixels = b.height(); }
        return d;
    }

    void handle(String m) {
        switch (m) {
            case "GBACK": performGlobalAction(GLOBAL_ACTION_BACK); return;
            case "GHOME": performGlobalAction(GLOBAL_ACTION_HOME); return;
            case "GRECENTS": performGlobalAction(GLOBAL_ACTION_RECENTS); return;
            case "GNOTIF": performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS); return;
            case "GQS": performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS); return;
            case "GSHOT": performGlobalAction(GLOBAL_ACTION_TAKE_SCREENSHOT); return;
            case "GLOCK": performGlobalAction(GLOBAL_ACTION_LOCK_SCREEN); return;
            case "GPOWER": performGlobalAction(GLOBAL_ACTION_POWER_DIALOG); return;
            case "GVOLUP": volume(AudioManager.ADJUST_RAISE); return;
            case "GVOLDOWN": volume(AudioManager.ADJUST_LOWER); return;
            case "GANSWER": clickLabel(getRootInActiveWindow(), new int[]{0}, "answer", "accept"); return;
            case "GDECLINE": clickLabel(getRootInActiveWindow(), new int[]{0}, "decline", "reject"); return;
            case "GSWIPE_UP": swipe(0.5f, 0.75f, 0.5f, 0.25f); return;
            case "GSWIPE_DOWN": swipe(0.5f, 0.25f, 0.5f, 0.75f); return;
            case "GSWIPE_LEFT": swipe(0.8f, 0.5f, 0.2f, 0.5f); return;
            case "GSWIPE_RIGHT": swipe(0.2f, 0.5f, 0.8f, 0.5f); return;
            case "GFOCUS": typist.focus(); return;        // typing on: put the cursor in the screen's text box
            case "GPTR_SHOW": pointerShow(); return;
            case "GPTR_HIDE": pointerHide(); return;
            case "GTAP": press(50); return;
            case "GLONG": press(700); return;
            case "GDOUBLE": press(50); h.postDelayed(() -> press(50), 120); return;
            default: break;
        }
        if (m.startsWith("GSCROLL")) { try { scroll(Integer.parseInt(m.substring(7))); } catch (NumberFormatException ignored) {} }
        else if (m.charAt(0) == 'P') movePointer(m.substring(1));
        else if (m.charAt(0) == 'A') launch(m.substring(1));
    }

    private void gesture(Path p, long dur) {
        dispatchGesture(new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, dur)).build(), null, null);
    }

    /** Wheel scrolling: moves the content by about SCROLL_PER_NOTCH of the screen height per notch, under the pointer.
     *  A short quick drag, then a slow tail so the page stops where it was dragged instead of flinging on. */
    private static final float SCROLL_PER_NOTCH = 0.075f;

    private void scroll(int notches) {
        if (notches == 0) return;
        DisplayMetrics d = dm();
        float dist = Math.min(4, Math.abs(notches)) * SCROLL_PER_NOTCH * d.heightPixels * (notches > 0 ? 1 : -1);   // + = finger moves down
        float x = Math.max(0.06f * d.widthPixels, Math.min(0.94f * d.widthPixels, overlay != null ? px : d.widthPixels / 2f));
        float mid = overlay != null ? py : d.heightPixels / 2f;
        float y1 = Math.max(0.12f * d.heightPixels, Math.min(0.88f * d.heightPixels, mid - dist / 2f));
        float y2 = y1 + dist;
        if (y2 < 0.08f * d.heightPixels || y2 > 0.92f * d.heightPixels) { y2 = Math.max(0.08f * d.heightPixels, Math.min(0.92f * d.heightPixels, y2)); }
        float tail = 6f * density * Math.signum(dist);
        Path a = new Path();
        a.moveTo(x, y1);
        a.lineTo(x, y2);
        GestureDescription.StrokeDescription fast = new GestureDescription.StrokeDescription(a, 0, 110, true);
        Path b = new Path();
        b.moveTo(x, y2);
        b.lineTo(x, y2 + tail);
        final GestureDescription.StrokeDescription slow = fast.continueStroke(b, 0, 160, false);
        dispatchGesture(new GestureDescription.Builder().addStroke(fast).build(), new GestureResultCallback() {
            @Override public void onCompleted(GestureDescription g) { dispatchGesture(new GestureDescription.Builder().addStroke(slow).build(), null, null); }
        }, null);
    }

    private void swipe(float x1, float y1, float x2, float y2) {
        DisplayMetrics d = dm();
        Path p = new Path();
        p.moveTo(x1 * d.widthPixels, y1 * d.heightPixels);
        p.lineTo(x2 * d.widthPixels, y2 * d.heightPixels);
        gesture(p, 180);
    }

    private void press(long ms) {
        if (overlay == null) return;      // taps only make sense with the pointer visible
        typist.invalidate();              // a tap may send or clear a message: the text we remember is no longer the field's
        Path p = new Path();
        p.moveTo(px, py);
        gesture(p, ms);
        dot.click();
    }

    void pointerShow() {
        if (overlay != null || wm == null) return;
        DisplayMetrics d = dm();
        px = d.widthPixels / 2f; py = d.heightPixels / 2f;
        sx = px; sy = py;
        overlay = new FrameLayout(this);
        overlay.setKeepScreenOn(true);      // the pointer exists exactly while phone mode is on: the screen must not sleep
        dot = new CursorView(this);
        overlay.addView(dot, new FrameLayout.LayoutParams((int) (CursorView.W_DP * density), (int) (CursorView.H_DP * density)));
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(-1, -1, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.LEFT;
        lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        // The window may start a little below or beside the real screen corner (status bar, cutout). Measure that once it is laid out
        // and every time it changes, so the arrow tip is drawn exactly where a tap will land.
        overlay.addOnLayoutChangeListener((v, l, t, r, bt, ol, ot, or, ob) -> calibrate());
        try { wm.addView(overlay, lp); } catch (RuntimeException e) { overlay = null; dot = null; return; }   // service not fully bound yet
        overlay.post(this::calibrate);
    }

    private void calibrate() {
        if (overlay == null) return;
        int[] loc = new int[2];
        overlay.getLocationOnScreen(loc);
        ox = loc[0]; oy = loc[1];
        DisplayMetrics d = dm();
        px = Math.max(0, Math.min(d.widthPixels - 1, px));
        py = Math.max(0, Math.min(d.heightPixels - 1, py));
        sx = px; sy = py;
        render();
    }

    private void render() {
        if (dot == null) return;
        dot.setTranslationX(sx - ox - CursorView.TIP_DP * density);
        dot.setTranslationY(sy - oy - CursorView.TIP_DP * density);
    }

    private final Choreographer.FrameCallback frame = new Choreographer.FrameCallback() {
        private long last;
        @Override public void doFrame(long ns) {
            if (overlay == null) { animating = false; last = 0; return; }
            float dt = last == 0 ? 16f : Math.min(50f, (ns - last) / 1e6f);
            last = ns;
            float a = 1f - (float) Math.exp(-dt / 28f);          // glide: smooths bursty network moves without adding noticeable lag
            sx += (px - sx) * a; sy += (py - sy) * a;
            if (Math.abs(px - sx) < 0.4f && Math.abs(py - sy) < 0.4f) { sx = px; sy = py; animating = false; last = 0; render(); return; }
            render();
            Choreographer.getInstance().postFrameCallback(this);
        }
    };

    void pointerHide() {
        if (overlay != null && wm != null) { try { wm.removeView(overlay); } catch (RuntimeException ignored) {} }
        overlay = null; dot = null; animating = false;
    }

    private void movePointer(String arg) {
        if (overlay == null) return;
        try {
            String[] a = arg.split(",");
            DisplayMetrics d = dm();
            px = Math.max(0, Math.min(d.widthPixels - 1, px + Float.parseFloat(a[0]) * density));
            py = Math.max(0, Math.min(d.heightPixels - 1, py + Float.parseFloat(a[1]) * density));
            if (!animating) { animating = true; Choreographer.getInstance().postFrameCallback(frame); }
        } catch (RuntimeException ignored) {}
    }

    /** T/K/C messages typed without the Pairboard keyboard. */
    void type(String m) { typist.handle(m); }

    void flash(String text, int dotColor) { if (chip != null) chip.show(text, dotColor); }

    private void launch(String pkg) {
        Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
        if (i == null) return;
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(i);
    }

    /** Presses the chat app's Send button, if the current screen has one. Mail apps are skipped so Enter never sends an email. */
    boolean clickSend() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        CharSequence pkg = root.getPackageName();
        if (pkg != null) for (String mail : MAIL_APPS) if (mail.contentEquals(pkg)) return false;
        return findSend(root, new int[]{0});
    }

    private static boolean eq(CharSequence c, String... any) {
        if (c == null) return false;
        for (String s : any) if (s.contentEquals(c.toString().trim().toLowerCase())) return true;
        return false;
    }

    private boolean findSend(AccessibilityNodeInfo n, int[] budget) {
        if (n == null || budget[0]++ > 3000) return false;
        String id = n.getViewIdResourceName();
        boolean idMatch = id != null && (id.endsWith("/send") || id.endsWith("/send_button") || id.endsWith("/send_btn"));
        if ((idMatch || eq(n.getText(), "send") || eq(n.getContentDescription(), "send", "send message", "send sms", "send mms"))
                && n.isEnabled() && n.isVisibleToUser() && !n.isEditable()) {
            AccessibilityNodeInfo c = n;
            while (c != null && !c.isClickable()) c = c.getParent();
            if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
        }
        for (int i = 0; i < n.getChildCount(); i++) if (findSend(n.getChild(i), budget)) return true;
        return false;
    }

    private void volume(int direction) {
        ((AudioManager) getSystemService(AUDIO_SERVICE)).adjustVolume(direction, AudioManager.FLAG_SHOW_UI);
    }

    /** Best effort for the call screen: presses the first visible button labelled with one of these words. */
    private boolean clickLabel(AccessibilityNodeInfo n, int[] budget, String... labels) {
        if (n == null || budget[0]++ > 3000) return false;
        if ((eq(n.getText(), labels) || eq(n.getContentDescription(), labels)) && n.isEnabled() && n.isVisibleToUser()) {
            AccessibilityNodeInfo c = n;
            while (c != null && !c.isClickable()) c = c.getParent();
            if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
        }
        for (int i = 0; i < n.getChildCount(); i++) if (clickLabel(n.getChild(i), budget, labels)) return true;
        return false;
    }
}
