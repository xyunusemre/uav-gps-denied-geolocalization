# Adım R — Ayak izi kuralı: haritadan haritaya eşleşme (uçuşsuz)

Tarih: 20.12.2026. Bu bir yöntem testidir; drone görüntüsü kullanılmadı ve konum sonucu değildir.

## Soru

Kamera yerde ne kadar geniş bir alan görürse, aynı yerin başka bir uydu kaynağına güvenilir biçimde kilitlenebilir? Elimizde aynı kampüsün iki bağımsız görüntüsü var: Esri (`maps_alt/kampus_esri_utm35n.tif`) ve Google (`../uav_final/uav_final/sakarya_kampus_ref.tif`). Biri sorgu, diğeri referans olarak kullanıldı. İki uydu kaynağı arasındaki fark, drone karesi ile uydu haritası arasındaki farktan küçüktür. Bu yüzden buradaki eşik, gerçek uçuş için **alt sınırdır**: gerçek uçuş en az bu kadar geniş görmelidir.

## Yöntem (`tools/step_r_footprint_sweep.py`)

- Haritada rastgele 40 test noktası seçildi (tohum 0). Her genişlik için aynı noktalar kullanıldı. GNSS veya uçuş verisi kullanılmadı.
- Sorgu: A haritasından, noktaya ortalı, `genişlik × derinlik` metrelik dikdörtgen (0,5 m/piksel). Kuzey yukarıdadır; isteğe bağlı rastgele yön hatası eklenir (±10° veya ±15°).
- Arama: B haritasında, tahmini konum gerçeğe 0–30 m uzak olacak şekilde ortalanmış pencere. Pencere ayak izinden her yönde 60 m büyük.
- Eşleştirme: ALIKED+LightGlue (GPU, 2048 anahtar nokta) veya ORB (CPU). Ardından RANSAC benzerlik dönüşümü (4 piksel).
- Kabul: en az 15 inlier ve ölçek 0,8–1,25. Sonuç sınıfları: **doğru** < 5 m, **yakın** 5–15 m, **yanlış** > 15 m, **ret** (kabul edilmedi).
- İki haritanın birbirine göre kayması (faz korelasyonu, 25 güvenilir karo): ortanca yaklaşık 1 m, bazı karolarda 8 m'ye kadar. 5 m doğru eşiği bu yüzden seçildi.
- Geometri kontrolü: aynı haritayı hem sorgu hem referans olarak kullanınca 12/12 doğru çıktı. Hata 0,02–0,13 m; verilen yön hatası aynen geri bulundu.

## Sonuçlar (`ayak_izi_ozet.csv`, sorgu bazında `sorgular/`)

40 sorgudan doğru sayısı:

| Koşu | 50 m | 75 m | 100 m | 125 m | 150 m | 200 m | 300 m | 400 m |
|---|---|---|---|---|---|---|---|---|
| ALIKED, kare, yön hatası yok, Esri→Google | 0 | 2 | 16 | 31 | 37 | 40 | 40 | 40 |
| ALIKED, kare, yön hatası yok, Google→Esri | 0 | 12 | 28 | 36 | 39 | 40 | 40 | 40 |
| ALIKED, kare, ±15°, Esri→Google | 0 | 1 | 12 | 28 | 33 | 38 | 40 | 40 |
| ALIKED, 16:9 video, ±10°, Esri→Google | 0 | 1 | 1 | 5 | 18 | 32 | 40 | 40 |
| ALIKED, 16:9 video, ±10°, Google→Esri | 0 | 2 | 5 | 15 | 25 | 37 | 39 | 40 |
| ALIKED, 4:3 fotoğraf, ±10°, Esri→Google | 0 | 0 | 6 | 18 | 25 | 36 | 40 | 40 |
| ORB, kare, Esri→Google | 0 | 0 | 1 | 6 | 15 | 19 | 27 | 26 |
| ORB, kare, Google→Esri | 0 | 2 | 5 | 8 | 12 | 16 | 25 | 29 |
| ORB, kare, ±15°, Esri→Google | 0 | 0 | 0 | 3 | 6 | 6 | 9 | 17 |
| ORB, kare, 20 nokta/1000 piksel, Esri→Google | 0 | 0 | 1 | 4 | 11 | 23 | 38 | 40 |
| ORB, derinlik 0,5×genişlik, Esri→Google | 0 | 0 | 0 | 0 | 0 | 2 | 4 | 6 |
| ORB, derinlik 0,5×genişlik, 20 nokta/1000 piksel | 0 | 0 | 0 | 0 | 1 | 5 | 17 | 30 |

Genişlik, ayak izinin yatay genişliğidir. Derinlik kare için genişliğe eşit, 16:9 için 0,5625, 4:3 için 0,75 katıdır.

- **Yanlış kilitlenme: 3840 sorguda 0.** "Yakın" sınıfında 21 sorgu var. Kabul kuralı yanlış konumu hiç geçirmedi; eşleşme ya doğru çıktı ya reddedildi.
- Doğru sonuçlarda hata ortancası ~1 m; bu, iki haritanın kendi kaymasıyla aynı düzeyde. ALIKED kare Esri→Google için ortanca 0,97 m, %90'lık dilim 1,58 m, en fazla 3,40 m.
- Hız: ALIKED sorgu başına çoğunlukla 0,1–0,4 s, en fazla ~1,1 s (GTX 1650 Ti). ORB 0,01–1,2 s (VM CPU).
- Yönler arasında fark var (Google→Esri daha kolay). Sebebi araştırılmadı.

## Kesin bulgular

1. ALIKED+LightGlue iki uydu kaynağı arasında, kuzeye hizalı kare ayak izinde 150 m genişlikte %92–98, 200 m ve üstünde %100 doğru kilitlendi.
2. Gerçekçi bir video karesinde (16:9, ±10° yön hatası) eşik yükseliyor: 150 m'de %45–63, 200 m'de %80–93, 300 m'de %98–100.
3. ORB aynı başarıya ancak yaklaşık iki kat genişlikte ulaşıyor. Derin olmayan şeritlerde ve yön hatasında belirgin şekilde kötüleşiyor.
4. Sabit anahtar nokta sayısı geniş arama pencerelerinde noktaları seyreltiyor: ORB 300 m'de sabit 4000 noktayla 27/40, yoğunluğa göre ölçeklenince 38/40. Bu bulgu Adım Q'daki arama penceresi hatasını ortaya çıkardı (Adım Q README, "Güncelleme").

## Uçuşa çevirme (varsayım: dik bakış, düz zemin, nominal HFOV)

Dik bakışta ayak izi genişliği = 2·h·tan(HFOV/2):

| Kamera | Genişlik / irtifa | 150 m için irtifa | 200 m için irtifa | 300 m için irtifa |
|---|---|---|---|---|
| FC9113 geniş (nominal 74,2°) | 1,51 | ~99 m | ~132 m | ~198 m |
| FC9184 tele (sahada 24,8°) | 0,44 | ~341 m | ~455 m | ~682 m |

- Geniş kamerayla 120 m irtifada genişlik ~182 m olur. Bu, 16:9 video için 150 m (%45–63) ile 200 m (%80–93) arasına düşer.
- Tele kamerayla pratik irtifalarda eşiğe ulaşılamaz (120 m'de ~53 m genişlik).
- Gerçek drone karesi ile uydu haritası arasındaki fark burada ölçülmedi. Gerçek gereksinim bu tablodan daha büyük olabilir. Geniş kameranın 74,2° değeri sahada doğrulanmadı. Yasal irtifa sınırları ve izinler ayrıca kontrol edilmeli.

## Komutlar

```
python tools/step_r_footprint_sweep.py --map-a maps_alt/kampus_esri_utm35n.tif --map-b ../uav_final/uav_final/sakarya_kampus_ref.tif --matcher orb --out lg_scratch/step_r/vm_orb_esri_google.csv
.venv-lg\Scripts\python.exe -u tools\step_r_footprint_sweep.py --map-a maps_alt\kampus_esri_utm35n.tif --map-b ..\uav_final\uav_final\sakarya_kampus_ref.tif --matcher aliked --aspect 0.5625 --heading-err-deg 10 --out lg_scratch\step_r\win\aliked_esri_google_169_yon10.csv
```

Tüm GPU koşuları `run_step_r.cmd` ve `run_step_r2.cmd` içinde (kopyaları bu klasörde). Ortam: Windows, torch 2.14.1+cu126, CUDA açık, NVIDIA GeForce GTX 1650 Ti, OpenCV 5.1.0. ORB koşuları VM'de (OpenCV 5.1.0, CPU) yapıldı. Her ayar `sorgular/*_ayar.json` içinde.
