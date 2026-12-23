# CLAUDE.md

## Çalışma kuralları
- Kullanıcıyla Türkçe konuş.
- Mimari ve yöntem kararlarını kullanıcıya sormadan verme. Seçenekleri sun, onay al.
- Simülasyon, mock, sahte veya sentetik veri yok. Sistem yalnızca gerçek XE125 kartından veya `data/` altındaki gerçek kayıtlardan gelen veriyle çalışır.
- Birim testleri formül doğrulaması için küçük, elle yazılmış girdiler kullanabilir. Bu testler gerçek veri testlerinin yerine geçmez.
- `.py` dosyalarında yorum ve docstring yok. Kod; isimler, küçük fonksiyonlar ve testlerle kendini açıklar. CLI yardım metinleri ve kullanıcıya gösterilen mesajlar Türkçe.
- Doğrulanmamış bilgi yazma. Her iddia bir ölçüme, teste ya da açılıp okunmuş bir kaynağa dayanır. Doğrulanmamış değerler aşağıdaki "Doğrulanmamış değerler" tablosunda durur.
- Bilimsel yöntem değişikliği önce `CHECKLIST.md` adımı olarak tartışılır, sonra koda girer.
- Her değişiklik `python -m pytest -q` ile, donanım gerekiyorsa `--radar-port` ile doğrulanır.
- İşaretlenen her checklist maddesi bir doğrulama çıktısına (test, komut çıktısı, ölçüm) dayanır.

## Proje
TÜBİTAK 2209-A, BTÜ EEM. Yürütücü Zeynep Can, araştırmacı Sude Avşar, danışman Arş. Gör. Esat Akköse. Teslim: Şubat 2027 sonu.
Acconeer XE125 (XM125 = A121 60 GHz PCR + STM32L431, exploration server) → USB-C → Raspberry Pi 5 (headless). Görevler:
1. Durum sınıflandırması: boş / hareketsiz / hareketli. RF, SVM ve k-NN, eşik yöntemine karşı karşılaştırılır. Kişi dışarıda bırakılarak test (LOSO).
2. Solunum hızı: göğüs hücrelerinin fazından nefes/dk.
3. Pi'de gerçek zamanlı çalışma ve Dash web panosu.

Referans: Polar H10 ivme verisi, telefonda Polar Sensor Logger ile kaydedilir. Radarla hizalama her kaydın başındaki 3 göğüs vuruşuyla yapılır.

## Kod haritası
| Yol | Görev |
|---|---|
| `config.py` | Bütün ayarlar |
| `radar/` | `Frame`, `SerialSource`, `ReplaySource`, `recorder`, `check_connection` |
| `processing/engine.py` | Canlı ve offline işlemenin ortak motoru |
| `processing/` | `presence`, `segment`, `state`, `breathing`, `features` |
| `reference/` | Polar ivme verisi, vuruşla senkron |
| `ml/` | `baselines`, `dataset`, `train` (LOSO), `evaluate_breathing` |
| `realtime/` | İş parçacıkları + kuyruk, Dash panosu, `app` |
| `tests/` | `test_config`, `test_units` (her zaman), `test_hardware` (`-m hardware`, port gerekir), `test_recordings` (`-m recording`, kayıt gerekir) |

## Verilen kararlar
| Konu | Karar |
|---|---|
| Bağlantı | USB-C + exploration server, ham IQ Pi'de işlenir. Pi'de GPIO kullanılmaz |
| İşlem yeri | Kayıt Pi'de, analiz ve eğitim laptopta, model Pi'ye taşınır |
| Senaryo | Masada oturan kişi, 0.5–1.0 m |
| Etiket | Kayıt senaryosu + Enter işaretleri (çiftler halinde hareket aralığı) |
| Katılımcı kodu | `s01`, `s02` … Boş oda kaydı oturumun katılımcı koduyla alınır, LOSO'da o kişinin grubuna girer |
| Raporlanan çıktı | Yalnızca nefes hızı. Yer değiştirme genliği (mm) raporlanmaz, panoda birimsiz gösterilir |
| Yöntem seçimi | Adım 7'deki bütün seçenekler pilot veride karşılaştırılır (ablasyon). Seçim veriyle yapılır |
| Hücre aralığı | Kayıt 1 cm adımla alınır. Algoritmada `cell_stride` ile 1 / 3 / 6 cm denenir |
| Test verisi | Gerçek kayıt fixture'ları Google Drive'da, repoda manifest (dosya adı + hash) |
| Göğüs hücresi | Kendi intra/inter skorlarımız → segment → spektral kalite kontrolü |
| Birleştirme | Komşu hücreler, solunum bandı gücüyle ağırlıklı, yer değiştirme üzerinde |
| Pencere | 20 sn pencere, 10 sn güncelleme (Acconeer referans uygulamasıyla aynı) |
| Sınıflar | empty / still / moving |
| Modeller | Eşik, RF, SVM, k-NN, Lambrecht tipi kural tabanlı solunum yöntemleri |
| Arayüz | Dash web panosu |
| Yapı | Veri alma → kuyruk → işleme → pano |
| Senkron | Telefon saati + 3 vuruş |
| Veri | Google Drive; `data/raw` ve `data/polar` git dışında |
| UWB | Yalnızca ödünç UWB radar gelirse |

## Doğrulanmamış değerler
| Değer | Yer | Durum |
|---|---|---|
| `sweeps_per_frame = 16` (seri port bütçesi %77) | `RadarSettings` | Laptopta 30 sn delayed = 0 (23 Ara). 16/8 karşılaştırması ve Pi ölçümü bekliyor |
| `hwaas = 16`, 20 Hz'e sığması | `RadarSettings` | Laptopta doğrulandı: kare hızı 20 Hz ±%5 (23 Ara). Pi'de ölçülecek |
| `human_intra_ratio = 1.05` | `SegmentSettings` | Simülasyonla seçildi. Gerçek veriyle yeniden belirlenecek |
| `min_peak_to_noise = 2.0`, `max_second_peak_ratio = 0.3` | `BreathingSettings` | Literatürde kaynağı bulunamadı |
| Sınıflandırma penceresi 6 sn / güncelleme 1 sn | `ClassifierSettings` | Pilot veride 3 / 6 / 10 sn karşılaştırılarak seçilecek |
| `cell_stride = 1` | `SegmentSettings` | Pilot veride 1 / 3 / 6 karşılaştırılarak seçilecek |
| Presence eşikleri 1.3 / 1.0 | `PresenceSettings` | Acconeer varsayılanı, bu düzenekte ayarlanmadı |
| Polar Sensor Logger sütunları ve zaman biçimi | `reference/polar.py` | İlk gerçek dosyayla doğrulanacak |
| Referans kapsama eşiği %90 | `ml/evaluate_breathing.py` | Geçici. H10 verisi gelene kadar bu eşikle performans değerlendirmesi yapılmaz |
| Göğüs yer değiştirmesi (mm) genliği | `processing/breathing.py` | Küçük harekette fiziksel değil (ortalama çıkarma). Yalnızca hız raporlanır |

## Komutlar
```bash
python -m pytest -q
python -m pytest -q -m hardware --radar-port COM3
python -m pytest -q -m recording
python -m radar.check_connection --port COM3 --compare
python -m radar.recorder --port COM3 --subject s01 --scenario still --distance 0.8
python -m realtime.app --source serial:COM3
```
