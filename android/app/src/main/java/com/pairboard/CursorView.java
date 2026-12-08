package com.pairboard;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** A real mouse arrow: black body, white outline, soft shadow; a ring pulses at the tip when the laptop clicks. */
final class CursorView extends View {
    /** Distance from the view's top-left corner to the arrow tip (the click point), in dp. */
    static final int TIP_DP = 10;
    static final int W_DP = 34, H_DP = 42;

    private final float d;
    private final Path arrow = new Path();
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), edge = new Paint(Paint.ANTI_ALIAS_FLAG), ring = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float pulse = -1;       // 0..1 while a click ring is animating, -1 when idle

    CursorView(Context c) {
        super(c);
        d = c.getResources().getDisplayMetrics().density;
        setLayerType(LAYER_TYPE_SOFTWARE, null);               // needed for the shadow
        fill.setColor(0xFF0B0B0B);
        edge.setColor(0xFFFFFFFF);
        edge.setStyle(Paint.Style.STROKE);
        edge.setStrokeWidth(1.3f * d);
        edge.setStrokeJoin(Paint.Join.ROUND);
        edge.setShadowLayer(2.2f * d, 0, 1f * d, 0x66000000);
        ring.setStyle(Paint.Style.STROKE);
        ring.setStrokeWidth(2f * d);
        // Classic arrow outline in a 12 x 20 box, tip at the origin.
        float[] p = {0, 0, 0, 17, 4.2f, 13.2f, 6.9f, 19.6f, 9.6f, 18.5f, 6.9f, 12.2f, 12, 12.2f};
        arrow.moveTo(p[0], p[1]);
        for (int i = 2; i < p.length; i += 2) arrow.lineTo(p[i], p[i + 1]);
        arrow.close();
        android.graphics.Matrix m = new android.graphics.Matrix();
        m.setScale(0.9f * d, 0.9f * d);
        m.postTranslate(TIP_DP * d, TIP_DP * d);
        arrow.transform(m);
    }

    void click() {
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(320);
        a.addUpdateListener(v -> { pulse = (float) v.getAnimatedValue(); invalidate(); });
        a.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(android.animation.Animator x) { pulse = -1; invalidate(); }
        });
        a.start();
    }

    @Override protected void onDraw(Canvas c) {
        if (pulse >= 0) {
            ring.setColor(((int) (0xAA * (1 - pulse)) << 24) | 0x000000);
            c.drawCircle(TIP_DP * d, TIP_DP * d, (3 + 9 * pulse) * d, ring);
        }
        c.drawPath(arrow, edge);
        c.drawPath(arrow, fill);
    }
}
