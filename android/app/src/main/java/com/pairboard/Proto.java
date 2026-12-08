package com.pairboard;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** Pairboard wire protocol. Pure Java (no Android imports) so it runs on desktop tests. */
public final class Proto {
    private static final String ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

    private Proto() {}

    public static String newSecret() {
        byte[] b = new byte[10];
        new SecureRandom().nextBytes(b);
        StringBuilder sb = new StringBuilder();
        long buf = 0; int bits = 0;
        for (byte x : b) {
            buf = (buf << 8) | (x & 0xff); bits += 8;
            while (bits >= 5) { sb.append(ALPHABET.charAt((int) ((buf >> (bits - 5)) & 31))); bits -= 5; }
        }
        return sb.toString();
    }

    public static byte[] parseSecret(String s) {
        s = s.trim().replace(" ", "").replace("-", "").toUpperCase();
        if (s.length() != 16) throw new IllegalArgumentException("secret must be 16 characters");
        byte[] out = new byte[10];
        long buf = 0; int bits = 0, n = 0;
        for (char c : s.toCharArray()) {
            int v = ALPHABET.indexOf(c);
            if (v < 0) throw new IllegalArgumentException("bad secret character");
            buf = (buf << 5) | v; bits += 5;
            if (bits >= 8) { out[n++] = (byte) ((buf >> (bits - 8)) & 0xff); bits -= 8; }
        }
        return out;
    }

    private static byte[] hmac(byte[] key, byte[] data) throws GeneralSecurityException {
        Mac m = Mac.getInstance("HmacSHA256");
        m.init(new SecretKeySpec(key, "HmacSHA256"));
        return m.doFinal(data);
    }

    /** HKDF-SHA256 (RFC 5869), len up to 32 supported. */
    public static byte[] hkdf(byte[] ikm, byte[] salt, byte[] info, int len) throws GeneralSecurityException {
        if (len > 32) throw new IllegalArgumentException("len > 32");
        byte[] prk = hmac(salt, ikm);
        byte[] in = new byte[info.length + 1];
        System.arraycopy(info, 0, in, 0, info.length);
        in[info.length] = 1;
        byte[] t1 = hmac(prk, in);
        byte[] out = new byte[len];
        System.arraycopy(t1, 0, out, 0, len);
        return out;
    }

    public static final class Session {
        public final byte[] key;
        private final int sendDir;
        private long sendCtr = 0, recvCtr = 0;

        public Session(String secret, byte[] phoneNonce, byte[] laptopNonce, boolean isLaptop)
                throws GeneralSecurityException {
            byte[] salt = new byte[32];
            System.arraycopy(phoneNonce, 0, salt, 0, 16);
            System.arraycopy(laptopNonce, 0, salt, 16, 16);
            key = hkdf(parseSecret(secret), salt, "pairboard v1".getBytes(StandardCharsets.US_ASCII), 32);
            sendDir = isLaptop ? 0 : 1;
        }

        private static byte[] nonce(int dir, long ctr) {
            return ByteBuffer.allocate(12).put((byte) dir).put((byte) 0).put((byte) 0).put((byte) 0).putLong(ctr).array();
        }

        private Cipher cipher(int mode, byte[] nonce) throws GeneralSecurityException {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
            return c;
        }

        /** Returns the frame body (ciphertext + tag), without the 4-byte length prefix. */
        public byte[] seal(String msg) throws GeneralSecurityException {
            byte[] ct = cipher(Cipher.ENCRYPT_MODE, nonce(sendDir, sendCtr)).doFinal(msg.getBytes(StandardCharsets.UTF_8));
            sendCtr++;
            return ct;
        }

        public String open(byte[] body) throws GeneralSecurityException {
            byte[] pt = cipher(Cipher.DECRYPT_MODE, nonce(1 - sendDir, recvCtr)).doFinal(body);
            recvCtr++;
            return new String(pt, StandardCharsets.UTF_8);
        }
    }
}
