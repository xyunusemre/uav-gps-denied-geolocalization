# Adım S — Kör ilk konum için ayak izi kuralı (haritadan haritaya, uçuşsuz)

Tarih: 20.12.2026. İlk bölüm bir yöntem testidir: drone görüntüsü kullanılmadı, konum sonucu değildir. Son bölüm ("Gerçek karelerde") DJI 0022/0018 karelerinde yapıldı.

## Soru

Projenin ilk hedefi, önceden konum bilgisi olmadan ilk konumu haritadan bulmaktır. Adım R yeniden kilitlenmeyi ölçmüştü: tahmin gerçeğe 30 m yakındı ve pencere 60 m büyüktü. Bu adımda öncül yok; sorgu tüm kampüs haritasında aranır. Soru şu: hangi ayak izi genişliğinde doğru kilitlenme olur, ve yanlış yere kilitlenme ne sıklıkta olur?

## Yöntem (`tools/step_s_blind_sweep.py`)

- Sorgular Adım R ile aynıdır: aynı tohum, aynı 40 nokta, aynı yön hataları. Sorgu Esri haritasından üretilir (0,5 m/piksel); referans Google haritasıdır.
- Google haritası örtüşen karolara bölünür.
  - Karo kenarı = ayak izinin köşegeni + 2×60 m; adım 120 m. Böylece her ayak izi en az bir karonun içinde kalır.
  - Haritanın tamamı 1491×848 m. Karo sayısı genişliğe göre 24–84.
  - Karo öznitelikleri genişlik başına bir kez çıkarılıp tüm sorgularda yeniden kullanılır.
- Sorgu her karoyla ALIKED+LightGlue ile eşleştirilir; ardından RANSAC benzerlik dönüşümü uygulanır.
  - En iyi karo, ölçeği 0,8–1,25 olanlar arasında en çok inlier'a sahip olandır.
  - "İkinci" aday, en iyiden 50 m'den uzak bir yeri gösteren en iyi karodur.
- Kabul: en iyi karo en az 15 inlier almalı. Sonuç sınıfları: doğru < 5 m, yakın 5–15 m, yanlış > 15 m, ret.
- Konum verisi veya GNSS kullanılmadı. Gerçek konum yalnızca puanlamada okundu.
- Ortam: Windows, GTX 1650 Ti, torch 2.14.1+cu126, OpenCV 5.1.0. Sorgu başına 3,4–7,1 s.

## Sonuçlar (`kor_ayak_izi_ozet.csv`, sorgu bazında `sorgular/`)

40 sorgudan doğru sayısı. Parantez içinde aynı noktalar için Adım R'deki yeniden kilitlenme sonucu:

| Genişlik | Kare, yön hatası yok | 16:9 video, ±10° |
|---|---|---|
| 100 m | 24 (R: 16) | 3 (R: 1) |
| 150 m | 38 (R: 37) | 23 (R: 18) |
| 200 m | 39 (R: 40) | 35 (R: 32) |
| 300 m | 40 (R: 40) | 40 (R: 40) |
| 400 m | 40 (R: 40) | 40 (R: 40) |

- **Yanlış kilitlenme: 400 sorguda 0.** Yakın sınıfında 3 sorgu var (6,1–9,5 m).
- En iyi adayı 15 m'den uzak düşen 38 sorgunun hiçbiri kabul eşiğini geçmedi: bunlarda en yüksek inlier 6. Haritanın başka bir yerinden gelen ikinci aday hiçbir sorguda 12 inlier'ı aşmadı. Doğru kilitlenmelerde en iyi inlier ortancası genişliğe göre 17–356, en düşüğü 15. Yani 15 eşiği bu iki kaynakta doğruyu yanlıştan ayırıyor, ama pay küçük: yanlış yer en fazla 12, doğru yer en az 15 inlier aldı.
- Doğru sonuçlarda hata ortancası 1,0–1,1 m, en fazla 4,7 m. Bu, iki haritanın kendi kaymasıyla aynı düzeyde.
- Kör arama, yeniden kilitlenmeden kötü değil; küçük ayak izlerinde biraz daha iyi. Ayak izi birçok karoda farklı konumlarda göründüğü için en iyisini seçme şansı artıyor. Kör aramanın bedeli hız (sorgu başına 3–7 s), doğruluk değil.

## Kesin bulgular

1. Önceden konum bilgisi olmadan, tüm kampüs haritasında, iki uydu kaynağı arasında:
   - 16:9 video karesi ve ±10° yön hatası: 200 m genişlikte %88, 300 m ve üstünde %100 doğru ilk konum.
   - Kuzeye hizalı kare ayak izi: 150 m'de %95.
2. Kabul kuralı 400 sorguda yanlış konum geçirmedi.
3. Kör ilk konum için gereken genişlik, yeniden kilitlenme için gerekenle pratikte aynı. Geniş kamerayla (FC9113, nominal 74,2°) dik bakışta 200 m için ~132 m, 300 m için ~198 m irtifa gerekir (Adım R'deki dönüşüm).

## Sınırlar (haritadan haritaya bölüm)

- İki uydu kaynağı, bir drone karesi ile uydu haritasından daha benzerdir. Bu sonuçlar alt sınırdır.
- Kampüs haritası küçük (1,3 km²). Daha büyük bir arama alanında yanlış aday sayısı artar ve 15 eşiğinin payı azalabilir.
- Yön hatası ±10° varsayıldı (pusula var). Pusulasız durumda dört dönüşün denenmesi gerekir (Adım P'de olduğu gibi).

## Gerçek karelerde kör ilk konum (`gercek/`, `tools/step_s_real_blind.py`)

Bu bölüm drone görüntüsüyle yapıldı; konum sonucudur. Veri, Adım O'nun zemin tuvalleridir (DJI 0022: 51 kare, 10 s; 0018: 36 kare, 7 s).
- **Önceden konum bilgisi yok, GNSS kullanılmadı.** Kullanılan sensörler: tuvali kuzeye çevirmek için pusula (gimbal yaw), tuvalin üretiminde gimbal eğimi, zoom/HFOV ve barometrik irtifa. GNSS yalnızca puanlamada okundu.
- Ayak izi şablonu tüm haritaya karolarla arandı (0022: 66 karo, 0018: 84 karo). Ölçek aralığı 0,7–1,4 alındı, çünkü tuvallerde ölçek hatası olduğu Adım Q'dan biliniyor.
- Uçak konumu, ayak izi merkezinden eşleşmenin kendi dönüş ve ölçeğiyle geri adım atılarak bulundu.
- İki GNSS'siz karar denendi:
  - en az 15 inlier;
  - en az 8 inlier ve tek bir sabit hızlı ize (≤25 m/s) 15 m içinde uyum.

| Veri, harita | Kabul (≥15) | Kabul edilip 30 m içinde | En iyi aday 30 m içinde | İz uyumlu (≥8) | İz uyumlu hata ortancası / en fazla |
|---|---|---|---|---|---|
| 0022, Google | 28/51 | 28 | 50/51 | 40/41 | 15,8 m / 24,0 m |
| 0022, Esri | 0/51 | – | 32/51 | 23/30 | 16,8 m / 21,0 m |
| 0018, Google | 0/36 | – | 7/36 | 0 | – |
| 0018, Esri | 0/36 | – | 1/36 | 0 | – |
| Kontrol: Esri'den üretilmiş 0022 kareleri, Google | 51/51 | 51 | 51/51 | 51/51 | 10,3 m / 25,1 m |

- **0022 + Google:** kabul edilen 28 karenin hepsi doğru bölgede (9,5–21,5 m, ortanca 16,6 m). Bunlar 0–5,4 s arasındaki kareler. Kabul edilenlerde inlier 15–23; başka bir yeri gösteren ikinci aday en fazla 6 inlier aldı.
- Eşleşmelerin bulduğu tuval geometrisi (dönüş ortancası 12,1°, ölçek 0,844), Adım Q'da yeniden kilitlenme ve GNSS kalibrasyonuyla bulunanla aynı.
- **0022 + Esri:** en iyi aday 32 karede doğru bölgede, ama inlier en fazla 13. 15 eşiği geçilmedi; yanlış kabul de yok. İz kontrolüyle (8+ inlier) 23 kare tek ize uyuyor, hepsi doğru bölgede. Bu satır betiğin iz kontrolü eklenmiş ikinci koşusundan (`dji0022_ipm_esri_v2*`); diğer sayılar iki koşuda aynı.
- **0018:** ayak izi ~60×50 m; Adım R ve S eşiğinin çok altında, beklendiği gibi bulunamadı.
- **Kontrol (aynı geometri, kusursuz tuval):** her kare doğru bölgede, ama uçak konumu hatası ortancası yine 10,3 m. Eğik bakışta ayak izi uçağın 150–250 m önünde. Eşleşmedeki küçük dönüş/ölçek farkı ve iki harita kaynağı arasındaki yerel kayma, bu kaldıraçla 10 m düzeyine büyüyor. Gerçek karelerde ortanca 15,8 m; yani Adım Q'daki ~16 m'lik ofsetin büyük kısmı bu kaldıraç etkisiyle açıklanabilir.
- **Ortanca geometriyle geri adım** (`tools/step_s_median_geometry.py`, sonuç `gercek/ortanca_geometri.txt`; GNSS'siz, yalnız puanlamada GNSS):
  - Her kare kendi dönüş/ölçeği yerine seçilen karelerin ortanca dönüş/ölçeğini kullanınca yayılma azaldı. Gerçek 0022 + Google iz uyumlu karelerde en fazla hata 24,0 m'den 16,0 m'ye indi; ortanca 15,8 m'den 15,2 m'ye.
  - Kontrolde ortanca 10,3 m'den 8,3 m'ye, en fazla 25,1 m'den 11,3 m'ye indi.
  - Kare başına gürültü (dönüş std 0,7–1,6°, ölçek std %1,5–3,3, kaldıraç ortalaması 203 m) böylece büyük ölçüde gideriliyor. Kalan ~15 m sabit bir sapma.
  - Bu sapmanın ~8 m'si haritadan üretilmiş kontrolde de var: harita kaynakları arası fark ve kaldıraç. Kalan ~7 m drone tarafına ait (zemin eğimi, eğim açısı veya ölçek hatası olabilir; ayrıştırılmadı).
- Bu sonuçlar tek bir 10 s'lik klipten geliyor. Genelleme için başka uçuş gerekir.

## Komut

```
.venv-lg\Scripts\python.exe -u tools\step_s_blind_sweep.py --map-a maps_alt\kampus_esri_utm35n.tif --map-b ..\uav_final\uav_final\sakarya_kampus_ref.tif --aspect 0.5625 --heading-err-deg 10 --out lg_scratch\step_s\aliked_esri_google_169_yon10.csv
```

İş dosyası: `run_step_s.cmd`. Her koşunun ayarı `sorgular/*_ayar.json` içinde.

Gerçek kare koşuları: `run_step_s_gercek.cmd`. Örnek:

```
.venv-lg\Scripts\python.exe -u tools\step_s_real_blind.py lg_scratch\real\dji0022_ipm --map ..\uav_final\uav_final\sakarya_kampus_ref.tif --out lg_scratch\step_s\real\dji0022_ipm_google.csv
```

Karelerin konum tahminleri yalnız yerel klasörde (`*_konum.csv`) tutuldu; Git'e eklenen tablolarda konum yok.
