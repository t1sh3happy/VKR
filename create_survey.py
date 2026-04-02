import asyncio
from app.db.session import AsyncSessionFactory
from app.models.models import (
    SurveyTemplate, Question, QuestionType, ScheduleMode, SurveyStatus
)

async def create():
    async with AsyncSessionFactory() as db:
        template = SurveyTemplate(
            team_id=1,
            title="Ретроспектива недели",
            description="Еженедельный опрос команды",
            is_anonymous=True,
            status=SurveyStatus.ACTIVE,
            schedule_mode=ScheduleMode.MANUAL,
            schedule_time="16:00",
        )
        db.add(template)
        await db.flush()

        questions = [
            Question(
                template_id=template.id, order=1,
                text="Оцените общую удовлетворённость прошедшей неделей",
                question_type=QuestionType.SCALE,
                type_params='{"min": 1, "max": 5}',
            ),
            Question(
                template_id=template.id, order=2,
                text="Как вы оцениваете коммуникацию в команде?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                type_params='{"options": ["Отлично", "Хорошо", "Удовлетворительно", "Плохо"]}',
            ),
            Question(
                template_id=template.id, order=3,
                text="Что было главной проблемой на этой неделе?",
                question_type=QuestionType.OPEN_TEXT,
            ),
            Question(
                template_id=template.id, order=4,
                text="Ваши предложения по улучшению процессов",
                question_type=QuestionType.OPEN_TEXT,
            ),
        ]
        for q in questions:
            db.add(q)

        await db.commit()
        print(f"✅ Опрос создан! id={template.id}, вопросов: {len(questions)}")
        print("Напишите боту /survey или нажмите кнопку «Пройти опрос»")

if __name__ == "__main__":
    asyncio.run(create())
