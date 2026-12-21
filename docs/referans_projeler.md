# Acconeer Radarıyla Yapılmış Projelerin Yazılım Mimarileri

*21 Aralık 2026. Kodları incelenen (git clone) ve dokümanı okunan projeler. Doğrulanamayan bilgiler belirtildi.*

## 1. RespiRadar – HackMIT 2026 (A121, SparkFun XM125) ⭐ en yakın örnek
https://github.com/jpetkauskas/RespiRadar

- **Donanım:** SparkFun XM125 (CH340 USB-seri). Exploration Server firmware, host PC/Mac'te Python.
- **Mimari:**
  ```
  sources.py   SerialSource | ReplaySource(.h5) | Simulator  → hepsi Frame üretir
  presence.py  intra/inter skorlar (gürültüye normalize) → kişi var mı, hangi mesafede
  breathing.py sweep ortalaması → faz → unwrap → mm → birkaç hücreyi güce göre ağırlıklı birleştir
               → bant geçiren → PSD → nefes/dk + durum makinesi
  gui.py       pyqtgraph pano;  server.py + static/  tarayıcı panosu
  datalog.py   etiketli H5 kaydı + data/sessions.csv + Enter ile zaman işaretleri
  ml_pipeline.py / detectors/ / evaluation.py   apne tespiti, kişiye göre ayırma, karşılaştırma
  tests/       Acconeer'in örnek kayıtlarıyla replay testleri
  ```
- **Önemli bulgu (veri hızı):** Kare maliyeti num_points × sweeps × 4 bayt × 10 bit × frame_rate. Kartları 230400 baud'da kararlı çalıştığı için 20 Hz × 8 sweep (21 nokta) kullanmışlar. Acconeer'in varsayılan 2 Mbps'i o kartta bozuk veri üretmiş.
- **Doğruluk:** Acconeer'in kayıtlı oturumunda Acconeer uygulaması ort. 18.36, RespiRadar 18.57 nefes/dk.
- **Bizim için:** Veri kaynağı soyutlaması, durum makinesi, H5 + sessions.csv + Enter işaretleri ve replay testleri birebir uygun. **Karar 7, 9, 13, 15 bununla örtüşüyor.**

## 2. Chalmers RaspberryPiRadarProgram – lisans tezi 2019 (A111)
https://github.com/Kandidatarbete-Chalmers-MCCX02-19-06/RaspberryPiRadarProgram

- **Donanım:** A111 + XR112 + XC112, Raspberry Pi 3B+ (SPI üzerinden, Pi'de sunucu).
- **Mimari:** `main.py` (iş parçacıklarını başlatır) → `data_acquisition_module.py` (en yüksek tepeyi izler, fazdan bağıl hareket) → `signal_processing_module.py` (solunum: Schmitt tetikleyici, kalp: FFT) → `bluetooth_server_module.py` (7 telefona kadar Android uygulamasına gönderim). Sonradan analiz için MATLAB.
- **Bildirilen sorunlar:** Exploration Tool sürüm bağımlılığı. Bluetooth ile GPIO'nun aynı UART'ı paylaşması.
- **Bizim için:** İş parçacıklı veri alma → işleme → sunum ayrımı (Karar 14).

## 3. Lund Üniversitesi – Gromert, kalp atışı tezi (A121 prototipi)
https://lup.lub.lu.se/student-papers/record/9094792

- **Donanım:** A121 prototipi (XR112) + XC112 + Raspberry Pi 3B, 30 Hz. Referans: Arduino + AD8232 EKG.
- **Ayarlar:** HWAAS 16, 1 sweep/kare, start 70, 64 nokta, step 8.
- **Zincir:** en yüksek varyanslı mesafe → zaman damgası düzeltme → unwrap → FFT ile tepe → Bessel bant geçiren (ileri-geri) → minimum dedektörü veya RNN.
- **Yazılım:** Exploration Tool ile kayıt, Bash ile EKG ve radar kaydını aynı anda başlatma, Jupyter'de analiz.
- **Not:** Bu tezde "2× gürültü tabanı / ikinci tepe < %30" maskesi **yok**.
- **Bizim için:** Offline analiz laptopta (Karar 2) ve referansla zaman hizalama sorunu (Karar 16).

## 4. Burgos Üniversitesi – RadarWave (A111, malzeme sınıflandırma)
https://github.com/mecyc/TFG_RADAR_60GHZ

- **Donanım:** A111 + XR112, Raspberry Pi 4.
- **Akış:** Kayıt (`LecturasRadar.ipynb`) → `.npy` veri seti → RF / SVM (GridSearchCV) / k-NN / auto-sklearn / TabPFN → masaüstü uygulaması (k-NN modeli `.pkl`).
- **Sonuçlar:** RF %86.3, k-NN %87.7, SVM %84.7, auto-sklearn %88, TabPFN %90.
- **Bizim için:** Klasik ML'in bu sensörde makul sonuç verdiğini gösteriyor ve aynı model ailesini kullanıyor (Karar 12).

## 5. DynamicDevices xm125-radar-monitor (XM125, I2C, Rust) – alternatif mimari
https://github.com/DynamicDevices/xm125-radar-monitor

- **Mimari:** Modül içinde Acconeer'in I2C uygulaması çalışıyor. Host ARM64 Linux'ta register okuyor (adres 0x52, bootloader 0x48). Reset, interrupt, wake ve boot için 4 GPIO kullanılıyor, firmware `stm32flash` ile güncelleniyor.
- **Durum:** Varlık modu doğrulanmış. Solunum modu "test edilmedi".
- **Bizim için:** Ham IQ vermediği için reddedildi (Karar 1), ama ürünleşme aşaması için referans.

## 6. Diğer
- **Acconeer Breathing referans uygulaması:** presence ile mesafe → zaman serisi → bant geçiren → PSD. `examples/a121/algo/breathing/`
- **Waveshare A121 modülü:** Pi + I2C firmware; `ref_app_breathing` ve `example_detector_presence_with_iq_data_print` örnekleri.
- **Kaunas Teknoloji Üniversitesi (Dailidėnas vd., Biomdlore 2023 özeti):** 5 adet A121 ile dizi kurulumu, fazdan solunum ve kalp atışı. Yalnızca bildiri özeti incelendi.
- **Lambrecht vd. (2025), arXiv 2504.03772:** 802.15.4z IR-UWB CIR verisinden CNN ve kural tabanlı solunum hızı. Acconeer değil, baseline yöntemleri için kaynak.

## Ortak mimari kalıbı
```
Sensör → (modül firmware) → seri/SPI → [veri alma] → kuyruk → [varlık + hücre seçimi] → [faz → filtre → PSD]
       → [özellik + model] → [pano / uygulama]           +  kayıt (H5/npy) → offline analiz (Jupyter/MATLAB)
```
