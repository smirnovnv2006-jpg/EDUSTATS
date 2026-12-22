# EduStats

Веб-сервис проверки студенческих работ на признаки генерации ИИ.
Загруженный `.txt` анализируется классификатором rubert-tiny2; при недоступности
модели результат выдаёт эвристический метод на статистических метриках.
Результат сопровождается обоснованием, сохраняется в PostgreSQL и доступен
в истории и рейтинге.

**Важно:** результат носит рекомендательный характер и не является
доказательством плагиата. Окончательное решение принимает преподаватель.

## Стек

- Python 3.11+ (разработка велась на 3.13)
- FastAPI + Uvicorn, Jinja2
- PostgreSQL 14+ (схема `ai_checker`)
- bcrypt + подписанные сессионные cookie
- PyTorch + Transformers (`cointegrated/rubert-tiny2`), scikit-learn

## Установка

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt        # только приложение (эвристика)
pip install -r requirements-ml.txt     # + модель и обучение
```

## База данных

Параметры подключения заданы константами в `app/db/database.py`
(`Database.__init__`, словарь `_params`):

| Параметр | Значение |
|---|---|
| dbname | `lab_db` |
| user | `lab_test` |
| host | `localhost` |
| port | `5432` |
| password | см. `_params` в `app/db/database.py` |

Драйвер — `psycopg2` (пакет `psycopg2-binary`).

1. Создать роль и базу. Пароль роли должен совпадать с указанным в `_params`:

```sql
CREATE ROLE lab_test LOGIN PASSWORD '<пароль из _params>';
CREATE DATABASE lab_db OWNER lab_test;
```

2. Схема создана вручную в pgAdmin. Дамп структуры приложен как `schema.sql`
   Итоговая схема `ai_checker` содержит таблицы:
`groups`, `students`, `teachers`, `subjects`, `teacher_subjects`,
`submissions`, `analysis_results`, `users`.

3. Обязательные колонки:
   - `submissions.text_hash` — отпечаток текста для поиска повторных загрузок;
   - `students.invite_code`, `students.archived`;
   - `groups.archived`;
   - `analysis_results.details_json` (JSONB) — метрики, признаки и `model_used`;
   - `analysis_results.status` — словарь эвристики:
     `Оригинально`, `Подозрительно`, `ИИ-текст`.

4. Выдать права роли приложения:

```sql
GRANT USAGE ON SCHEMA ai_checker TO lab_test;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ai_checker TO lab_test;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ai_checker TO lab_test;
```

При недоступной БД приложение всё равно запускается: `open_connection()`
перехватывает ошибку подключения, запросы возвращают `None`, результат проверки
выдаётся с пометкой «не сохранено».


## Модель

Веса лежат в `models/rubert_ai` (в репозиторий не входят, ~118 МБ).
Если папки нет — приложение работает на эвристике и показывает предупреждение.

Обучение с нуля:

```bash
python collect_dataset.py   # data/dataset/{ai,human}/*.txt -> train.csv, eval.csv
python train_model.py       # дообучение rubert-tiny2, веса -> models/rubert_ai
```

Датасет: 99 текстов (50 ИИ / 49 человеческих), дедупликация перед разбиением,
разбиение 80/20 с фиксированным зерном.

## Запуск

```bash
python -m uvicorn app.main:app --reload
```

Открыть http://127.0.0.1:8000/ui

## Первый вход

- **Преподаватель** создаётся только администратором:
  `python create_user.py <логин> <пароль> teacher <teacher_id>`
- **Студент** регистрируется сам на `/register`: нужны свой ID и код приглашения,
  которые преподаватель видит на странице `/groups-ui`. Роль при саморегистрации
  всегда `student` — из формы она не принимается.

## Основные страницы

| Адрес | Доступ | Назначение |
|---|---|---|
| `/ui` | teacher | мастер загрузки: группа/предмет → люди → файл |
| `/history-ui` | teacher / student | история: преподаватель — свои проверки, студент — свои |
| `/rating-ui` | teacher | рейтинг по среднему проценту ИИ |
| `/groups-ui` | teacher | группы, студенты, ID и коды приглашений |
| `/register`, `/login`, `/logout` | все | вход и регистрация |

JSON-интерфейс: `GET /students`, `GET /checks`, `GET /rating`, `POST /analyze`.

## Структура

```
app/
  main.py              маршруты и сессии
  analysis/metrics.py  5 статистических метрик текста
  ml/heuristic.py      эвристический классификатор (базовый метод)
  ml/model.py          классификатор rubert-tiny2 + ленивая загрузка
  db/database.py       подключение и запросы к PostgreSQL
  templates/           Jinja2-шаблоны, _bar.html — общий компонент полосы
collect_dataset.py     сборка и разбиение датасета
train_model.py         дообучение и оценка модели
models/rubert_ai/      веса модели (не в репозитории)
data/dataset/          тексты и csv-выборки
```

## Известные ограничения

- Датасет мал (99 текстов), ИИ-тексты получены из одного источника — обобщение
  на другие генеративные модели не проверено.
- Человеческая половина содержит шаблонные сочинения; модель может опираться
  на жанровые маркеры, а не только на авторство.
- Текст обрезается до 512 токенов: длинные работы анализируются частично.
- Дедупликация по sha256 ловит только точный повтор, перефраз не обнаруживается.
- Разбивка предложений не защищает точки внутри URL и e-mail.
- Результаты, сохранённые до 15.12.2026, посчитаны прежней разбивкой предложений.
- Rate-limit входа хранится в памяти процесса и сбрасывается при перезапуске.

## Модель
Модель дообучается скриптом `train_model.py` из датасета `data/`.
После обучения веса сохраняются в `models/rubert_ai/`.
