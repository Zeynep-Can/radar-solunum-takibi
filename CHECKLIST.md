# CHECKLIST

Her madde bir doğrulama çıktısıyla işaretlenir: test, komut çıktısı, ölçüm veya okunmuş kaynak.

## 0. Ortam
- [x] Laptopta Python 3.12 + venv + `pip install -r requirements.txt` — `pytest`: 14 geçti, 7 atlandı (kart ve kayıt yok)
- [x] Pi 5: işletim sistemi kurulu, SSH erişimi var, resmi 27 W adaptör var (kullanıcı beyanı, 23 Ara)
- [ ] Pi 5'te repo + venv — doğrulama: Pi'de `python -m pytest -q`
- [ ] Laptop ↔ Pi ağ erişimi (SSH, :8050) — doğrulama: laptop tarayıcısından pano

## 1. Kartı ayağa kaldırma
- [x] Kart laptopa bağlandı, LED D4/D8 yanıyor (23 Ara). Kart seri no: R1DNL26052800301
- [x] XM125 Exploration Server A121 v1.14.0 indirildi (`acc_exploration_server_a121.bin`, 109 840 bayt)
- [x] Flash tamamlandı — doğrulama: Exploration Tool durum çubuğu `RSS: a121-v1.14.0` (23 Ara)
  - Not: Universal CP210x sürücüsünde Enhanced port önce hatalıydı; aygıt kaldırılıp yeniden taranınca düzeldi. stm32loader ile yazma 115200 baud'da "Write timeout" verdi
- [x] Laptop portu: COM8 (CP2105 Enhanced), COM6 Standard
- [ ] Pi portu belirlendi (/dev/ttyUSBx)
- [x] Exploration Tool GUI'de Sparse IQ akışı görüldü — 34 968 kare, 36.6 Hz (varsayılan ayar), ekran görüntüsü (23 Ara)
- [x] `python -m pytest -q -m hardware --radar-port COM8` laptopta geçti: 4/4, 59.7 sn (23 Ara). Ayarlar: 120 nokta, 16 sweep, HWAAS 16, 20 Hz; 30 sn'de delayed = 0, saturated = 0
- [ ] Aynı testler Pi'de geçti

## 2. Sensör ayarlarını dondurma
- [x] `check_connection --compare` laptopta (23 Ara): 16 sweep → 600 kare, 19.9 Hz, port %77; 8 sweep → 600 kare, 20.0 Hz, port %38; ikisinde sat/gecikme/kalib = 0. Sunucu: `max_baudrate` 2 000 000, `ticks_per_second` 1000
- [x] Karar: 16 sweep (Pi'de de gecikme 0 olursa kalır, olmazsa 8)
- [ ] Pi'de `check_connection --compare`
- [ ] HWAAS ve aralık (0.30–1.50 m) gerçek düzenekte doğrulandı, `data_saturated` = 0
- [ ] `RadarSettings` son hâli kaydedildi

## 3. Ölçüm düzeneği
- [ ] Tripod, radar yüksekliği ve açısı (göğse doğru) sabitlendi, fotoğraf + şerit metre ölçüsü
- [ ] Oda: boş oda kaydında hareketli nesne var mı (vantilatör, perde) belirlendi
- [ ] Gerçek kayıtta göğüs mesafesi şerit metre ölçüsüyle karşılaştırıldı (segment doğrulaması)

## 4. Referans
- [ ] Polar H10 temin edildi (laboratuvar)
- [ ] Polar Sensor Logger ayarı (ACC hızı) belirlendi; ilk dosyayla `reference/polar.py` doğrulandı
- [ ] 3 vuruş senkronu gerçek kayıtta doğrulandı (ofset ve tekrarlanabilirlik)
- [ ] H10 ivme ölçerinden çıkan solunumun metronom kayıtlarıyla kontrolü

## 5. Etik
- [ ] Onam formu danışmana sunuldu; etik kurul gerekip gerekmediği öğrenildi

## 6. Pilot kayıtlar (ekip)
- [ ] Boş oda, metronomla tempolu nefes (ör. 10/15/20 nefes/dk), serbest nefes, hareket — her biri 2 dk
- [ ] Fixture seti Drive'a yüklendi, repoya manifest (dosya adı + SHA-256) eklendi, testler hash'i doğruluyor
- [ ] `python -m pytest -q -m recording` geçti

## 7. Yöntem kararları (literatür + pilot veri)
- [ ] Statik bileşen giderme: ortalama çıkarma ↔ çember uydurma (Park 2007, Wang 2020)
- [ ] Pencere uzunluğu: 20 ↔ 30 ↔ 40 sn (Lambrecht 2025)
- [ ] Hücre birleştirme: ağırlıklı ↔ medyan (Szmola 2025) ↔ tek hücre
- [ ] Hücre kalite kapısı: mevcut eşikler (kaynaksız) ↔ bant içi/dışı enerji oranı (Pi-ViMo, Zhu)
- [ ] Hareket sırasında unwrap koruması
- [ ] Hücre aralığı: `cell_stride` 1 ↔ 3 ↔ 6 (1 cm kayıt üzerinde)
- [ ] Sınıflandırma penceresi: 3 ↔ 6 ↔ 10 sn (makro F1 ve gecikme)
- [ ] Acconeer Breathing referans uygulamasıyla aynı kayıtlarda karşılaştırma (lisans maddesi 2(vii) danışmana soruldu)
- [ ] `human_intra_ratio`, presence eşikleri ve kalite eşikleri pilot veriden belirlendi

## 8. Veri toplama
- [ ] Katılımcı sayısı ve protokol kesinleşti
- [ ] Her oturum: boş oda + senaryolar + H10; `metadata.csv` eksiksiz
- [ ] Ham veri Google Drive'da, katılımcı kodları dışında kimlik bilgisi yok

## 9. Değerlendirme
- [ ] Solunum: MAE, RMSE, tekrarlı ölçüm Bland–Altman, kapsama oranı (kabul edilen pencereler)
- [ ] Sınıflandırma: LOSO, makro F1, confusion matrix, kişi başına sonuçlar
- [ ] Ablasyon tablosu (7. bölümdeki seçenekler)

## 10. Gerçek zamanlı (Pi)
- [ ] Canlı pano: kare kaybı < %1, işleme gecikmesi < 50 ms
- [ ] 30 dk kesintisiz çalışma, hata ve bayrak sayıları kaydedildi

## 11. Rapor
- [ ] Sonuç raporu, demo videosu, kodun son hâli
