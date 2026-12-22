import sys
from app.analysis.metrics import split_sentences

sys.stdout.reconfigure(encoding="utf-8")

t = "Точность 2.5 процента. И.И. Иванов и т.д. проверили работу. Всё готово!"
parts = split_sentences(t)

with open("check_split_out.txt", "w", encoding="utf-8") as f:
    for s in parts:
        f.write(s + "\n")
    f.write(f"Предложений: {len(parts)}\n")

print("Предложений:", len(parts))
print("Смотри check_split_out.txt")