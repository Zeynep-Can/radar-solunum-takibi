# Radar ile Temassız Solunum Takibi ve Hareket Durumu Analizi

TÜBİTAK 2209-A · Bursa Teknik Üniversitesi, Elektrik-Elektronik Mühendisliği
**Yürütücü:** Zeynep Can · **Araştırmacı:** Sude Avşar · **Danışman:** Arş. Gör. Esat Akköse

Acconeer **XE125** (XM125 = A121 60 GHz darbeli koherent radar) + **Raspberry Pi 5** ile:
1. ortamı **boş / hareketsiz kişi / hareketli kişi** olarak sınıflandırma (RF, SVM, k-NN; eşik yöntemi baseline),
2. göğüs hareketinin fazından **solunum hızı** (nefes/dk) ölçme,
3. bunu Pi'de **gerçek zamanlı** çalıştırıp tarayıcıdan izlenen bir **web panosunda** gösterme.

| Doküman | İçerik |
|---|---|
| [`docs/veri_akisi.md`](docs/veri_akisi.md) | **Adım adım veri akışı:** ne nereden nereye gidiyor, hangi pin, nerede ne hesaplanıyor |
| [`docs/mimari.md`](docs/mimari.md) | Verilen 21 karar, kod yapısı, 10 haftalık takvim, açık konular |
| [`docs/referans_projeler.md`](docs/referans_projeler.md) | Bu radarla yapılmış projelerin yazılım mimarileri |
| [`docs/onam_formu.md`](docs/onam_formu.md) | Gönüllü onam formu taslağı |

## Kurulum (laptop veya Pi)

```bash
git clone https://github.com/Zeynep-Can/radar-solunum-takibi.git && cd radar-solunum-takibi
python3 -m venv venv && source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q tests                                 # 18 test geçmeli, radar gerekmez
```

## Radar olmadan dene

```bash
python -m realtime.app --source sim        # sonra tarayıcıda http://localhost:8050
```
Simülatör sırasıyla boş oda (30 sn), oturan kişi (60 sn), hareket (15 sn) ve tekrar oturan kişi (60 sn) üretir. Panoda durum geçişleri ve 15 nefes/dk görünür.

## Kart geldiğinde (Hafta 3)

1. [developer.acconeer.com](https://developer.acconeer.com/home/a121-docs-software/xm125-xe125/) adresinden **XM125 Exploration Server A121**'i indir (repoya **ekleme**, lisans gereği).
2. Kartı USB-C ile bağla. **DFU** basılı tut → **RESET** bas/bırak → **DFU** bırak → `python -m acconeer.exptool.app` → Flash → RESET.
3. Bağlantı ve K4 testi:
   ```bash
   python -m radar.check_connection --compare     # 16 ve 8 sweep; gecikme = 0 olan en yüksek sweep seçilir
   ```
4. `config.py` → `RadarSettings.sweeps_per_frame` güncellenir.

## Veri toplama (Hafta 4–6)

Polar H10'u telefonda (Polar Sensor Logger) **önce** kayda al, sonra:
```bash
python -m radar.recorder --subject none --scenario empty --distance 0.8 --seconds 60      # her oturumun başında
python -m radar.recorder --subject s01 --scenario still  --distance 0.8 --polar-file <dosya>
python -m radar.recorder --subject s01 --scenario moving --distance 0.8 --polar-file <dosya>
```
Geri sayımdan sonra **göğse 3 kez hafifçe vur** (senkron izi). Hareket başlayıp bittiğinde **Enter**'a bas.

## Analiz ve eğitim (laptop)

```bash
python -m ml.dataset                                   # → data/features.csv
python -m ml.train                                     # LOSO tablosu → models/classifier.joblib
python -m ml.evaluate_breathing --polar-dir data/polar # MAE/RMSE + ablasyon
```

## Canlı (Pi)

```bash
python -m realtime.app --source serial:/dev/ttyUSB0 --model models/classifier.joblib
```
Laptop veya telefondan: `http://<pi-ip>:8050`

## Veri ve lisans

- `data/raw/` (H5) git'e eklenmez, **Google Drive**'da paylaşılır. `metadata.csv` ve `markers.csv` repoda tutulur.
- Katılımcılar kodla (`s01`…) kaydedilir. İsim–kod listesi repoda tutulmaz.
- Acconeer SDK ve firmware dosyaları (`*.bin`) lisans gereği repoya eklenmez.
