package com.pairboard;

import android.app.Activity;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.widget.Toast;
import java.util.ArrayList;

/** "Send to laptop" in Android's Share sheet: shared text goes to the laptop clipboard, shared files are streamed over. */
public class ShareActivity extends Activity {
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        final Intent in = getIntent();
        final Context app = getApplicationContext();
        finish();      // nothing to show: the work continues in the background
        if (Hub.mode.equals("laptop") || !Hub.connected) {
            toast(app, Hub.connected ? "Laptop is not in phone mode. Press Shift+Tab on the laptop first." : "Laptop not connected");
            return;
        }
        new Thread(() -> {
            ArrayList<Uri> uris = new ArrayList<>();
            if (Intent.ACTION_SEND_MULTIPLE.equals(in.getAction())) {
                ArrayList<Uri> l = in.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
                if (l != null) uris.addAll(l);
            } else {
                Uri u = in.getParcelableExtra(Intent.EXTRA_STREAM);
                if (u != null) uris.add(u);
            }
            CharSequence text = in.getCharSequenceExtra(Intent.EXTRA_TEXT);
            boolean ok = true;
            int sent = 0;
            if (uris.isEmpty() && text != null && text.length() > 0 && text.length() <= Clip.MAX) {
                Clip.last = text.toString();
                ok = Hub.sendNow("Y" + text);
                sent = ok ? 1 : 0;
            }
            for (Uri u : uris) {
                if (!sendFile(app, u)) { ok = false; break; }
                sent++;
            }
            toast(app, ok && sent > 0 ? "Sent to laptop" : "Could not send to laptop");
        }).start();
    }

    private static boolean sendFile(Context c, Uri u) {
        try {
            ContentResolver cr = c.getContentResolver();
            String name = "shared-file";
            long size = -1;
            try (Cursor q = cr.query(u, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
                if (q != null && q.moveToFirst()) {
                    if (!q.isNull(0)) name = q.getString(0);
                    if (!q.isNull(1)) size = q.getLong(1);
                }
            }
            if (size < 0) {
                try (android.content.res.AssetFileDescriptor fd = cr.openAssetFileDescriptor(u, "r")) { size = fd == null ? -1 : fd.getLength(); }
            }
            return size >= 0 && FileSender.send(name, size, cr.openInputStream(u));
        } catch (Exception e) {
            return false;
        }
    }

    private static void toast(Context c, String s) {
        new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, s, Toast.LENGTH_LONG).show());
    }
}
