package com.pairboard;

import android.util.Base64;
import java.io.InputStream;

/** Streams a file to the laptop as FB name|size, FC chunks, FE. Call from a background thread. */
final class FileSender {
    static final long MAX = 25L * 1024 * 1024;
    private static final int CHUNK = 32 * 1024;

    private FileSender() {}

    /** Returns false when the file is too big, the laptop is not connected, or the link broke part way. */
    static boolean send(String name, long size, InputStream in) {
        try (InputStream src = in) {
            if (size > MAX) return false;
            if (!Hub.sendNow("FB" + name.replace('|', '_') + "|" + size)) return false;
            byte[] buf = new byte[CHUNK];
            long sent = 0;
            int n;
            while ((n = src.read(buf)) > 0) {
                sent += n;
                if (sent > MAX) return false;
                if (!Hub.sendNow("FC" + Base64.encodeToString(buf, 0, n, Base64.NO_WRAP))) return false;
            }
            return sent == size && Hub.sendNow("FE");
        } catch (Exception e) {
            return false;
        }
    }
}
