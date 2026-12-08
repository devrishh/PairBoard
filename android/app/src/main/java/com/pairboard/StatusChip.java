package com.pairboard;

import android.content.Context;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

/** A small pill that appears at the top of the screen for a couple of seconds when the laptop link or mode changes. */
final class StatusChip {
    private final Context c;
    private final WindowManager wm;
    private final Handler h = new Handler(Looper.getMainLooper());
    private LinearLayout view;
    private final Runnable hide = this::remove;

    StatusChip(Context c, WindowManager wm) { this.c = c; this.wm = wm; }

    void show(String text, int dotColor) {
        float d = c.getResources().getDisplayMetrics().density;
        remove();
        view = new LinearLayout(c);
        view.setOrientation(LinearLayout.HORIZONTAL);
        view.setGravity(Gravity.CENTER_VERTICAL);
        view.setPadding((int) (14 * d), (int) (9 * d), (int) (18 * d), (int) (9 * d));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(0xF2101010);
        bg.setCornerRadius(40 * d);
        bg.setStroke((int) d, 0x33FFFFFF);
        view.setBackground(bg);
        view.setElevation(6 * d);
        View dot = new View(c);
        GradientDrawable dd = new GradientDrawable();
        dd.setShape(GradientDrawable.OVAL);
        dd.setColor(dotColor);
        dot.setBackground(dd);
        view.addView(dot, new LinearLayout.LayoutParams((int) (9 * d), (int) (9 * d)));
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextColor(0xFFFFFFFF);
        t.setTextSize(13.5f);
        t.setPadding((int) (10 * d), 0, 0, 0);
        view.addView(t);
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(-2, -2, WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE, PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
        lp.y = (int) (44 * d);
        view.setAlpha(0f);
        try { wm.addView(view, lp); } catch (RuntimeException e) { view = null; return; }
        view.animate().alpha(1f).setDuration(180).start();
        h.postDelayed(hide, 2600);
    }

    void remove() {
        h.removeCallbacks(hide);
        if (view != null) { try { wm.removeView(view); } catch (RuntimeException ignored) {} view = null; }
    }
}
