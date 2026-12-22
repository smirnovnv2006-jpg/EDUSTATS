from app.db.database import Database

db = Database()
db.open_connection()

result = db.create_submission_and_result(
    student_id=1,
    teacher_id=1,
    subject_id=1,
    file_name="test.txt",
    text_content="Это тестовый текст для проверки работы функции.",
    word_count=7,
    ai_percentage=15.0,
    status="Оригинально",
    details={"burstiness": "высокая"},
)

print("Результат:", result)
db.close_connection()