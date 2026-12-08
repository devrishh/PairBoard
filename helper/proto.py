"""Pairboard wire protocol: AES-256-GCM frames, HKDF key from shared secret + both nonces."""
import base64
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def new_secret() -> str:
    return base64.b32encode(os.urandom(10)).decode()


def parse_secret(s: str) -> bytes:
    s = s.strip().replace(" ", "").replace("-", "").upper()
    if len(s) != 16 or any(c not in _ALPHABET for c in s):
        raise ValueError("secret must be 16 characters, A-Z and 2-7")
    return base64.b32decode(s)


class Session:
    def __init__(self, secret: str, phone_nonce: bytes, laptop_nonce: bytes, is_laptop: bool):
        self.key = HKDF(
            algorithm=hashes.SHA256(), length=32,
            salt=phone_nonce + laptop_nonce, info=b"pairboard v1",
        ).derive(parse_secret(secret))
        self._aes = AESGCM(self.key)
        self._send_dir = 0 if is_laptop else 1
        self._send_ctr = 0
        self._recv_ctr = 0

    @staticmethod
    def _nonce(direction: int, ctr: int) -> bytes:
        return bytes([direction, 0, 0, 0]) + struct.pack(">Q", ctr)

    def seal(self, msg: str) -> bytes:
        ct = self._aes.encrypt(self._nonce(self._send_dir, self._send_ctr), msg.encode("utf-8"), None)
        self._send_ctr += 1
        return struct.pack(">I", len(ct)) + ct

    def open(self, frame_body: bytes) -> str:
        try:
            pt = self._aes.decrypt(self._nonce(1 - self._send_dir, self._recv_ctr), frame_body, None)
        except Exception as e:
            raise ValueError("bad frame") from e
        self._recv_ctr += 1
        return pt.decode("utf-8")
