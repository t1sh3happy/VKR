from __future__ import annotations

import asyncio
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base
from app.models.models import Team, User, UserRole

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest_asyncio.fixture
async def db(db_engine):
    factory = async_sessionmaker(db_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session

@pytest_asyncio.fixture
async def team(db):
    t = Team(name="Test Team", invite_code="TESTCODE")
    db.add(t)
    await db.flush()
    return t

@pytest_asyncio.fixture
async def admin(db, team):
    u = User(team_id=team.id, telegram_id=100001, full_name="Admin",
             role=UserRole.ADMIN, is_active=True)
    db.add(u)
    await db.flush()
    return u

@pytest_asyncio.fixture
async def member(db, team):
    u = User(team_id=team.id, telegram_id=100002, full_name="Member",
             role=UserRole.MEMBER, is_active=True)
    db.add(u)
    await db.flush()
    return u
