import asyncio
from app.db.session import AsyncSessionFactory
from app.models.models import User, UserRole

async def add():
    tg_id     = int(input("Telegram ID участника: ").strip())
    full_name = input("Имя участника: ").strip()
    role_str  = input("Роль [member/admin] (Enter = member): ").strip().lower()
    role      = UserRole.ADMIN if role_str == "admin" else UserRole.MEMBER
    team_id   = int(input("ID команды (Enter = 1): ").strip() or "1")

    async with AsyncSessionFactory() as db:
        from sqlalchemy import select
        r = await db.execute(select(User).where(User.telegram_id == tg_id))
        if r.scalar_one_or_none():
            print(f"⚠️  Пользователь с ID {tg_id} уже существует.")
            return

        user = User(
            team_id=team_id,
            telegram_id=tg_id,
            full_name=full_name,
            role=role,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        print(f"✅ Добавлен: {full_name} (telegram_id={tg_id}, роль={role.value})")
        print("Попросите участника написать боту /start")

if __name__ == "__main__":
    asyncio.run(add())
