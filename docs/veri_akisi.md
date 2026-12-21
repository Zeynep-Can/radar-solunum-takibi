# Veri Akışı – Adım Adım (Ne, Nereden, Nereye, Nerede Hesaplanıyor)

*21 Aralık 2026. Her adımın yanında kodda karşılık gelen fonksiyon var. Karar numaraları (K1…K21) `docs/mimari.md`'de.*

```
 FİZİKSEL KATMAN                    PI 5 (canlı, realtime/)                                  LAPTOP (offline, ml/)
 ───────────────                    ────────────────────────                                 ─────────────────────
 L0 A121 ölçer                      L3 AcquisitionThread ──queue──▶ L4 ProcessingThread       R1 Kayıtları yükle
 L1 STM32: IQ kare                     (radar/sources.py)              (processing/engine.py)  R2 Polar H10 + senkron
 L2 UART→CP2105→USB ───────────────▶                                   │                       R3 Pencere + özellik
                                                                       ▼                       R4 LOSO eğitim/test
                                    L5 Dash panosu ◀── SharedState     L6 oturum logu (CSV)     R5 Solunum MAE + ablasyon
                                    (realtime/dashboard.py)                                     R6 model.joblib ──scp──▶ Pi
```

---

## A. Fiziksel bağlantı (pinler)

| Bağlantı | Nereden → nereye | Pin / port | Not |
|---|---|---|---|
| Veri + güç | XE125 **USB1 (J1, USB-C)** → Pi 5 USB-A | Pi'de `/dev/ttyUSB0` (CP2105 "Enhanced" port) | **Pi'de hiçbir GPIO pini kullanılmıyor** (K1) |
| Radar içi | A121 ↔ STM32L431 | SPI + ENABLE + INTERRUPT (modül içinde) | Exploration server yönetir, erişmiyoruz |
| Modül → USB | STM32 UART (RTS/CTS) → CP2105 | — | En fazla 2 Mbaud |
| Kart gücü | USB 5V → U4 (3.3 V) → U5 (1.8 V) | SW3 = INT, LED D4 + D8 yanar | |
| Firmware yükleme | SW1 (DFU/BOOT0) + SW2 (RESET) | — | DFU basılı → RESET bas/bırak → DFU bırak |
| Kullanılmayanlar | J2 (I2C/GPIO), J6 (SWD), J8 (güç header) | — | Ürünleşme için I2C seçeneği: `docs/referans_projeler.md` §5 |
| Pi gücü | Resmi 27 W USB-C adaptör | — | Radar Pi'nin USB'sinden beslenir |
| Pi ↔ Laptop | Wi-Fi / Ethernet | SSH :22, Dash :8050, scp | Headless (K3) |
| Referans | Polar H10 → telefon (Bluetooth) | Polar Sensor Logger → CSV → Google Drive | Pi'ye bağlanmaz (K16) |

---

## B. Canlı akış (Pi) — her kare için

| # | Adım | Nerede | Girdi → Çıktı | Kod | Sıklık | Hesap yükü |
|---|---|---|---|---|---|---|
| L0 | Darbe gönder/al, HWAAS ortalaması | A121 | — → ham örnek | (donanım) | 20 Hz × 16 sweep | — |
| L1 | Ham → karmaşık IQ, bayraklar, sıcaklık, tick | STM32 (exploration server) | ham → `int16` karmaşık **(16, 120)** | (Acconeer RSS) | 20 Hz | — |
| L2 | Seri iletim | UART→USB | 7.68 kB/kare | — | **≈1.54 Mbit/s = 2 Mbaud'un %77'si** | K4: 16/8 sweep testi `radar/check_connection.py --compare` |
| L3 | Kareyi al, `Frame`'e çevir, kuyruğa koy | Pi, **AcquisitionThread** | `Result` → `Frame(iq complex64 (16,120), t, flags)` | `radar/sources.py: SerialSource.__iter__` → `realtime/pipeline.py: AcquisitionThread` | 20 Hz | ihmal edilebilir |
| L3' | (Kayıt modunda) H5'e yaz | Pi | `Result` → `data/raw/*.h5` + `metadata.csv` + `markers.csv` | `radar/recorder.py: record` | 20 Hz | disk ≈ 550 kB/sn |
| L4a | Sweep ortalaması → halka tampon | Pi, **ProcessingThread** | `(16,120)` → `(120,)`; tampon `(400,120)` = son 20 sn | `Frame.mean_sweep`, `Engine.step` | 20 Hz | ≈0.8 MB bellek |
| L4b | Varlık skorları (intra/inter, gürültüye normalize) | Pi | `(16,120)` → derinlik skorları `(120,)` ×2, çıktı skorları | `processing/presence.py: PresenceDetector.update` | 20 Hz | O(16·120) |
| L4f | Özellik çıkar → sınıflandır | Pi | son 6 sn: mean sweeps `(120,120)` + skor geçmişi → 12 özellik → `empty/still/moving` | `processing/features.py: window_features` → model | **1 sn'de bir (ONAY BEKLİYOR)** | < 5 ms |
| L4c | Durum makinesi | Pi | etiket → `NO_PRESENCE / DETERMINE_DISTANCE / ESTIMATE_BREATHING / MOVING` | `processing/state.py: StateMachine.on_label` | etiket geldikçe | — |
| L4d | Göğüs segmenti (K8 1. aşama) | Pi | 6 sn boyunca varlık mesafesi → alçak geçiren → merkez ± 1 → **3 hücre**; vantilatör filtresi (intra oranı) | `processing/segment.py: SegmentSelector.update` | DETERMINE_DISTANCE'ta her kare | O(120) |
| L4e | Solunum hızı (K8 2. aşama + K9 + K10) | Pi | tampon `(400,120)` + segment → her hücre: faz→unwrap→mm→bant geçiren 0.1–0.6 Hz→PSD→kalite kontrolü → **PSD gücüyle ağırlıklı birleştirme** → tepe+interpolasyon → **nefes/dk** | `processing/breathing.py: estimate` | **10 sn'de bir, 20 sn pencere** | 3×400 örnek, birkaç ms |
| L5 | Pano | Pi'de Dash sunucusu → tarayıcı | `SharedState` → durum, sınıf, nefes/dk, göğüs hareketi, skorlar, kare kaybı, gecikme | `realtime/dashboard.py` | 1 sn | tarayıcıda çizim |
| L6 | Oturum logu | Pi | sonuçlar → `results/live_<tarih>.csv` | `realtime/pipeline.py: ProcessingThread` | sonuç başına | — |

**Kuyruk kuralı:** Canlı radarda kuyruk dolarsa en eski kare atılır ve `dropped` sayacı artar. Dosya veya simülatör okunurken kare atılmaz, kuyruk boşalana kadar beklenir.

**Bayraklar:** `saturated` → `receiver_gain` düşür. `delayed` → sweep veya nokta sayısını azalt (K4). `calib_needed` → yeniden bağlan (sıcaklık 15 °C'den fazla değişmiş).

---

## C. Offline akış (laptop)

| # | Adım | Girdi → Çıktı | Kod | Sorumlu |
|---|---|---|---|---|
| R0 | Pi → Drive → laptop | `data/raw/*.h5`, `metadata.csv`, `markers.csv` + telefondan Polar CSV | (scp / Drive) | Zeynep |
| R1 | Kaydı oku | `.h5` → `Frame` dizisi (canlıdakiyle aynı sözleşme) | `radar/sources.py: ReplaySource` | — |
| R2 | Referans + senkron | Polar ACC CSV → PCA → bant geçiren → nefes/dk. İlk 3 vuruş ile ofset bulunur | `reference/polar.py`, `reference/sync.py: offset_s` | Sude |
| R3 | Veri seti | Kareler → **canlıdakiyle aynı** presence + `window_features` → satır/pencere. Etiket: senaryo + işaret aralıkları; sınırdaki pencereler atılır | `ml/dataset.py` → `data/features.csv` | Sude |
| R4 | Sınıflandırma (K12) | Eşik / RF / SVM / k-NN, **kişi dışarıda bırakılarak test** → accuracy, macro F1, confusion | `ml/train.py` → `models/classifier.joblib` | Sude |
| R5 | Solunum değerlendirmesi + ablasyon | still kayıtları, 20 sn pencere/10 sn adım: ağırlıklı ↔ tek hücre ↔ 3 kural tabanlı yöntem; MAE, RMSE | `ml/evaluate_breathing.py` | Sude |
| R6 | Modeli Pi'ye taşı | `classifier.joblib` → Pi → `python -m realtime.app --model …` | `ml/train.py: load_classifier` | Zeynep |

**Eğitim/çalışma eşitliği:** Özellikler canlıda ve eğitimde aynı fonksiyonla (`window_features`) ve aynı pencere ayarlarıyla hesaplanır. Model dosyası özellik listesini taşır, kod ile uyuşmazsa yüklenmez.

---

## D. Ayarların tek kaynağı

Tüm sayılar `config.py`'de: `RadarSettings` (L0–L2), `PresenceSettings` (L4b), `SegmentSettings` (L4d), `BreathingSettings` (L4e), `ClassifierSettings` (L4f), `StateSettings` (L4c).

## E. Ölçülecek gerçek zamanlılık metrikleri (Hafta 9)

| Metrik | Nereden | Hedef |
|---|---|---|
| Kare kaybı | `SharedState.dropped` + `delayed` | < %1 |
| İşleme gecikmesi | `SharedState.latency_ms` | < 50 ms (1 kare süresi) |
| Solunum güncellemesi | Karar 10 | 10 sn |
| 30 dk kararlılık | oturum logu | çökme yok, bayrak yok |
