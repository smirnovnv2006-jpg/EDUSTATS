import csv
import random

import torch
from sklearn.metrics import classification_report, f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

random.seed(42)
torch.manual_seed(42)


def load(path):
    texts, labels = [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            texts.append(row["text"])
            labels.append(1 if row["label"] == "ai" else 0)
    return texts, labels


train_texts, train_labels = load("data/dataset/train.csv")
eval_texts, eval_labels = load("data/dataset/eval.csv")

NAME = "cointegrated/rubert-tiny2"
tok = AutoTokenizer.from_pretrained(NAME)
model = AutoModelForSequenceClassification.from_pretrained(NAME, num_labels=2)


def enc(texts):
    return tok(texts, truncation=True, max_length=512, padding=True, return_tensors="pt")


opt = torch.optim.AdamW(model.parameters(), lr=2e-5)
order = list(range(len(train_texts)))

for epoch in range(10):
    random.shuffle(order)
    total, nb = 0.0, 0
    for start in range(0, len(order), 8):
        batch = order[start:start + 8]
        b = enc([train_texts[i] for i in batch])
        y = torch.tensor([train_labels[i] for i in batch])
        opt.zero_grad()
        loss = model(**b, labels=y).loss
        loss.backward()
        opt.step()
        total += loss.item()
        nb += 1
    print(f"epoch {epoch + 1}: loss {total / nb:.3f}")

model.eval()
preds = []
with torch.no_grad():
    for start in range(0, len(eval_texts), 8):
        b = enc(eval_texts[start:start + 8])
        preds.extend(model(**b).logits.argmax(-1).tolist())

print("F1:", round(f1_score(eval_labels, preds), 3))
print(classification_report(eval_labels, preds, target_names=["human", "ai"]))
model.save_pretrained("models/rubert_ai")
tok.save_pretrained("models/rubert_ai")
print("Сохранено в models/rubert_ai")