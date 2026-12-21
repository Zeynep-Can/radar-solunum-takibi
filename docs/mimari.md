# Sistem Mimarisi ve Veri Akışı

*21 Aralık 2026. Bu dokümandaki her karar Zeynep Can'ın onayıyla verildi (bkz. Bölüm 1). "Açık" diye işaretlenenler henüz karar verilmemiş konular.*

---

## 1. Verilen kararlar

| # | Konu | Karar |
|---|---|---|
| 1 | Radar–Pi bağlantısı | **USB-C + Exploration Server firmware.** Ham IQ Pi'ye gelir, işleme Pi'de Python ile yapılır |
| 2 | İşlem yeri | **Veri toplama Pi'de, analiz ve eğitim laptopta.** Son model Pi'ye taşınır |
| 3 | Pi kullanımı | **Headless (SSH)** |
| 4 | Veri hızı | **Önce test, sonra karar.** Kart gelince 16 ve 8 sweep denenir, frame_delayed sayısına göre seçilir |
| 5 | Senaryo | **Masada oturan kişi** |
| 6 | Referans | **Polar H10** (ivme ölçerden solunum). Laboratuvardan ödünç alınacak |
| 7 | Etiketleme | **Kayıt etiketi + zaman işaretleri** (Enter ile) |
| 8 | Göğüs hücresi | **Kendi intra/inter varlık skorlarımız.** Spektral kalite kontrolü ve insan dışı hareketlere karşı mesafeye özel uyarlamalı eşik |
| 9 | Hücre birleştirme | **Komşu hücreler, solunum bandı PSD gücüyle ağırlıklı.** Ağırlıklandırma faz üzerinde değil, yer değiştirme sinyalleri üzerinde. Tek hücre yöntemiyle ablasyon karşılaştırması yapılacak |
| 10 | Pencere | **20 sn pencere, 10 sn'de bir güncelleme** (Acconeer referans uygulamasıyla aynı) |
| 11 | Sınıflar | **Boş / hareketsiz / hareketli.** Konuşma ve apne gelecek çalışmaya bırakıldı |
| 12 | Modeller | **RF, SVM, k-NN** + Acconeer tipi eşik yöntemi + Lambrecht vd. (2025) kural tabanlı solunum yöntemleri (baseline). **Kişi dışarıda bırakılarak test (LOSO)** |
| 13 | Arayüz | **Web panosu (Plotly Dash)**, laptoptan veya telefondan tarayıcıyla izlenir |
| 14 | Yazılım yapısı | **Üç katman + kuyruk** (veri alma → işleme → pano) |
| 15 | Veri kaynağı | **Ortak arayüz:** canlı radar, kayıtlı dosya ve simülatör aynı biçimde veri verir |
| 16 | H10 senkronu | **Telefon uygulamasıyla kayıt** (Polar Sensor Logger). Hizalama için **göğse 3 vuruş + saat** |
| 17 | Veri saklama | **Google Drive** |
| 18 | UWB | **Araştırmacılardan ödünç UWB radar gelirse** kapsam genişler, gelmezse A121 ile devam edilir |
| 19 | Takvim | **Bitiş Şubat 2027 sonu.** Önceliklendirme + paralel çalışma |
| 20 | Ekip | **Zeynep:** yönetim, Pi–XE125 entegrasyonu, veri toplama yazılımı, HDF5, varlık skorları, hücre seçimi, arayüz. **Sude:** sinyal işleme zinciri, özellikler, ML ve baseline'lar. **İkisi birlikte:** veri toplama oturumları, gönüllüler, referans. **Esat Hoca:** yöntem, etik, değerlendirme |
| 21 | Etik | **Bilgilendirilmiş onam formu** hazırlanacak (`docs/onam_formu.md`) |

---

## 2. Fiziksel bağlantı ve pinler

```
 ┌──────────────── XE125 ────────────────┐         USB-C ↔ USB-A kablo        ┌──────── Raspberry Pi 5 (4 GB) ────────┐
 │ ┌──────── XM125 ────────┐             │  ───────────────────────────────▶  │  /dev/ttyUSB0 (Enhanced port)         │
 │ │ A121 ──SPI──▶ STM32L431│──UART──▶ CP2105 ── USB1 (J1)                    │  Güç: resmi 27 W USB-C adaptör        │
 │ │  ENABLE, INTERRUPT     │  RTS/CTS    │                                    │  Ağ: Wi-Fi / Ethernet                 │
 │ └────────────────────────┘             │                                    └──────────────┬────────────────────────┘
 │ Güç: USB 5V → U4 3.3V LDO → U5 1.8V LDO│                                                   │ SSH, scp, Dash :8050
 │ SW3 = INT (dahili LDO), LED D4+D8 yanar│                                    ┌──────────────▼────────────────────────┐
 └────────────────────────────────────────┘                                    │  Laptop (analiz, eğitim, pano izleme) │
                                                                               └──────────────▲────────────────────────┘
 Polar H10 (göğüs bandı) ──Bluetooth──▶ Telefon (Polar Sensor Logger) ──CSV──▶ Google Drive ──┘
```

**Pin kullanımı:**
- **Pi tarafında hiçbir GPIO pini kullanılmıyor.** Tek bağlantı USB kablosu: hem güç hem veri.
- **XE125 J2 header (2×10):** kullanılmıyor. Yalnızca gelecekte I2C uygulaması denenirse gerekir (SDA 17, SCL 19, MCU_INT 7, WAKE_UP 5, NRESET 16, GND 10/14). Seviyeler VIN_MISC = 3.3 V, Pi ile uyumlu.
- **J6 (SWD) ve J8 (güç header):** kullanılmıyor.
- **SW1 (DFU/BOOT0) ve SW2 (RESET):** yalnızca firmware yüklerken. Sıra: DFU basılı → RESET bas/bırak → DFU bırak.
- **A121 ↔ STM32 arasındaki SPI, ENABLE ve INTERRUPT** modülün içinde. Bunları exploration server firmware yönetiyor, bize erişim gerekmiyor.

---

## 3. Uçtan uca veri akışı

Adım adım tablo (ne nereden nereye gidiyor, hangi fonksiyon, hangi sıklık, ne kadar hesap): **[`docs/veri_akisi.md`](veri_akisi.md)**

Özet: **L0** A121 → **L1** STM32 (IQ kare) → **L2** USB seri → **L3** veri alma iş parçacığı → kuyruk → **L4** işleme (4a tampon, 4b varlık skorları, 4f sınıflandırma, 4c durum, 4d segment, 4e solunum) → **L5** Dash panosu ve **L6** log. Offline akış laptopta **R0–R6** adımları.

---

## 4. Kod yapısı

```
config.py                    tüm ayarlar (tek kaynak), K-numaralarıyla
radar/
  frame.py                   Frame: her katmanın aldığı veri sözleşmesi
  sources.py                 SerialSource | ReplaySource(.h5/.npz) | SimSource  → hepsi Frame   [Z]
  recorder.py                H5 + metadata.csv + Enter işaretleri + geri sayım/3 vuruş         [Z]
  check_connection.py        ilk bağlantı testi + 16/8 sweep karşılaştırması (K4)               [Z]
processing/
  engine.py                  L4 motoru: canlı ve offline AYNI kod                               [Z]
  presence.py                intra/inter skorlar, gürültü normalizasyonu                        [Z]
  segment.py                 göğüs segmenti, vantilatör filtresi, boş oda eşiği                 [Z]
  state.py                   durum makinesi                                                      [Z]
  breathing.py               faz→mm, filtre, PSD, kalite kontrolü, ağırlıklı birleştirme        [S]
  features.py                pencere özellikleri (canlı = eğitim)                               [S]
reference/
  polar.py                   Polar Sensor Logger ACC → nefes/dk                                 [S]
  sync.py                    3 vuruş ile hizalama                                               [S]
ml/
  baselines.py               eşik sınıflandırıcı + kural tabanlı solunum yöntemleri             [S]
  dataset.py                 kayıtlar → özellik tablosu                                          [S]
  train.py                   LOSO: eşik / RF / SVM / k-NN → model.joblib                        [S]
  evaluate_breathing.py      MAE/RMSE + ablasyon                                                 [S]
realtime/
  pipeline.py                iş parçacıkları + kuyruk + SharedState                             [Z]
  dashboard.py               Dash panosu                                                          [Z]
  app.py                     Pi'deki giriş noktası                                                [Z]
tests/test_pipeline_steps.py veri akışının her adımı için test (18 test, radar gerekmez)
```
[Z] = Zeynep, [S] = Sude. Bütün modüllerin ilk sürümü yazıldı ve simülatörle test edildi. Sorumlu kişi kendi modülünü gerçek veriyle ayarlayıp geliştirecek.

---

## 5. Takvim (22 Aralık 2026 → 28 Şubat 2027)

Radar sipariş edildi (e-komponent, 7–10 iş günü), ocak başında gelmesi bekleniyor. Ocaktaki final sınavları takvimi sıkıştırabilir.

| Hafta | Tarih | Zeynep | Sude | Birlikte / diğer |
|---|---|---|---|---|
| 1 | 22–28 Ara | Kodu kur ve oku; `realtime.app --source sim` ile panoyu çalıştır; `radar/`, `processing/presence.py`, `segment.py` | `breathing.py`, `features.py`'yi oku; Acconeer örnek kayıtlarıyla dene; Lambrecht tanımlarını `ml/baselines.py` ile karşılaştır | Onam formu → hoca. H10 için laboratuvara sor |
| 2 | 29 Ara–4 Oca | Pi OS + SSH + `requirements.txt` kurulumu, `pytest` Pi'de geçsin | `polar.py`'yi gerçek bir Polar Sensor Logger dosyasıyla doğrula | — |
| 3 | 5–11 Oca | **Radar geldi:** flash, `check_connection`, 16 vs 8 sweep testi → **konfigürasyon dondurulur** | İlk gerçek kayıtlarla zincir | İlk pilot kayıt (ekip) |
| 4–6 | 12 Oca–1 Şub | Kayıt aracı ve pano iskeleti | Zincir ayarı, özellikler | **Veri toplama: 5+ gönüllü**, 3 senaryo, H10 ile |
| 7–8 | 2–15 Şub | `pipeline.py` + Dash, modeli Pi'ye taşıma | LOSO eğitim, baseline'lar, metrikler | — |
| 9 | 16–22 Şub | Canlı testler: gecikme, CPU, kare kaybı | Ablasyon (zaman kalırsa) | Demo provası |
| 10 | 23–28 Şub | Rapor, demo videosu | Rapor (yöntem + sonuçlar) | **Teslim** |

**Öncelik sırası (Karar 19):**
1. **Çekirdek:** veri toplama + H10 referansı, solunum zinciri (MAE), 3 sınıflı RF/SVM, canlı Dash demo
2. **Önemli:** baseline karşılaştırmaları, k-NN, tek hücre / çok hücre ablasyonu
3. **Zaman kalırsa:** pencere uzunluğu deneyleri, uyarlamalı eşik ayarı, UWB radar (ödünç gelirse)

---

## 6. Açık konular

| Konu | Durum |
|---|---|
| Durum sınıflandırmasının güncelleme sıklığı | Kodda 6 sn pencere, 1 sn güncelleme (`ClassifierSettings`). Onay bekliyor |
| Vantilatör filtresi oranı (`human_intra_ratio` = 1.05) | Simülasyonla seçildi; Hafta 3'te gerçek veriyle ayarlanacak |
| Polar Sensor Logger dosya biçimi | Ayrıştırıcı esnek yazıldı; ilk gerçek dosyayla doğrulanacak |
| Spektral kalite maskesi eşikleri (2× gürültü, ikinci tepe < %30) | Kaynak doğrulanmalı. İncelenen Lund A121 tezinde (Gromert) bu maskeler **yok**. Kaynak bulunamazsa eşikleri kendi verimizden belirleyeceğiz |
| A121 bant genişliği ve başlıktaki "UWB" ifadesi | A121 datasheet'i + hoca |
| Lisans 2(vii): Acconeer uygulamasıyla karşılaştırmanın yayınlanması | Hoca |
| Etik kurul gerekli mi | Onam formu ile birlikte hocaya sorulacak |
| 16 sweep mi 8 sweep mi | Hafta 3'teki testle belirlenecek |
