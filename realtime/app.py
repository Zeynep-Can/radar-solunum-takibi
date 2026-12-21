"""Canlı uygulamanın giriş noktası (Pi'de).

    python -m realtime.app --source serial:/dev/ttyUSB0 --model models/classifier.joblib
    python -m realtime.app --source sim                      # radar olmadan (eşik sınıflandırıcıyla)
    python -m realtime.app --source data/raw/x.h5            # kaydı gerçek zamanlı oynat

Sonra laptoptan/telefondan: http://<pi-ip-adresi>:8050
Oturum logu: results/live_<tarih>.csv
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from config import DEFAULT
from ml.baselines import ThresholdClassifier
from radar.sources import open_source
from realtime.dashboard import build_app
from realtime.pipeline import start

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", default="sim")
    p.add_argument("--model", default=None, help="ml/train.py çıktısı; verilmezse eşik yöntemi")
    p.add_argument("--port", type=int, default=DEFAULT.dashboard_port)
    a = p.parse_args()

    if a.model:
        from ml.train import load_classifier

        clf = load_classifier(a.model)
    else:
        clf = ThresholdClassifier()
    src = open_source(a.source, realtime=True)
    log = ROOT / "results" / f"live_{datetime.now():%Y%m%d-%H%M%S}.csv"
    shared, _, _ = start(src, clf, DEFAULT, log)
    print(f"Pano: http://0.0.0.0:{a.port}  |  log: {log}")
    build_app(shared).run(host="0.0.0.0", port=a.port, debug=False)


if __name__ == "__main__":
    main()
