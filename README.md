<<<<<<< HEAD
# Team Feedback System

Система автоматизации сбора обратной связи для малых IT-команд через Telegram.

## Возможности

- 📝 **Опросы** через Telegram-бота (шкала, выбор, текст), расписание, анонимность SHA-256
- 🧠 **NLP-анализ** русскоязычных текстов: тональность (RuSentiLex + ruBERT-tiny2, F1=0.82), темы (LDA), ключевые слова (TF-IDF + RAKE)
- 📊 **Веб-дашборд** с графиками Plotly и экспортом PDF
- 🔄 **Ротация дежурств**: циклическая, случайная, по предпочтениям
- 🚨 **Инциденты**: жизненный цикл, SLA, уведомления
- ⚠️ **Детекция аномалий**: падение оценок, рост негатива
- 🔒 **Соответствие 152-ФЗ**: данные только на вашем сервере

## Быстрый старт

### 1. Создайте бота в Telegram
Напишите `@BotFather` → `/newbot` → скопируйте токен.

### 2. Распакуйте и настройте
```bash
# Создайте .env из шаблона
cp .env.example .env
```
Откройте `.env` и заполните:
```env
TELEGRAM_BOT_TOKEN=ваш_токен
ANONYMIZATION_SECRET=случайная_строка_32_символа
JWT_SECRET_KEY=другая_случайная_строка_32_символа
```

### 3. Запустите
```bash
docker compose up --build -d
```
Первый запуск ~10 мин (загрузка ruBERT ~500 МБ).

### 4. Первоначальная настройка
```bash
# Скопируйте скрипт в контейнер
docker cp setup_team.py feedback_system-feedback-system-1:/app/setup_team.py

# Запустите (интерактивно спросит название команды и ваш Telegram ID)
docker exec -it feedback_system-feedback-system-1 python3 /app/setup_team.py
```
Telegram ID узнайте у бота `@userinfobot`.

### 5. Создайте первый опрос
```bash
docker cp create_survey.py feedback_system-feedback-system-1:/app/create_survey.py
docker exec -it feedback_system-feedback-system-1 python3 /app/create_survey.py
```

### 6. Готово!
- Напишите боту `/start` в Telegram
- Дашборд: http://localhost:8000/dashboard

---

## Добавление участников

**Вариант А** — автоматически: попросите участника написать боту `/start`.

**Вариант Б** — вручную:
```bash
docker cp add_user.py feedback_system-feedback-system-1:/app/add_user.py
docker exec -it feedback_system-feedback-system-1 python3 /app/add_user.py
```

---

## Структура проекта

```
feedback_system/
├── app/
│   ├── api/            # REST API (FastAPI)
│   │   └── routers/    # surveys, incidents, rotations, analytics, auth
│   ├── bot/            # Telegram-бот
│   │   ├── handlers.py     # Команды и меню
│   │   ├── notifications.py
│   │   └── scheduler.py
│   ├── core/           # Конфиг, JWT, SHA-256, EventBus
│   ├── dashboard/      # Веб-дашборд (Jinja2 + Plotly)
│   ├── db/             # SQLAlchemy сессии
│   ├── models/         # ORM-модели (11 таблиц)
│   ├── nlp/            # NLP-конвейер
│   │   ├── preprocessor.py  # pymorphy3, NLTK
│   │   ├── sentiment.py     # RuSentiLex + ruBERT-tiny2
│   │   ├── topics.py        # LDA
│   │   ├── keywords.py      # TF-IDF + RAKE
│   │   └── analyzer.py      # Оркестратор + аномалии
│   ├── repositories/   # CRUD-слой
│   └── services/       # Бизнес-логика
├── tests/
│   ├── unit/           # 50+ модульных тестов
│   └── integration/
├── setup_team.py       # Первоначальная настройка
├── add_user.py         # Добавление участников
├── create_survey.py    # Создание опроса
├── main.py             # Точка входа
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Команды бота

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация и главное меню |
| `/help` | Главное меню |
| `/survey` | Пройти опрос |
| `/incident` | Зарегистрировать инцидент |
| `/incidents` | Список инцидентов |
| `/duty` | Текущие дежурные |
| `/stats` | Статистика команды |
| `/cancel` | Отменить текущее действие |

---

## Требования к серверу

| | Минимум |
|-|---------|
| CPU | 2 vCPU |
| RAM | 2 ГБ |
| Диск | 5 ГБ |
| ОС | Ubuntu 22.04 |

Проверено: **Selectel**, **Яндекс Облако**, **VK Cloud**.

---

## Переменные окружения

| Переменная | Обязательна | Описание |
|-----------|:-----------:|----------|
| `TELEGRAM_BOT_TOKEN` | ✅ | Токен от @BotFather |
| `ANONYMIZATION_SECRET` | ✅ | Секрет SHA-256 (≥32 символа) |
| `JWT_SECRET_KEY` | ✅ | Секрет JWT (≥32 символа) |
| `DATABASE_URL` | — | SQLite по умолчанию |
| `ANOMALY_NEGATIVE_THRESHOLD` | — | Порог негатива (0.4) |
| `ANOMALY_SCORE_THRESHOLD` | — | Порог падения оценки (1.0σ) |
| `DEBUG` | — | true для /docs (false) |

---

## Запуск тестов

```bash
pip install -r requirements.txt
pytest --cov=app --cov-report=term-missing
```

## Лицензия
MIT
=======
# VKR
feedback_system
>>>>>>> 42493a0f1d0c7074043c3aff469425735eae85c7
