import csv
import random
from pathlib import Path

ROOT = Path("data/dataset")
rows = []
for label in ("ai", "human"):
    for p in sorted((ROOT / label).glob("*.txt")):
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1251")
        text = text.strip()
        if len(text) >= 100:
            rows.append({"text": text, "label": label})

seen = set()
unique = []
for r in rows:
    key = " ".join(r["text"].split())
    if key not in seen:
        seen.add(key)
        unique.append(r)
print(f"Дублей удалено: {len(rows) - len(unique)}")
rows = unique

random.Random(42).shuffle(rows)
split = max(1, len(rows) // 5)
train, holdout = rows[split:], rows[:split]

def dump(name, data):
    with open(ROOT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["text", "label"])
        w.writeheader()
        w.writerows(data)

dump("train.csv", train)
dump("eval.csv", holdout)

ai = sum(r["label"] == "ai" for r in rows)
print(f"Всего текстов: {len(rows)} (ai={ai}, human={len(rows) - ai})")
print(f"Обучение: {len(train)}, проверка: {len(holdout)}")