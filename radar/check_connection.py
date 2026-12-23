from __future__ import annotations

import argparse
import sys
import time

from config import RadarSettings
from radar.sources import SerialSource


def run(port: str, sweeps: int, seconds: float) -> dict:
    s = RadarSettings(sweeps_per_frame=sweeps)
    src = SerialSource(port=port, settings=s, max_frames=int(seconds * s.frame_rate_hz))
    try:
        src.open()
    except Exception as e:
        print(f"HATA: bağlanılamadı ({e}).\n- Kablo takılı mı, exploration server yüklü mü?\n"
              "- Linux'ta /dev/ttyUSB0 ve /dev/ttyUSB1'i dene (XE125 iki port açar, 'Enhanced' olanı).")
        sys.exit(1)
    print("Sunucu:", src.client.server_info)
    n = sat = dly = cal = 0
    t0 = time.monotonic()
    for f in src:
        n += 1
        sat += f.saturated
        dly += f.delayed
        cal += f.calib_needed
    el = time.monotonic() - t0
    return {"sweeps": sweeps, "frames": n, "rate_hz": n / el, "link_%": s.link_usage() * 100,
            "saturated": sat, "delayed": dly, "calib": cal}


def main() -> int:
    p = argparse.ArgumentParser(description="XE125 bağlantısını ve seri port hızını gerçek kart üzerinde test eder.")
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--sweeps", type=int, default=16)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    rows = [run(a.port, sw, 30 if a.compare else a.seconds) for sw in ((16, 8) if a.compare else (a.sweeps,))]
    print(f"{'sweep':>6} {'kare':>6} {'Hz':>6} {'port%':>6} {'sat':>4} {'gecikme':>8} {'kalib':>6}")
    for r in rows:
        print(f"{r['sweeps']:>6} {r['frames']:>6} {r['rate_hz']:>6.1f} {r['link_%']:>6.0f} "
              f"{r['saturated']:>4} {r['delayed']:>8} {r['calib']:>6}")
    print("Karar kuralı: gecikme = 0 olan en yüksek sweep sayısını seç → config.py RadarSettings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
