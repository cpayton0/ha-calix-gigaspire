"""Certificate pinning tests with a real self-signed HTTPS fake gateway."""

from __future__ import annotations

import datetime as dt
import hashlib
import ssl

import aiohttp
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from pycalix_exos import CalixClient, CalixTLSError, fetch_certificate_fingerprint
from tests.client.fake_gateway import FakeGateway


def _self_signed(tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Example Gateway")])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.load_cert_chain(cert_path, key_path)
    fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest().upper()
    return ctx, fingerprint


@pytest.fixture
async def tls_gateway(aiohttp_server, tmp_path):
    ctx, fingerprint = _self_signed(tmp_path)
    fake = FakeGateway()
    server = await aiohttp_server(fake.app(), ssl=ctx)
    return fake, server, fingerprint


async def test_pinned_fingerprint_connects(tls_gateway):
    fake, server, fingerprint = tls_gateway
    async with aiohttp.ClientSession() as session:
        client = CalixClient(
            session, server.host, fake.username, fake.password, fingerprint=fingerprint, port=server.port
        )
        system = await client.get_system()
    assert system.model == "GS5229XG"


async def test_wrong_fingerprint_is_refused_before_credentials_are_sent(tls_gateway):
    fake, server, _ = tls_gateway
    async with aiohttp.ClientSession() as session:
        client = CalixClient(
            session, server.host, fake.username, fake.password, fingerprint="00" * 32, port=server.port
        )
        with pytest.raises(CalixTLSError):
            await client.login()
    assert fake.nonce == ""  # the request never reached the application


async def test_fetch_certificate_fingerprint(tls_gateway):
    _, server, fingerprint = tls_gateway
    assert await fetch_certificate_fingerprint(server.host, server.port) == fingerprint
