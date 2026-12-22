import sys
import bcrypt
from app.db.database import Database

username, password, role = sys.argv[1], sys.argv[2], sys.argv[3]
teacher_id = int(sys.argv[4]) if len(sys.argv) > 4 and role == "teacher" else None
student_id = int(sys.argv[4]) if len(sys.argv) > 4 and role == "student" else None

hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

db = Database()
db.open_connection()
row = db.execute_query(
    """INSERT INTO ai_checker.users (username, password_hash, role, teacher_id, student_id)
       VALUES (%s, %s, %s, %s, %s) RETURNING id""",
    (username, hashed, role, teacher_id, student_id),
)
print("Создан пользователь id =", row[0][0] if row else None)
db.close_connection()