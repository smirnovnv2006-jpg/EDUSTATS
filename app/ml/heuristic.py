# app/ml/heuristic.py
"""
Эвристический классификатор текста на основе статистических метрик.
Baseline-решение на этапе MVP. Заменяется на ruBERT после дообучения.

Веса признаков откалиброваны на наборе из 10 текстов (5 human, 5 ai):
  - burstiness: сильный признак (у ИИ ниже)
  - msttr: сильный признак (у ИИ выше)
  - avg_word_length: средний признак
  - avg_sentence_length: слабый признак
  - punctuation_density: слабый признак
"""


def predict_ai(metrics: dict) -> dict:
    """
    Принимает словарь метрик от compute_metrics().
    Возвращает:
        {
            "score": int,          # 0..100 — вероятность ИИ
            "status": str,         # "Оригинально" | "Подозрительно" | "ИИ-текст"
            "explanation": str,    # текстовое пояснение
            "signals": list[str],  # какие признаки сработали
        }
    """
    if metrics.get("error"):
        return {
            "score": None,
            "status": "Ошибка",
            "explanation": metrics["error"],
            "signals": [],
        }

    score = 0
    signals = []

    # --- Признак 1: burstiness (сильный, вес 35) ---
    # human: 0.39–0.62, ai: 0.32–0.46. Порог 0.48.
    burst = metrics.get("burstiness")
    if burst is not None and burst < 0.48:
        # чем ниже burst, тем ближе к максимуму
        weight = min((0.48 - burst) / 0.16, 1.0) * 35
        score += weight
        signals.append(f"низкая рваность текста (burstiness={burst})")

    # --- Признак 2: msttr (сильный, вес 30) ---
    # human: 0.90–0.96, ai: 0.96–0.99. Порог 0.965.
    msttr = metrics.get("msttr")
    if msttr is not None and msttr > 0.965:
        weight = min((msttr - 0.965) / 0.025, 1.0) * 30
        score += weight
        signals.append(f"высокое лексическое разнообразие (msttr={msttr})")

    # --- Признак 3: avg_word_length (средний, вес 15) ---
    # human: 6.4–7.4, ai: 7.2–7.8. Порог 7.4.
    avg_word = metrics.get("avg_word_length")
    if avg_word is not None and avg_word > 7.4:
        weight = min((avg_word - 7.4) / 0.4, 1.0) * 15
        score += weight
        signals.append(f"длинные слова (avg_word_length={avg_word})")

    # --- Признак 4: avg_sentence_length (слабый, вес 10) ---
    # слабый сигнал, небольшой вклад
    avg_len = metrics.get("avg_sentence_length")
    if avg_len is not None and avg_len > 15:
        weight = min((avg_len - 15) / 5, 1.0) * 10
        score += weight
        signals.append(f"длинные предложения (avg_sentence_length={avg_len})")

    # --- Признак 5: punctuation_density (слабый, вес 10) ---
    # слабый сигнал, небольшой вклад
    punct = metrics.get("punctuation_density")
    if punct is not None and punct < 0.18:
        weight = min((0.18 - punct) / 0.05, 1.0) * 10
        score += weight
        signals.append(f"низкая плотность пунктуации (punct={punct})")

    score = round(min(score, 100))

    # --- Статус по порогам из ЛР №1 ---
    if score < 30:
        status = "Оригинально"
    elif score < 70:
        status = "Подозрительно"
    else:
        status = "ИИ-текст"

    # --- Пояснение ---
    if signals:
        explanation = "Сработали признаки: " + "; ".join(signals) + "."
    else:
        explanation = "Явных признаков ИИ-текста не обнаружено."

    return {
        "score": score,
        "status": status,
        "explanation": explanation,
        "signals": signals,
    }