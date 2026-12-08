package com.pairboard;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.MimeTypeMap;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Receives one file from the laptop (FB name|size, FC chunks, FE) into Pictures/Pairboard or Download/Pairboard. */
final class FileReceiver {
    static final long MAX = 25L * 1024 * 1024;
    private static final ExecutorService io = Executors.newSingleThreadExecutor();
    private static final Handler ui = new Handler(Looper.getMainLooper());
    private static OutputStream os;
    private static Uri uri;          // MediaStore entry (Android 10+)
    private static File file;        // plain file (Android 9)
    private static String name;
    private static long expected, got;

    private FileReceiver() {}

    static void feed(Context c, String m) {
        final Context app = c.getApplicationContext();
        io.execute(() -> handle(app, m));
    }

    /** Link dropped or kill switch used: remove the half-received file. */
    static void abort(Context c) {
        final Context app = c.getApplicationContext();
        io.execute(() -> drop(app));
    }

    private static void handle(Context c, String m) {
        try {
            if (m.startsWith("FB")) {
                drop(c);
                begin(c, m.substring(2));
            } else if (os == null) {
                return;
            } else if (m.startsWith("FC")) {
                byte[] b = Base64.decode(m.substring(2), Base64.NO_WRAP);
                got += b.length;
                if (got > expected || got > MAX) { drop(c); return; }
                os.write(b);
            } else if (m.startsWith("FE")) {
                finish(c);
            }
        } catch (Exception e) {
            drop(c);
        }
    }

    private static String cleanName(String raw) {
        String n = raw.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_").trim();
        return n.isEmpty() ? "file" : n;
    }

    private static String mimeOf(String n) {
        int dot = n.lastIndexOf('.');
        String ext = dot < 0 ? "" : n.substring(dot + 1).toLowerCase();
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        return mime == null ? "application/octet-stream" : mime;
    }

    private static void begin(Context c, String body) throws Exception {
        int bar = body.lastIndexOf('|');
        if (bar < 0) return;
        expected = Long.parseLong(body.substring(bar + 1).trim());
        if (expected < 0 || expected > MAX) { expected = 0; return; }
        name = cleanName(body.substring(0, bar));
        got = 0;
        String mime = mimeOf(name);
        boolean image = mime.startsWith("image/");
        if (Build.VERSION.SDK_INT >= 29) {
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
            v.put(MediaStore.MediaColumns.MIME_TYPE, mime);
            v.put(MediaStore.MediaColumns.RELATIVE_PATH, image ? "Pictures/Pairboard" : "Download/Pairboard");
            v.put(MediaStore.MediaColumns.IS_PENDING, 1);
            Uri collection = image ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI : MediaStore.Downloads.EXTERNAL_CONTENT_URI;
            uri = c.getContentResolver().insert(collection, v);
            if (uri == null) return;
            os = c.getContentResolver().openOutputStream(uri);
        } else {
            File dir = c.getExternalFilesDir("Pairboard");     // Android 9: the app's own folder, no permission needed
            if (dir == null) return;
            dir.mkdirs();
            file = new File(dir, name);
            os = new FileOutputStream(file);
        }
    }

    private static void finish(Context c) throws Exception {
        long okSize = got;
        os.close();
        os = null;
        if (okSize != expected) { dropFiles(c); return; }
        if (uri != null) {
            ContentValues v = new ContentValues();
            v.put(MediaStore.MediaColumns.IS_PENDING, 0);
            c.getContentResolver().update(uri, v, null, null);
        }
        final String shown = name;
        uri = null; file = null;
        ui.post(() -> Toast.makeText(c, "Received " + shown, Toast.LENGTH_SHORT).show());
    }

    private static void drop(Context c) {
        try { if (os != null) os.close(); } catch (Exception ignored) {}
        os = null;
        dropFiles(c);
    }

    private static void dropFiles(Context c) {
        try {
            if (uri != null) c.getContentResolver().delete(uri, null, null);
            if (file != null) file.delete();
        } catch (Exception ignored) {}
        uri = null; file = null; expected = got = 0;
    }
}
