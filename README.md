# Radar ile Temassız Solunum Takibi ve Hareket Durumu Analizi

TÜBİTAK 2209-A · Bursa Teknik Üniversitesi

Acconeer XE125 (A121, 60 GHz, exploration server) + Raspberry Pi 5.
Ortam durumu (boş / hareketsiz / hareketli) ve solunum hızı (nefes/dk).

## Kurulum

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Port adı: Linux'ta `/dev/ttyUSB0`, Windows'ta `COM3` gibi.

## Test

```bash
python -m pytest -q                        # radar ve kayıt testleri atlanır
python -m pytest -q --radar-port COM3      # gerçek kartla (ya da RADAR_PORT değişkeni)
```

Kayıt testleri `data/metadata.csv` ve `data/raw/` dosyaları varsa çalışır.

## Komutlar

```bash
python -m radar.check_connection --port COM3 --compare
python -m radar.recorder --port COM3 --subject none --scenario empty --distance 0.8 --seconds 60
python -m radar.recorder --port COM3 --subject s01 --scenario still --distance 0.8 --polar-file <dosya>
python -m ml.dataset
python -m ml.train
python -m ml.evaluate_breathing --polar-dir data/polar
python -m realtime.app --source serial:COM3 --model models/classifier.joblib
python -m realtime.app --source data/raw/<kayit>.h5
```

Pano: `http://<cihaz-ip>:8050`

Kayıtta: geri sayımdan sonra göğse 3 kez hafifçe vurun; hareket başlayınca ve bitince Enter'a basın.

## Veri

`data/raw/` ve `data/polar/` git'e eklenmez. Katılımcılar kodla (`s01`, ...) kaydedilir.
Acconeer SDK ve firmware dosyaları repoya eklenmez.
