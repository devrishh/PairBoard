package com.pairboard;

import android.Manifest;
import android.content.ContentUris;
import android.content.Context;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** The newest photos and screenshots, listed for the laptop (RL) and streamed on request (RG<id>). */
final class PhotoList {
    private static final int LIMIT = 40;

    private PhotoList() {}

    static boolean allowed(Context c) {
        String perm = Build.VERSION.SDK_INT >= 33 ? Manifest.permission.READ_MEDIA_IMAGES : Manifest.permission.READ_EXTERNAL_STORAGE;
        return c.checkSelfPermission(perm) == PackageManager.PERMISSION_GRANTED;
    }

    /** "RL" followed by lines id TAB name TAB size TAB date, newest first. Just "RL" when there is no access. */
    static String list(Context c) {
        StringBuilder sb = new StringBuilder("RL");
        if (!allowed(c)) return sb.toString();
        SimpleDateFormat fmt = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US);
        String[] cols = {MediaStore.Images.Media._ID, MediaStore.Images.Media.DISPLAY_NAME, MediaStore.Images.Media.SIZE, MediaStore.Images.Media.DATE_ADDED};
        try (Cursor q = c.getContentResolver().query(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cols, null, null,
                MediaStore.Images.Media.DATE_ADDED + " DESC")) {
            int rows = 0;
            while (q != null && q.moveToNext() && rows < LIMIT) {
                String name = q.getString(1) == null ? "photo" : q.getString(1).replace('\t', ' ').replace('\n', ' ');
                sb.append(q.getLong(0)).append('\t').append(name).append('\t').append(q.getLong(2)).append('\t')
                        .append(fmt.format(new Date(q.getLong(3) * 1000L))).append('\n');
                rows++;
            }
        } catch (RuntimeException ignored) {}
        return sb.toString();
    }

    /** Streams one photo to the laptop. Call from a background thread. */
    static void stream(Context c, long id) {
        if (!allowed(c)) return;
        Uri uri = ContentUris.withAppendedId(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, id);
        String[] cols = {MediaStore.Images.Media.DISPLAY_NAME, MediaStore.Images.Media.SIZE};
        try (Cursor q = c.getContentResolver().query(uri, cols, null, null, null)) {
            if (q == null || !q.moveToFirst()) return;
            FileSender.send(q.getString(0) == null ? "photo.jpg" : q.getString(0), q.getLong(1), c.getContentResolver().openInputStream(uri));
        } catch (Exception ignored) {}
    }
}
