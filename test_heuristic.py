# test_heuristic.py
import sys
sys.stdout.reconfigure(encoding="utf-8")

from pathlib import Path
from app.analysis.metrics import compute_metrics
from app.ml.heuristic import predict_ai

SAMPLES_DIR = Path("data/samples")

print(f"{'файл':<15} | {'score':>5} | {'статус':<15} | сигналы")
print("-" * 100)

for file in sorted(SAMPLES_DIR.glob("*.txt")):
    text = file.read_text(encoding="utf-8")
    m = compute_metrics(text)
    r = predict_ai(m)
    signals_short = ", ".join(r["signals"]) if r["signals"] else "—"
    print(f"{file.name:<15} | {r['score']:>5} | {r['status']:<15} | {signals_short}")