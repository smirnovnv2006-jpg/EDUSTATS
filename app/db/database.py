# app/db/database.py
import psycopg2
from psycopg2.extras import Json


class Database:
    def __init__(self):
        self._connection = None
        self._params = {
            "dbname": "lab_db",
            "user": "lab_test",
            "password": "lab_test",
            "host": "localhost",
            "port": 5432,
        }

    def open_connection(self):
        """Открывает соединение с PostgreSQL."""
        try:
            self._connection = psycopg2.connect(**self._params)
            print("Успешное подключение к БД")
        except psycopg2.OperationalError as e:
            print(f"Ошибка подключения: {e}")

    def close_connection(self):
        if self._connection:
            self._connection.close()
            print("Соединение закрыто")

    def execute_query(self, query, params=None):
        """
        Выполняет SQL-запрос.
        Если запрос что-то возвращает (SELECT, INSERT...RETURNING) — вернёт список строк.
        Иначе — None.
        """
        if not self._connection:
            print("Нет соединения с БД")
            return None
        try:
            cursor = self._connection.cursor()
            cursor.execute(query, params)
            if cursor.description is not None:
                result = cursor.fetchall()
            else:
                result = None
            self._connection.commit()
            return result
        except Exception as e:
            self._connection.rollback()
            print(f"Ошибка запроса: {e}")
            return None

    # --- НОВАЯ ФУНКЦИЯ ДЛЯ КУРСОВОЙ ---

    def create_submission_and_result(
        self,
        student_id: int,
        teacher_id: int,
        subject_id: int,
        file_name: str,
        text_content: str,
        word_count: int,
        ai_percentage: float,
        status: str,
        details: dict,
        text_hash: str,
    ):
        """
        Создаёт запись о загруженной работе и результат её проверки
        в одной транзакции.

        Возвращает кортеж (submission_id, result_id) или None при ошибке.
        """
        if not self._connection:
            print("Нет соединения с БД")
            return None

        sql_submission = """
            INSERT INTO ai_checker.submissions
                (student_id, teacher_id, subject_id, file_name, text_content, word_count, text_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """
        sql_result = """
            INSERT INTO ai_checker.analysis_results
                (submission_id, ai_percentage, status, details_json)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """

        try:
            cursor = self._connection.cursor()

            cursor.execute(sql_submission, (
                student_id, teacher_id, subject_id,
                file_name, text_content, word_count, text_hash,
            ))
            submission_id = cursor.fetchone()[0]

            cursor.execute(sql_result, (
                submission_id, ai_percentage, status, Json(details),
            ))
            result_id = cursor.fetchone()[0]

            self._connection.commit()
            return submission_id, result_id

        except Exception as e:
            self._connection.rollback()
            print(f"Ошибка при сохранении проверки: {e}")
            return None

    def find_submission_by_hash(self, text_hash: str):
        """Ищет самую свежую прошлую проверку с таким же отпечатком."""
        sql = """
            SELECT id, file_name
            FROM ai_checker.submissions
            WHERE text_hash = %s
            ORDER BY id DESC
            LIMIT 1
        """
        return self.execute_query(sql, (text_hash,))