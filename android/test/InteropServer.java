import com.pairboard.Proto;
import java.io.*;
import java.net.*;
import java.security.SecureRandom;

/** Desktop stand-in for the phone: args = port secret | --print-key secret */
public class InteropServer {
    static byte[] readN(InputStream in, int n) throws IOException {
        byte[] b = new byte[n]; int off = 0;
        while (off < n) { int r = in.read(b, off, n - off); if (r < 0) throw new EOFException(); off += r; }
        return b;
    }
    static String hex(byte[] b) { StringBuilder s = new StringBuilder(); for (byte x : b) s.append(String.format("%02x", x)); return s.toString(); }

    public static void main(String[] a) throws Exception {
        if (a[0].equals("--print-key")) {
            byte[] pn = new byte[16], ln = new byte[16];
            for (int i = 0; i < 16; i++) { pn[i] = (byte) i; ln[i] = (byte) (16 + i); }
            System.out.println(hex(new Proto.Session(a[1], pn, ln, false).key));
            return;
        }
        int port = Integer.parseInt(a[0]); String secret = a[1];
        ServerSocket ss = new ServerSocket(port, 5, InetAddress.getByName("127.0.0.1"));
        System.out.println("READY"); System.out.flush();
        while (true) {
            try (Socket s = ss.accept()) {
                s.setSoTimeout(30000);
                byte[] pn = new byte[16]; new SecureRandom().nextBytes(pn);
                OutputStream out = s.getOutputStream(); out.write(pn); out.flush();
                InputStream in = s.getInputStream();
                byte[] ln = readN(in, 16);
                Proto.Session se = new Proto.Session(secret, pn, ln, false);
                while (true) {
                    byte[] len = readN(in, 4);
                    int n = ((len[0] & 255) << 24) | ((len[1] & 255) << 16) | ((len[2] & 255) << 8) | (len[3] & 255);
                    String m = se.open(readN(in, n));
                    System.out.println("MSG " + m); System.out.flush();
                    if (m.equals("H") || m.equals("P") || m.equals("L")) {
                        byte[] f = se.seal(m.equals("L") ? "Lbeta\tcom.beta\nAlpha\tcom.alpha" : "OK");
                        out.write(new byte[]{(byte) (f.length >> 24), (byte) (f.length >> 16), (byte) (f.length >> 8), (byte) f.length});
                        out.write(f); out.flush();
                    }
                }
            } catch (Exception e) { System.out.println("CLOSED " + e.getClass().getSimpleName()); System.out.flush(); }
        }
    }
}
