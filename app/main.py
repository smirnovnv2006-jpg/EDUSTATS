# app/main.py
from fastapi import FastAPI, UploadFile, File, Form, HTTPException

from app.analysis.metrics import compute_metrics
from app.ml.heuristic import predict_ai
from app.db.database import Database

from fastapi.responses import HTMLResponse
from pathlib import Path

import hashlib
import re

from fastapi import Request
from fastapi.templating import Jinja2Templates

import bcrypt
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import RedirectResponse

templates = Jinja2Templates(directory="app/templates")

app = FastAPI(title="EduStats", version="0.1.0")

app.add_middleware(
    SessionMiddleware,
    secret_key="edustats-session-secret-2026-change-me",
    same_site="lax",
)

# Инициализация БД при старте (один раз)
db = Database()
db.open_connection()


@app.get("/")
def root():
    """Проверка, что сервер жив."""
    return {"status": "ok", "service": "EduStats"}

@app.get("/students")
def get_students():
    """
    Список всех студентов с названиями групп.
    """
    columns = ["student_id","last_name","first_name","group_name","course"]

    sql = """
    SELECT
        s.id AS student_id,
        s.last_name,
        s.first_name,
        g.name AS group_name,
        g.course
    FROM ai_checker.groups g
    JOIN ai_checker.students s ON g.id = s.group_id
    ORDER BY s.last_name
    """

    rows = db.execute_query(sql)

    if rows is None:
        return []
    else:
        return [dict(zip(columns,row)) for row in rows]

@app.get("/checks")
def get_checks(student_id: int | None = None, teacher_id: int | None = None):
    columns = ["submission_id","last_name","first_name","group_name","file_name","ai_percentage","status","analysis_date"]
    sql = ("SELECT sub.id AS submission_id, s.last_name, s.first_name, g.name AS group_name, "
           "sub.file_name, ar.ai_percentage, ar.status, ar.analysis_date "
           "FROM ai_checker.groups g "
           "JOIN ai_checker.students s ON g.id = s.group_id "
           "JOIN ai_checker.submissions sub ON s.id = sub.student_id "
           "JOIN ai_checker.analysis_results ar ON sub.id = ar.submission_id ")
    conditions, params = [], []
    if student_id is not None:
        conditions.append("s.id = %s")
        params.append(student_id)
    if teacher_id is not None:
        conditions.append("sub.teacher_id = %s")
        params.append(teacher_id)
    if conditions:
        sql += "WHERE " + " AND ".join(conditions) + " "
    sql += "ORDER BY ar.analysis_date DESC"
    rows = db.execute_query(sql, tuple(params))
    if rows is None:
        return []
    return [dict(zip(columns, row)) for row in rows]

def current_user(request: Request):
    uid = request.session.get("user_id")
    if not uid:
        return None
    rows = db.execute_query(
        "SELECT id, username, role, teacher_id, student_id FROM ai_checker.users WHERE id = %s",
        (uid,))
    if not rows:
        return None
    r = rows[0]
    return {"id": r[0], "username": r[1], "role": r[2],
            "teacher_id": r[3], "student_id": r[4]}


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user(request):
        return RedirectResponse("/ui", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login")
def login_submit(request: Request,
                 username: str = Form(...),
                 password: str = Form(...)):
    rows = db.execute_query(
        "SELECT id, password_hash, role FROM ai_checker.users WHERE username = %s",
        (username,))
    if not rows or not bcrypt.checkpw(password.encode("utf-8"), rows[0][1].encode("utf-8")):
        return templates.TemplateResponse(
            request, "login.html", {"error": "Неверный логин или пароль"},
            status_code=401)
    request.session["user_id"] = rows[0][0]
    request.session["role"] = rows[0][2]
    return RedirectResponse("/ui", status_code=303)

@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if current_user(request):
        return RedirectResponse("/ui", status_code=303)
    return templates.TemplateResponse(request, "register.html", {"error": None})


@app.post("/register")
def register_submit(request: Request,
                    username: str = Form(...),
                    password: str = Form(...),
                    student_id: int = Form(...),
                    consent: str | None = Form(None),
                    invite_code: str = Form(...)):
    def fail(msg):
        return templates.TemplateResponse(request, "register.html", {"error": msg}, status_code=400)

    if consent != "on":
        return fail("Нужно согласие на обработку персональных данных")
    if not db.execute_query(
        "SELECT 1 FROM ai_checker.students WHERE id = %s AND invite_code = %s AND archived = FALSE",
        (student_id, invite_code)):
        return fail("ID студента или код приглашения неверны")
    if db.execute_query("SELECT 1 FROM ai_checker.users WHERE student_id = %s", (student_id,)):
        return fail("У этого студента уже есть аккаунт")
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    ins = db.execute_query(
        "INSERT INTO ai_checker.users (username, password_hash, role, student_id) "
        "VALUES (%s, %s, 'student', %s) RETURNING id",
        (username, hashed, student_id))
    if not ins:
        return fail("Логин занят или ошибка записи")
    request.session["user_id"] = ins[0][0]
    request.session["role"] = "student"
    return RedirectResponse("/history-ui", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)

@app.get("/rating")
def get_rating(group_id: int | None = None):
    """
    Рейтинг студентов по среднему проценту ИИ.
    Если group_id указан — только студенты этой группы.
    """

    columns = ["student_id", "last_name", "first_name", "group_name", "avg_ai", "checks_count"]
    
    sql = """
    SELECT 
        s.id AS student_id,
        s.last_name,
        s.first_name,
        g.name AS group_name,
        AVG(ar.ai_percentage) AS avg_ai,
        COUNT(ar.id) AS checks_count
    FROM ai_checker.students s
    JOIN ai_checker.groups g ON g.id = s.group_id
    JOIN ai_checker.submissions sub ON sub.student_id = s.id
    JOIN ai_checker.analysis_results ar ON ar.submission_id = sub.id
    """
    
    params = ()
    if group_id is not None:
        sql += "WHERE g.id = %s "
        params = (group_id,)
    
    sql += "GROUP BY s.id, s.last_name, s.first_name, g.name\n ORDER BY avg_ai DESC"
    
    rows = db.execute_query(sql, params)
    if rows is None:
        return []
    return [dict(zip(columns, row)) for row in rows]

@app.get("/students-new", response_class=HTMLResponse)
def student_new_page(request: Request, group_id: int):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    return templates.TemplateResponse(request, "student_new.html", {"group_id": group_id, "error": None})


@app.post("/students-new")
def student_new_submit(request: Request, group_id: int = Form(...),
                       last_name: str = Form(...), first_name: str = Form(...)):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    last_name, first_name = last_name.strip(), first_name.strip()
    if not last_name or not first_name:
        return templates.TemplateResponse(request, "student_new.html",
            {"group_id": group_id, "error": "Заполните фамилию и имя"}, status_code=400)
    if not db.execute_query("SELECT 1 FROM ai_checker.groups WHERE id = %s", (group_id,)):
        return templates.TemplateResponse(request, "student_new.html",
            {"group_id": group_id, "error": "Группа не найдена"}, status_code=400)
    ins = db.execute_query(
        "INSERT INTO ai_checker.students (last_name, first_name, group_id, invite_code) "
        "VALUES (%s, %s, %s, substr(md5(random()::text), 1, 6)) RETURNING id",
        (last_name, first_name, group_id))
    if not ins:
        return templates.TemplateResponse(request, "student_new.html",
            {"group_id": group_id, "error": "Не удалось добавить студента"}, status_code=500)
    return RedirectResponse(f"/groups-ui?group_id={group_id}", status_code=303)


@app.get("/groups-new", response_class=HTMLResponse)
def group_new_page(request: Request):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    return templates.TemplateResponse(request, "group_new.html", {"error": None})


@app.post("/groups-new")
def group_new_submit(request: Request, name: str = Form(...)):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    name = name.strip()
    GROUP_NAME_RE = re.compile(r"^[A-Za-zА-Яа-яЁё]+-\d{4}-\d{2}-\d{2}$")
    if not GROUP_NAME_RE.match(name):
        return templates.TemplateResponse(request, "group_new.html",
        {"error": "Формат: ИВТб-2301-01-00 (буквы-4цифры-2цифры-2цифры)"}, status_code=400)
    course = int(name.split("-")[1][0])
    ins = db.execute_query(
        "INSERT INTO ai_checker.groups (name, course) VALUES (%s, %s) RETURNING id",
        (name, course))
    if not ins:
        return templates.TemplateResponse(request, "group_new.html",
            {"error": "Группа с таким названием уже есть или ошибка записи"}, status_code=400)
    return RedirectResponse("/groups-ui", status_code=303)

@app.post("/groups-archive")
def groups_archive(request: Request, group_id: int = Form(...)):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    db.execute_query("UPDATE ai_checker.students SET archived = TRUE WHERE group_id = %s", (group_id,))
    db.execute_query("UPDATE ai_checker.groups SET archived = TRUE WHERE id = %s", (group_id,))
    return RedirectResponse("/groups-ui", status_code=303)


@app.post("/students-archive")
def student_archive(request: Request, student_id: int = Form(...), group_id: int = Form(...)):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    db.execute_query("UPDATE ai_checker.students SET archived = TRUE WHERE id = %s", (student_id,))
    return RedirectResponse(f"/groups-ui?group_id={group_id}", status_code=303)

@app.post("/analyze")
async def analyze(
    file: UploadFile = File(...),
    student_id: int = Form(...),
    teacher_id: int = Form(...),
    subject_id: int = Form(...),
):
    """
    Принимает .txt-файл, анализирует и сохраняет результат в БД.
    При ошибке БД — результат всё равно возвращается, но с warning.
    """
    # 1. Проверка формата (FR-001)
    if not file.filename.endswith(".txt"):
        raise HTTPException(
            status_code=400,
            detail=f"Формат не поддерживается: {file.filename}. Только .txt",
        )

    # 2. Чтение файла (FR-002)
    raw = await file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1251")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=400,
                detail="Не удалось определить кодировку файла",
            )

    # 3. Проверка длины (FR-012)
    if len(text) < 100:
        raise HTTPException(
            status_code=400,
            detail=f"Текст слишком короткий ({len(text)} символов, нужно ≥ 100)",
        )

    # 3.5 Проверка идентификаторов (FR-008): сначала отказ, потом работа
    for name, value in (("student_id", student_id),
                        ("teacher_id", teacher_id),
                        ("subject_id", subject_id)):
        if value <= 0:
            raise HTTPException(400, f"{name} должен быть положительным числом")

    # 3.6 Отпечаток текста для поиска дубликатов
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    dup_rows = db.find_submission_by_hash(text_hash)
    duplicate_of = None
    if dup_rows:                      # непустой список = дубликат есть
        dup_id, dup_file = dup_rows[0]
        duplicate_of = {"id": dup_id, "file_name": dup_file}

    checks = (
        ("student_id", student_id, "SELECT 1 FROM ai_checker.students WHERE id = %s"),
        ("teacher_id", teacher_id, "SELECT 1 FROM ai_checker.teachers WHERE id = %s"),
        ("subject_id", subject_id, "SELECT 1 FROM ai_checker.subjects WHERE id = %s"),
    )
    for name, value, sql in checks:
        rows = db.execute_query(sql, (value,))
        if rows is None:
            break  # БД недоступна: существование не проверить, сработает fallback
        if not rows:
            raise HTTPException(400, f"{name}={value} не существует в БД")

    # 4. Метрики (FR-003)
    metrics = compute_metrics(text)
    if metrics["error"]:
        raise HTTPException(status_code=400, detail=metrics["error"])

    # 5. Вердикт: сначала модель, при любой её ошибке — эвристика
    try:
        from app.ml.model import predict_ai_model
        prediction = predict_ai_model(text)
    except Exception:
        prediction = predict_ai(metrics)
        prediction["model_used"] = "heuristic"
        prediction["warning"] = (
            "Результат получен эвристическим методом на основе "
            "статистических метрик, не нейросетью"
        )

    if prediction["model_used"] != "heuristic":
        heur = predict_ai(metrics)
        prediction["signals"] = prediction["signals"] + heur["signals"]
        prediction["explanation"] += " Статистические признаки: " + heur["explanation"]

    # 6. Сохранение в БД (FR-007, FR-008)
    word_count = len(text.split())
    db_result = db.create_submission_and_result(
        student_id=student_id,
        teacher_id=teacher_id,
        subject_id=subject_id,
        file_name=file.filename,
        text_content=text,
        word_count=word_count,
        text_hash=text_hash,
        ai_percentage=float(prediction["score"]),
        status=prediction["status"],
        details={
            "metrics": metrics,
            "signals": prediction["signals"],
            "model_used": "heuristic",
        },
    )

    # 7. Формирование ответа
    response = {
        "student_id": student_id,
        "teacher_id": teacher_id,
        "subject_id": subject_id,
        "filename": file.filename,
        "text_length": len(text),
        "metrics": metrics,
        "prediction": prediction,
        "text_hash": text_hash,
        "duplicate_of": duplicate_of,
    }

    # Fallback при ошибке БД (из ЛР №3: «результат выводится, но не сохраняется»)
    if db_result is None:
        response["saved"] = False
        response["db_warning"] = (
            "Не удалось сохранить результат в БД. "
            "Проверьте, что student_id, teacher_id и subject_id существуют."
        )
    else:
        submission_id, result_id = db_result
        response["saved"] = True
        response["submission_id"] = submission_id
        response["result_id"] = result_id

    return response

@app.post("/analyze-ui", response_class=HTMLResponse)
async def analyze_ui(
    request: Request,
    file: UploadFile = File(...),
    student_id: int = Form(...),
    teacher_id: int = Form(...),
    subject_id: int = Form(...),
):
    """То же, что /analyze, но возвращает HTML-страницу результата."""
    if current_user(request) is None:
        return RedirectResponse("/login", status_code=303)
    try:
        result = await analyze(file, student_id, teacher_id, subject_id)
    except HTTPException as e:
        # ПРОПУСК: верни страницу error.html.
        # Подсказки: текст ошибки лежит в e.detail, код — в e.status_code.
        # TemplateResponse умеет принимать status_code=... отдельным аргументом.
        # Порядок аргументов помнишь: request, имя, словарь.
        return templates.TemplateResponse(
            request,
            "error.html",
            {
                "message": e.detail,
                "status_code": e.status_code,
            },
            status_code=e.status_code,
        )
    
    return templates.TemplateResponse(
        request,
        "result.html",
        {
            "filename": result["filename"],
            "student_id": result["student_id"],
            "text_length": result["text_length"],
            "metrics": result["metrics"],
            "prediction": result["prediction"],
            "saved": result.get("saved", False),
            "submission_id": result.get("submission_id"),
            "db_warning": result.get("db_warning"),
            "duplicate_of": result.get("duplicate_of"),
        },
    )

@app.get("/history-ui", response_class=HTMLResponse)
def history_ui(request: Request, student_id: str = ""):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    sid = int(student_id) if student_id.isdigit() else None
    if user["role"] == "student":
        rows = get_checks(student_id=user["student_id"])
    else:
        rows = get_checks(student_id=sid, teacher_id=user["teacher_id"])
    students = db.execute_query(
        "SELECT id, last_name, first_name FROM ai_checker.students"
        " WHERE archived = FALSE ORDER BY last_name") or []
    return templates.TemplateResponse(
        request, "history.html",
        {"checks": rows, "student_id": sid, "user": user, "students": students},
    )

@app.get("/rating-ui", response_class=HTMLResponse)
def rating_ui(request: Request, group_id: int | None = None):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    rows = get_rating(group_id)
    return templates.TemplateResponse(
        request, "rating.html", {"rating": rows, "group_id": group_id},
    )


@app.get("/groups-ui", response_class=HTMLResponse)
def groups_ui(request: Request, group_id: int | None = None):
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)
    groups = db.execute_query(
        "SELECT id, name, substring(split_part(name, '-', 2) from 1 for 1) AS course "
        "FROM ai_checker.groups WHERE archived = FALSE ORDER BY name") or []
    students = []
    if group_id:
        students = db.execute_query(
            "SELECT id, last_name, first_name, invite_code FROM ai_checker.students"
            " WHERE group_id = %s AND archived = FALSE ORDER BY last_name", (group_id,)) or []
    return templates.TemplateResponse(
        request, "groups.html",
        {"groups": groups, "students": students, "group_id": group_id, "user": user},
    )


@app.get("/ui", response_class=HTMLResponse)
def ui(request: Request, step: int = 1, group_id: int | None = None,
       subject_id: int | None = None, student_id: int | None = None,
       teacher_id: int | None = None):
    """Мастер: 1 — группа/предмет, 2 — студент/преподаватель, 3 — файл."""
    user = current_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user["role"] != "teacher":
        return RedirectResponse("/history-ui", status_code=303)

    step = max(1, min(step, 3))
    if step >= 2 and not (group_id and subject_id):
        return RedirectResponse("/ui?step=1", status_code=303)
    if step >= 3 and not (student_id and teacher_id):
        return RedirectResponse(
            f"/ui?step=2&group_id={group_id}&subject_id={subject_id}", status_code=303)

    groups = db.execute_query(
        "SELECT id, name FROM ai_checker.groups WHERE archived = FALSE ORDER BY name") or []
    subjects = db.execute_query(
        "SELECT id, name FROM ai_checker.subjects ORDER BY name") or []

    students, teachers, chosen = [], [], {}
    if step >= 2:
        sql = "SELECT id, last_name, first_name FROM ai_checker.students WHERE archived = FALSE"
        params = ()
        if group_id:
            sql += " AND group_id = %s"
            params = (group_id,)
        students = db.execute_query(sql + " ORDER BY last_name", params) or []

        sql_t = "SELECT t.id, t.last_name, t.first_name FROM ai_checker.teachers t"
        tp = ()
        if subject_id:
            sql_t += (" JOIN ai_checker.teacher_subjects ts ON ts.teacher_id = t.id"
                      " WHERE ts.subject_id = %s")
            tp = (subject_id,)
        teachers = db.execute_query(sql_t + " ORDER BY t.last_name", tp) or []
        if subject_id and not teachers:
            teachers = db.execute_query(
                "SELECT DISTINCT t.id, t.last_name, t.first_name FROM ai_checker.teachers t"
                " JOIN ai_checker.submissions sub ON sub.teacher_id = t.id"
                " WHERE sub.subject_id = %s ORDER BY t.last_name", (subject_id,)) or []

    if step == 3:
        def name_of(sql, params):
            rows = db.execute_query(sql, params)
            return " ".join(str(x) for x in rows[0]) if rows else "—"
        chosen = {
            "group": name_of("SELECT name FROM ai_checker.groups WHERE id = %s", (group_id,)),
            "subject": name_of("SELECT name FROM ai_checker.subjects WHERE id = %s", (subject_id,)),
            "student": name_of("SELECT last_name, first_name FROM ai_checker.students WHERE id = %s", (student_id,)),
            "teacher": name_of("SELECT last_name, first_name FROM ai_checker.teachers WHERE id = %s", (teacher_id,)),
        }

    return templates.TemplateResponse(request, "index.html", {
        "step": step, "groups": groups, "subjects": subjects,
        "students": students, "teachers": teachers, "chosen": chosen,
        "group_id": group_id, "subject_id": subject_id,
        "student_id": student_id, "teacher_id": teacher_id, "user": user,
    })