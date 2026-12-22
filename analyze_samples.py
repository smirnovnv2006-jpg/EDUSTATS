# analyze_samples.py
import sys
sys.stdout.reconfigure(encoding="utf-8")

from pathlib import Path
from app.analysis.metrics import compute_metrics

SAMPLES_DIR = Path("data/samples")


def main():
    files = sorted(SAMPLES_DIR.glob("*.txt"))
    if not files:
        print("Нет файлов в data/samples/")
        return

    # Заголовок таблицы
    print(f"{'файл':<15} | {'слов':>5} | {'avg_len':>8} | {'msttr':>6} | "
          f"{'burst':>6} | {'avg_word':>8} | {'punct':>6}")
    print("-" * 75)

    for file in files:
        text = file.read_text(encoding="utf-8")
        m = compute_metrics(text)

        if m["error"]:
            print(f"{file.name:<15} | ОШИБКА: {m['error']}")
            continue

        # Считаем слова для контекста
        from app.analysis.metrics import split_words
        word_count = len(split_words(text))

        print(
            f"{file.name:<15} | "
            f"{word_count:>5} | "
            f"{m['avg_sentence_length']:>8} | "
            f"{m['msttr']:>6} | "
            f"{m['burstiness']:>6} | "
            f"{m['avg_word_length']:>8} | "
            f"{m['punctuation_density']:>6}"
        )


if __name__ == "__main__":
    main()