"""Kart geldiğinde ilk çalıştırılacak test (Hafta 3) ve K4 kararı için 16/8 sweep karşılaştırması.

    python -m radar.check_connection                    # /dev/ttyUSB0, 16 sweep
    python -m radar.check_connection --compare          # 16 ve 8 sweep'i 30'ar sn dener, tablo basar
    python -m radar.check_connection --mock             # radar olmadan
"""
from __future__ import annotations

import argparse
import sys
import time

from config import RadarSettings
from radar.sources import SerialSource


def run(port: str, mock: bool, sweeps: int, seconds: float) -> dict:
    s = RadarSettings(sweeps_per_frame=sweeps)
    src = SerialSource(port=port, settings=s, mock=mock, max_frames=int(seconds * s.frame_rate_hz))
    try:
        src.open()
    except Exception as e:  # noqa: BLE001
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
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default="/dev/ttyUSB0")
    p.add_argument("--mock", action="store_true")
    p.add_argument("--sweeps", type=int, default=16)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--compare", action="store_true")
    a = p.parse_args()
    rows = [run(a.port, a.mock, sw, 30 if a.compare else a.seconds) for sw in ((16, 8) if a.compare else (a.sweeps,))]
    print(f"{'sweep':>6} {'kare':>6} {'Hz':>6} {'port%':>6} {'sat':>4} {'gecikme':>8} {'kalib':>6}")
    for r in rows:
        print(f"{r['sweeps']:>6} {r['frames']:>6} {r['rate_hz']:>6.1f} {r['link_%']:>6.0f} "
              f"{r['saturated']:>4} {r['delayed']:>8} {r['calib']:>6}")
    print("Karar kuralı (K4): gecikme = 0 olan en yüksek sweep sayısını seç → config.py RadarSettings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
