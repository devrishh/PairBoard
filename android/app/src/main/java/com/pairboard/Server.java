package com.pairboard;

import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.ServerSocket;
import java.net.Socket;
import java.security.SecureRandom;

/** Accepts one laptop at a time, does the Pairboard handshake, delivers decrypted messages. */
public final class Server {
    public interface Listener {
        void onMessage(String msg);   // called on the server thread
        void onState(boolean connected);
    }
    public interface SecretSource { String get(); }

    public static final int PORT = 47800;
    private final Listener listener;
    private final SecretSource secret;
    /** Biggest accepted frame: a 32 KB file chunk or 50,000 characters of clipboard text, base64 or UTF-8 encoded, plus overhead. */
    private static final int MAX_FRAME = 256 * 1024;
    private volatile ServerSocket ss;
    private volatile Socket current;
    private volatile Conn active;

    /** One handshaken connection; send() is serialized so GCM counters stay in order. */
    private static final class Conn {
        final OutputStream out; final Proto.Session se;
        Conn(OutputStream out, Proto.Session se) { this.out = out; this.se = se; }
        synchronized void send(String m) throws Exception {
            byte[] b = se.seal(m);
            out.write(new byte[]{(byte) (b.length >> 24), (byte) (b.length >> 16), (byte) (b.length >> 8), (byte) b.length});
            out.write(b);
            out.flush();
        }
    }

    public Server(SecretSource secret, Listener l) { this.secret = secret; this.listener = l; }

    public void start() {
        new Thread(this::run, "pairboard-server").start();
    }

    public void stop() {
        try { if (ss != null) ss.close(); } catch (IOException ignored) {}
        try { if (current != null) current.close(); } catch (IOException ignored) {}
    }

    /** Sends to the connected laptop; false if none. Call off the main thread. */
    public boolean send(String m) {
        Conn c = active;
        if (c == null) return false;
        try { c.send(m); return true; } catch (Exception e) { return false; }
    }

    private static byte[] readN(InputStream in, int n) throws IOException {
        byte[] b = new byte[n]; int off = 0;
        while (off < n) { int r = in.read(b, off, n - off); if (r < 0) throw new EOFException(); off += r; }
        return b;
    }

    private void run() {
        try {
            ss = new ServerSocket(PORT);
            ss.setReuseAddress(true);
        } catch (IOException e) { return; }
        while (!ss.isClosed()) {
            try {
                Socket s = ss.accept();
                android.util.Log.w("Pairboard", "accepted " + s.getRemoteSocketAddress() + (current != null ? " (replacing the current connection)" : ""));
                if (current != null) try { current.close(); } catch (IOException ignored) {}
                current = s;
                new Thread(() -> serve(s), "pairboard-conn").start();
            } catch (IOException e) { return; }
        }
    }

    private void serve(Socket s) {
        boolean up = false;
        Conn conn = null;
        try {
            s.setTcpNoDelay(true);
            s.setSoTimeout(3000);
            byte[] pn = new byte[16]; new SecureRandom().nextBytes(pn);
            OutputStream out = s.getOutputStream(); out.write(pn); out.flush();
            InputStream in = s.getInputStream();
            Proto.Session se = new Proto.Session(secret.get(), pn, readN(in, 16), false);
            conn = new Conn(out, se);
            boolean first = true;
            while (true) {
                byte[] len = readN(in, 4);
                int n = ((len[0] & 255) << 24) | ((len[1] & 255) << 16) | ((len[2] & 255) << 8) | (len[3] & 255);
                if (n < 16 || n > MAX_FRAME) return;
                String m = se.open(readN(in, n));
                if (first) {                       // first frame must be hello
                    if (!m.equals("H")) return;
                    first = false; up = true; active = conn; s.setSoTimeout(20000);
                    listener.onState(true);
                }
                if (m.equals("H") || m.equals("P")) conn.send("OK");
                else listener.onMessage(m);
            }
        } catch (Exception e) {
            android.util.Log.w("Pairboard", "connection closed: " + e);   // bad secret, timeout, or disconnect: drop the connection
        } finally {
            try { s.close(); } catch (IOException ignored) {}
            if (up && current == s) { current = null; active = null; listener.onState(false); }
        }
    }
}
