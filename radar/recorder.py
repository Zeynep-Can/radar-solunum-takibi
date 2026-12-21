"""Etiketli kayıt aracı (K7): H5 dosyası + data/metadata.csv + data/markers.csv.

Kayıt sırasında:
  - İlk 5 sn geri sayım: kişi yerine oturur, sonra göğsüne 3 kez hafifçe vurur (K16 senkron izi).
  - Enter'a her basış bir zaman işareti düşer (ör. hareket başladı / bitti). İsteğe bağlı not yazılabilir.

Örnek:
    python -m radar.recorder --subject s01 --scenario still --distance 0.8 --ref-method polar_h10
    python -m radar.recorder --subject none --scenario empty --distance 0.8 --seconds 60
    python -m radar.recorder --mock ...      # radar olmadan deneme

Polar H10 telefonda (Polar Sensor Logger) kayda ALINMIŞ olmalı; dosya adını --polar-file ile not et.
"""
from __future__ import annotations

import argparse
import csv
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from config import DEFAULT, LABELS, RadarSettings

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
META_CSV = ROOT / "data" / "metadata.csv"
MARK_CSV = ROOT / "data" / "markers.csv"

META_FIELDS = [
    "file", "start_unix", "subject", "scenario", "distance_m", "posture", "ref_method", "ref_bpm",
    "polar_file", "sweeps_per_frame", "frame_rate_hz", "seconds", "frames",
    "saturated", "delayed", "calib_needed", "temp_start_c", "temp_end_c", "notes",
]
MARK_FIELDS = ["file", "t_s", "note"]


def _append(path: Path, fields: list, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerow(row)


class MarkerListener:
    """Ayrı iş parçacığında Enter bekler; her satır = bir zaman işareti."""

    def __init__(self):
        self.t0: float | None = None
        self.marks: list[tuple[float, str]] = []
        self._stop = threading.Event()

    def start(self, t0_monotonic: float):
        self.t0 = t0_monotonic
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            for line in sys.stdin:
                if self._stop.is_set():
                    break
                t = time.monotonic() - self.t0
                self.marks.append((round(t, 2), line.strip()))
                print(f"  ✔ işaret @ {t:.1f} sn {line.strip()}")
        except (OSError, ValueError):   # stdin yoksa (ör. arka planda çalıştırma) işaret alınmaz
            pass

    def stop(self):
        self._stop.set()


def record(subject: str, scenario: str, distance: float, seconds: float, port: str = "/dev/ttyUSB0",
           mock: bool = False, posture: str = "oturuyor", ref_method: str = "", ref_bpm: float | None = None,
           polar_file: str = "", notes: str = "", countdown_s: int = 5,
           settings: RadarSettings = DEFAULT.radar) -> Path:
    from acconeer.exptool import a121

    if scenario not in LABELS:
        raise ValueError(f"senaryo {LABELS} içinden olmalı")
    usage = settings.link_usage()
    print(f"Seri port kullanımı ≈ %{usage * 100:.0f} ({settings.link_bitrate() / 1e6:.2f} Mbit/s)")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RAW_DIR / f"{subject}_{scenario}_{distance:.1f}m_{stamp}.h5"

    client = a121.Client.open(mock=True) if mock else a121.Client.open(serial_port=port)
    client.setup_session(settings.to_sensor_config())

    for k in range(countdown_s, 0, -1):
        print(f"Başlıyor: {k} ...", end="\r", flush=True)
        time.sleep(1)
    print("\nKAYIT BAŞLADI → göğsüne 3 kez hafifçe vur (senkron izi). İşaret için Enter.")

    n_frames = int(seconds * settings.frame_rate_hz)
    flags = {"saturated": 0, "delayed": 0, "calib": 0}
    temps = []
    marks = MarkerListener()
    done = 0
    start_unix = time.time()
    try:
        with a121.H5Recorder(str(out), client):
            client.start_session()
            marks.start(time.monotonic())
            for i in range(n_frames):
                r = client.get_next()
                temps.append(r.temperature)
                flags["saturated"] += bool(r.data_saturated)
                flags["delayed"] += bool(r.frame_delayed)
                flags["calib"] += bool(r.calibration_needed)
                done = i + 1
                if done % int(settings.frame_rate_hz * 10) == 0:
                    print(f"  {done / settings.frame_rate_hz:.0f} sn  bayraklar={flags}")
            client.stop_session()
    except KeyboardInterrupt:
        print("Durduruldu; kaydedilen kısım saklanıyor.")
        try:
            client.stop_session()
        except Exception:  # noqa: BLE001
            pass
    finally:
        marks.stop()
        client.close()

    _append(META_CSV, META_FIELDS, {
        "file": out.name, "start_unix": round(start_unix, 3), "subject": subject, "scenario": scenario,
        "distance_m": distance, "posture": posture, "ref_method": ref_method,
        "ref_bpm": "" if ref_bpm is None else ref_bpm, "polar_file": polar_file,
        "sweeps_per_frame": settings.sweeps_per_frame, "frame_rate_hz": settings.frame_rate_hz,
        "seconds": round(done / settings.frame_rate_hz, 1), "frames": done,
        "saturated": flags["saturated"], "delayed": flags["delayed"], "calib_needed": flags["calib"],
        "temp_start_c": temps[0] if temps else "", "temp_end_c": temps[-1] if temps else "", "notes": notes,
    })
    for t, note in marks.marks:
        _append(MARK_CSV, MARK_FIELDS, {"file": out.name, "t_s": t, "note": note})
    print(f"Bitti: {done} kare, {len(marks.marks)} işaret, bayraklar={flags}")
    if any(flags.values()):
        print("UYARI: bayraklı kareler var; kaydı kontrol et, gerekirse tekrarla.")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--subject", required=True, help="katılımcı kodu (s01…) ya da boş oda için 'none'")
    p.add_argument("--scenario", required=True, choices=LABELS)
    p.add_argument("--distance", type=float, required=True, help="radar–göğüs mesafesi (m)")
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--posture", default="oturuyor")
    p.add_argument("--ref-method", default="polar_h10", help="polar_h10 | metronom | yok")
    p.add_argument("--ref-bpm", type=float, default=None, help="metronom kullanıldıysa hedef nefes/dk")
    p.add_argument("--polar-file", default="", help="telefondaki Polar Sensor Logger dosya adı")
    p.add_argument("--sweeps", type=int, default=DEFAULT.radar.sweeps_per_frame, help="K4 testi: 16 veya 8")
    p.add_argument("--notes", default="")
    a = p.parse_args()
    settings = RadarSettings(sweeps_per_frame=a.sweeps)
    record(a.subject, a.scenario, a.distance, a.seconds, a.port, a.mock, a.posture, a.ref_method,
           a.ref_bpm, a.polar_file, a.notes, settings=settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
