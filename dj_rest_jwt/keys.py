from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

BITS = (2048, 3072, 4096)


def generate_private_key(bits=3072):
    """A new RSA private key (PEM, PKCS#8) for ``HEADLESS_JWT_PRIVATE_KEY``."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
