# clean_samples.py
import re
from pathlib import Path

SAMPLES_DIR = Path("data/samples")


def clean_text(text: str) -> str:
    # 1. Удаляем сноски вида [57], [К 9], [К 10], [9], [12][18] и т.п.
    text = re.sub(r"\[\s*[КK]?\s*\d+\s*\]", "", text)
    # 2. Убираем множественные пробелы
    text = re.sub(r"[ \t]+", " ", text)
    # 3. Убираем пустые строки в начале и конце
    text = text.strip()
    # 4. Убираем пробелы перед знаками препинания (на всякий случай)
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)
    return text


def main():
    if not SAMPLES_DIR.exists():
        print(f"Папка не найдена: {SAMPLES_DIR}")
        return

    files = sorted(SAMPLES_DIR.glob("*.txt"))
    if not files:
        print("В папке нет .txt файлов")
        return

    for file in files:
        original = file.read_text(encoding="utf-8")
        cleaned = clean_text(original)
        file.write_text(cleaned, encoding="utf-8")
        removed = len(original) - len(cleaned)
        print(f"{file.name}: очищен (удалено {removed} символов)")

    print(f"\nГотово. Обработано файлов: {len(files)}")


if __name__ == "__main__":
    main()