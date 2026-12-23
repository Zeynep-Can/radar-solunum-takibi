from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from config import DEFAULT, AppSettings
from ml.baselines import ThresholdClassifier
from radar.sources import is_serial_spec, open_source
from realtime.dashboard import build_app
from realtime.pipeline import start

ROOT = Path(__file__).resolve().parents[1]
THREAD_STOP_TIMEOUT_S = 5.0


def source_spec(value: str) -> str:
    if is_serial_spec(value) or value.lower().endswith(".h5"):
        return value
    raise argparse.ArgumentTypeError("'serial', 'serial:PORT' ya da bir .h5 kayıt yolu olmalı")


def parse_args():
    p = argparse.ArgumentParser(description="Canlı solunum takibi panosunu başlatır.")
    p.add_argument("--source", required=True, type=source_spec, help="serial[:PORT] ya da .h5 kayıt yolu")
    p.add_argument("--model", default=None, help="ml/train.py çıktısı; verilmezse eşik yöntemi")
    p.add_argument("--port", type=int, default=DEFAULT.dashboard_port, help="pano portu")
    return p.parse_args()


def settings_for(source) -> AppSettings:
    return replace(DEFAULT, radar=source.settings)


def shutdown(source, shared, acquisition, processing) -> None:
    shared.running = False
    acquisition.join(THREAD_STOP_TIMEOUT_S)
    processing.join(THREAD_STOP_TIMEOUT_S)
    if hasattr(source, "close"):
        source.close()


def main():
    a = parse_args()
    if a.model:
        from ml.train import load_classifier

        clf = load_classifier(a.model)
    else:
        clf = ThresholdClassifier()
    src = open_source(a.source, realtime=True)
    settings = settings_for(src)
    log = ROOT / "results" / f"live_{datetime.now():%Y%m%d-%H%M%S}.csv"
    shared, acquisition, processing = start(src, clf, settings, log)
    print(f"Pano: http://0.0.0.0:{a.port}  |  log: {log}")
    try:
        build_app(shared, settings).run(host="0.0.0.0", port=a.port, debug=False)
    except KeyboardInterrupt:
        print("Kapatılıyor.")
    finally:
        shutdown(src, shared, acquisition, processing)


if __name__ == "__main__":
    main()
