"""
ML-модуль на основе ruBERT/DistilBERT.
Модель загружается локально из папки app/ml/model_weights/
(скачивается один раз при установке системы).

Fallback на эвристику при ошибке загрузки модели.
"""
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from pathlib import Path
from app.ml.heuristic import predict_ai  # fallback

MODEL_PATH = Path("app/ml/model_weights/ru_distilbert")

class BertClassifier:
    def __init__(self):
        self.device = torch.device("cpu")  # CON-005: только CPU
        self.model = None
        self.tokenizer = None
        self._load_model()

    def _load_model(self):
        """Загрузка модели и токенизатора из локальной папки."""
        try:
            if not MODEL_PATH.exists():
                print(f"⚠️ Модель не найдена в {MODEL_PATH}. Используем fallback на эвристику.")
                return
            
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
            self.model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)
            self.model.to(self.device)
            self.model.eval()
            print(f"✅ Модель загружена из {MODEL_PATH}")
        except Exception as e:
            print(f"⚠️ Ошибка загрузки модели: {e}. Используем fallback на эвристику.")
            self.model = None

    def predict(self, text: str, metrics: dict = None) -> dict:
        """
        Предсказание вероятности ИИ.
        Если модель не загружена — fallback на эвристику.
        """
        if self.model is None:
            # Fallback на эвристику
            result = predict_ai(metrics)
            result["model_used"] = "heuristic"
            result["warning"] = "Результат получен эвристическим методом (модель недоступна)"
            return result

        try:
            inputs = self.tokenizer(
                text, 
                return_tensors="pt", 
                truncation=True, 
                max_length=512,
                padding=True
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}
            
            with torch.no_grad():
                outputs = self.model(**inputs)
            
            probabilities = torch.nn.functional.softmax(outputs.logits, dim=-1)
            ai_score = probabilities[0][1].item() * 100  # метка 1 = ИИ
            
            # Статус по порогам
            if ai_score < 30:
                status = "Оригинально"
            elif ai_score < 70:
                status = "Подозрительно"
            else:
                status = "ИИ-текст"
            
            return {
                "score": round(ai_score, 2),
                "status": status,
                "model_used": "rubert",
                "warning": None,
                "signals": [f"ruBERT: вероятность ИИ {ai_score:.1f}%"]
            }
        except Exception as e:
            print(f"⚠️ Ошибка инференса: {e}. Fallback на эвристику.")
            result = predict_ai(metrics)
            result["model_used"] = "heuristic"
            result["warning"] = f"Ошибка модели: {str(e)[:50]}"
            return result

# Глобальный инстанс (загружается один раз при старте сервера)
bert_clf = BertClassifier()