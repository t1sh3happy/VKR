import asyncio
import sys
from app.db.session import AsyncSessionFactory, create_all_tables
from app.models.models import Team, User, UserRole

async def setup():
    await create_all_tables()

    team_name  = input("Название команды [Моя команда]: ").strip() or "Моя команда"
    tg_id      = int(input("Ваш Telegram ID (узнать у @userinfobot): ").strip())
    full_name  = input("Ваше имя: ").strip() or "Администратор"

    async with AsyncSessionFactory() as db:

        from sqlalchemy import select
        r = await db.execute(select(Team).limit(1))
        existing_team = r.scalar_one_or_none()

        if existing_team:
            team = existing_team
            print(f"Команда уже существует: «{team.name}» (id={team.id})")
        else:
            team = Team(name=team_name)
            db.add(team)
            await db.flush()
            print(f"✅ Команда создана: «{team.name}» (id={team.id})")

        r2 = await db.execute(
            select(User).where(User.telegram_id == tg_id)
        )
        existing_user = r2.scalar_one_or_none()

        if existing_user:
            print(f"Пользователь уже существует: {existing_user.full_name}")
        else:
            admin = User(
                team_id=team.id,
                telegram_id=tg_id,
                full_name=full_name,
                role=UserRole.ADMIN,
                is_active=True,
            )
            db.add(admin)
            await db.flush()
            print(f"✅ Администратор создан: {full_name} (id={admin.id})")

        await db.commit()

    print("\n🚀 Готово! Напишите боту /start в Telegram.")

if __name__ == "__main__":
    asyncio.run(setup())
