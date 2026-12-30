"""Encryption for one further anchor.

An anchor creates a new pair of keys (P-256) whenever it starts and reports the public one. Only this
anchor can open what is sealed with it, so the content may pass the event bus and logs of Home Assistant.
Layout: public key of the sender (65 bytes), then the content encrypted with AES-128-GCM and its tag.
"""
from __future__ import annotations

import hashlib

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CURVE = ec.SECP256R1()


def encoded(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def public_key(text: str) -> ec.EllipticCurvePublicKey | None:
    """Key as an anchor reports it; None if it has not reported a valid one."""
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(CURVE, bytes.fromhex(text))
    except ValueError:
        return None


def seal(recipient: ec.EllipticCurvePublicKey, version: str, content: bytes) -> str:
    """Encrypt for one anchor, as hexadecimal digits. The version is authenticated as well."""
    sender = ec.generate_private_key(CURVE)
    origin = encoded(sender.public_key())
    # Must match open() in sealed_box.h of the anchor. Every key is used once, so the nonce may be constant.
    key = hashlib.sha256(sender.exchange(ec.ECDH(), recipient) + origin + encoded(recipient)).digest()[:16]
    return (origin + AESGCM(key).encrypt(bytes(12), content, version.encode())).hex()
