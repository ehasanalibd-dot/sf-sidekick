#!/usr/bin/env python3
"""Initialize database tables"""
import asyncio
from app.database import engine, Base
from app.models import User, Session, Message, GuardrailEvent, Template, Cron


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ Database tables created successfully")


if __name__ == "__main__":
    asyncio.run(init_db())
