"""Model eğitimi ve kişi dışarıda bırakılarak test (K12) — laptopta çalışır.

    python -m ml.train --features data/features.csv --out models/classifier.joblib

Karşılaştırılanlar: Eşik (baseline), Random Forest, SVM (RBF), k-NN.
Değerlendirme: Leave-One-Subject-Out → her kişi bir kez test, diğerleri eğitim.
Metrikler: accuracy, macro F1, sınıf bazlı precision/recall, confusion matrix.
Kaydedilen model: tüm veriyle yeniden eğitilmiş seçili model + özellik adları + etiketler
→ Pi'ye scp ile kopyalanır (realtime/app.py --model ile yüklenir).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from config import LABELS
from ml.baselines import ThresholdClassifier
from processing.features import FEATURE_NAMES


def models():
    return {
        "threshold": None,
        "random_forest": RandomForestClassifier(n_estimators=200, min_samples_leaf=2, random_state=0),
        "svm": make_pipeline(StandardScaler(), SVC(C=3.0, gamma="scale")),
        "knn": make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=7)),
    }


def loso(df: pd.DataFrame) -> dict:
    X, y, g = df[FEATURE_NAMES].to_numpy(), df.label.to_numpy(), df.subject.to_numpy()
    res = {}
    for name, model in models().items():
        pred = np.empty_like(y)
        for tr, te in LeaveOneGroupOut().split(X, y, g):
            if model is None:
                pred[te] = ThresholdClassifier().predict(X[te])
            else:
                pred[te] = model.fit(X[tr], y[tr]).predict(X[te])
        res[name] = {
            "accuracy": accuracy_score(y, pred),
            "macro_f1": f1_score(y, pred, average="macro"),
            "confusion": confusion_matrix(y, pred, labels=list(LABELS)),
            "report": classification_report(y, pred, labels=list(LABELS), zero_division=0),
        }
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--features", default="data/features.csv")
    p.add_argument("--out", default="models/classifier.joblib")
    p.add_argument("--model", default=None, help="kaydedilecek model (varsayılan: en yüksek macro F1)")
    a = p.parse_args()
    df = pd.read_csv(a.features)
    if df.subject.nunique() < 2:
        raise SystemExit("LOSO için en az 2 farklı kişi gerekli.")
    res = loso(df)
    print(f"{'model':<16}{'acc':>8}{'macroF1':>10}")
    for n, r in res.items():
        print(f"{n:<16}{r['accuracy']:>8.3f}{r['macro_f1']:>10.3f}")
    best = a.model or max((n for n in res if n != "threshold"), key=lambda n: res[n]["macro_f1"])
    print(f"\n== {best} ==\n{res[best]['report']}\nConfusion ({LABELS}):\n{res[best]['confusion']}")
    model = models()[best].fit(df[FEATURE_NAMES].to_numpy(), df.label.to_numpy())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": FEATURE_NAMES, "labels": LABELS, "name": best}, a.out)
    print(f"Kaydedildi: {a.out}")


def load_classifier(path: str):
    """realtime için: özellik vektörü → etiket fonksiyonu."""
    bundle = joblib.load(path)
    if bundle["features"] != FEATURE_NAMES:
        raise ValueError("Modelin özellik listesi koddakiyle aynı değil; modeli yeniden eğit.")
    m = bundle["model"]
    return lambda f: str(m.predict(f.reshape(1, -1))[0])


if __name__ == "__main__":
    main()
