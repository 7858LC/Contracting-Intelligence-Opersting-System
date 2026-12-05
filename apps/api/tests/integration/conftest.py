"""Shared fixtures for integration tests.

These hit a real, migrated Postgres + Redis — see ci.yml's api-test job for
CI, or `docker compose -f infra/docker/docker-compose.yml up postgres redis`
for local dev (same cios_app role setup either way, via
infra/docker/init-scripts/postgres/01-harden-role.sql). Nothing here can run
against a mocked DB; that's the point of this test tier.
"""

from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://cios_user:cios_pass@localhost:5432/cios_test"
)
os.environ.setdefault("JWT_SECRET", "test_secret_minimum_32_characters_long")
os.environ.setdefault("ENCRYPTION_KEY", "0" * 64)
os.environ.setdefault("ANTHROPIC_API_KEY", "test_key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/1")
os.environ.setdefault("TENANT_KEY_DERIVATION_SALT", "test_salt")

os.environ.setdefault("S3_ENDPOINT", "http://localhost:5099")
os.environ.setdefault("S3_ACCESS_KEY_ID", "test")
os.environ.setdefault("S3_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("S3_BUCKET_DOCUMENTS", "cios-test-documents")
os.environ.setdefault("S3_REGION", "us-east-1")

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
def _knowledge_vault_object_storage():
    """Knowledge Vault's upload/download/delete/publish-to-vault flows
    (cios/core/storage.py) call a real S3-compatible HTTP endpoint via
    aiobotocore — no client-level mocking, same "hit something real" bar
    as Postgres/Redis above. ThreadedMotoServer speaks real S3-over-HTTP,
    so aiobotocore talks to it exactly as it would talk to AWS or R2; only
    S3_ENDPOINT differs. Session-scoped and thread-based (not asyncio), so
    it's safe across the per-test event loops _fresh_connections_per_test
    resets below."""
    from moto.server import ThreadedMotoServer

    server = ThreadedMotoServer(port=5099, verbose=False)
    server.start()

    import boto3

    boto3.client(
        "s3",
        endpoint_url="http://localhost:5099",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        region_name="us-east-1",
    ).create_bucket(Bucket="cios-test-documents")

    yield
    server.stop()


@pytest.fixture(autouse=True)
async def _fresh_connections_per_test():
    """The DB engine's and Redis client's pooled connections are bound to
    whichever event loop first used them; pytest-asyncio/anyio give each test
    (and each test file) its own loop, so both must be reset before and
    after every test in this directory — otherwise later tests intermittently
    fail with "Event loop is closed" on whatever connection a prior test left
    bound to its now-dead loop."""
    from cios.core.database import engine
    from cios.core.redis import redis_client

    async def reset_redis() -> None:
        # A test can run on a different loop from this fixture (anyio runs the
        # fixture, pytest-asyncio's auto mode can run the test), and that loop
        # may already be closed by teardown. Closing a socket bound to a closed
        # loop raises "Event loop is closed"; those sockets can't be closed
        # gracefully anyway, so drop them from the pool and let GC reap them.
        try:
            await redis_client.aclose()
        except RuntimeError as exc:
            if "Event loop is closed" not in str(exc):
                raise
            redis_client.connection_pool.reset()

    await engine.dispose()
    await reset_redis()
    yield
    await engine.dispose()
    await reset_redis()


@pytest.fixture
async def client():
    from cios.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def upgrade_tenant_plan(tenant_id: str, plan: str = "growth") -> None:
    """Test helper for exercising plan-gated routes (require_feature() in
    core/dependencies.py / api/v1/router.py) — /auth/register always issues
    plan="trial", which core/features.py treats as starter-equivalent (no
    Competitive Intel / Capabilities / Teaming / Award Simulator access,
    which all require "growth" specifically per the pricing page — see
    core/features.py's PLAN_FEATURES). Bump Tenant.plan directly rather
    than driving a real Stripe checkout for a test. The caller still needs
    to log in again afterward — the plan is baked into the JWT at issue
    time (see auth.py), so an already-issued token keeps carrying the old
    plan until a fresh one is requested."""
    import uuid

    from cios.core.database import async_session_factory
    from cios.models.tenant import Tenant

    async with async_session_factory() as db:
        tenant = await db.get(Tenant, uuid.UUID(tenant_id))
        tenant.plan = plan
        await db.commit()
