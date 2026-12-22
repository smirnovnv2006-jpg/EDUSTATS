# app/analysis/metrics.py
import re
from statistics import mean, stdev


_MARK = "\x00"

_ABBREV = (
    "т.д.", "т.п.", "т.е.", "т.к.",
    "др.", "пр.", "напр.", "см.", "рис.", "табл.", "стр.", "гг.", "г.",
    "ул.", "кв.", "обл.", "им.", "акад.", "проф.", "доц.", "руб.", "тыс.",
    "млн.", "млрд.",
)

_NOT_LETTER = r"(?<![А-Яа-яЁёA-Za-z])"
_DECIMAL_RE = re.compile(r"(?<=\d)\.(?=\d)")
_INITIAL_RE = re.compile(r"\b([А-ЯЁA-Z])\.")


def split_sentences(text: str) -> list[str]:
    """Разбивает текст на предложения, не режа числа, сокращения и инициалы."""
    protected = _DECIMAL_RE.sub(_MARK, text)
    for a in sorted(_ABBREV, key=len, reverse=True):
        protected = re.sub(_NOT_LETTER + re.escape(a), a.replace(".", _MARK),
                           protected, flags=re.IGNORECASE)
    protected = _INITIAL_RE.sub(lambda m: m.group(1) + _MARK, protected)
    parts = re.split(r"[.!?…]+", protected)
    return [p.replace(_MARK, ".").strip() for p in parts if p.strip()]


def split_words(text: str) -> list[str]:
    """Разбивает текст на слова (только буквы и дефисы)."""
    words = re.findall(r"[А-Яа-яЁёA-Za-z\-]+", text)
    return [w for w in words if len(w) > 1]


def compute_msttr(words: list[str], segment_size: int = 50) -> float:
    """
    Mean Segmental TTR — среднее лексическое разнообразие по кускам
    фиксированной длины. Убирает зависимость от длины текста.

    Если текст короче одного куска — возвращает обычный TTR (fallback).
    """
    if len(words) < segment_size:
        return len(set(w.lower() for w in words)) / len(words)

    segments = [
        words[i:i + segment_size]
        for i in range(0, len(words) - segment_size + 1, segment_size)
    ]
    ttrs = [len(set(w.lower() for w in s)) / len(s) for s in segments]
    return mean(ttrs)


def compute_metrics(text: str) -> dict:
    """
    Считает 5 статистических метрик текста.
    Возвращает словарь с числами.
    """
    sentences = split_sentences(text)
    words = split_words(text)

    if len(sentences) < 2 or len(words) < 10:
        return {
            "error": "Текст слишком короткий для анализа",
            "avg_sentence_length": None,
            "msttr": None,
            "burstiness": None,
            "avg_word_length": None,
            "punctuation_density": None,
        }

    sentence_lengths = [len(split_words(s)) for s in sentences]
    sentence_lengths = [n for n in sentence_lengths if n > 0]

    avg_sentence_length = mean(sentence_lengths)
    msttr = compute_msttr(words)

    if len(sentence_lengths) >= 2 and avg_sentence_length > 0:
        burstiness = stdev(sentence_lengths) / avg_sentence_length
    else:
        burstiness = 0.0

    avg_word_length = mean(len(w) for w in words)
    punct_count = len(re.findall(r"[.,;:!?…\-—()\"']", text))
    punctuation_density = punct_count / len(words)

    return {
        "error": None,
        "avg_sentence_length": round(avg_sentence_length, 2),
        "msttr": round(msttr, 3),
        "burstiness": round(burstiness, 3),
        "avg_word_length": round(avg_word_length, 2),
        "punctuation_density": round(punctuation_density, 3),
    }