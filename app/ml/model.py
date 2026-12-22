import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_DIR = "models/rubert_ai"
_tok = None
_model = None


def _load():
    global _tok, _model
    if _model is None:
        _tok = AutoTokenizer.from_pretrained(MODEL_DIR)
        _model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR)
        _model.eval()
    return _tok, _model


def predict_ai_model(text: str) -> dict:
    tok, model = _load()
    b = tok(text, truncation=True, max_length=512, return_tensors="pt")
    with torch.no_grad():
        logits = model(**b).logits[0]
    prob_ai = torch.softmax(logits, dim=-1)[1].item()
    score = round(prob_ai * 100, 1)
    if score < 30:
        status = "Оригинально"
    elif score <= 70:
        status = "Подозрительно"
    else:
        status = "ИИ-текст"
    return {
        "score": score,
        "status": status,
        "signals": [f"rubert-tiny2: P(ИИ)={prob_ai:.3f}"],
        "explanation": f"Классификатор rubert-tiny2 оценил вероятность ИИ как {prob_ai:.1%}.",
        "model_used": "rubert-tiny2",
    }