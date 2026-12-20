# Adım Q — GPS kesintisi senaryosu (gerçek DJI uçuşları 0022 ve 0018)

Tarih: 20.12.2026. Gerçek uçuş sonuçlarıdır; simülasyon sonuçlarıyla karıştırılmamalıdır.

## Soru ve başarı ölçütü

Kör ilk konum (Adım O ve P) DJI tele görüntülerinde çalışmadı. Bu adımda daha kolay bir soru soruldu: GNSS uçuşun ortasında kesilirse, son bilinen konumdan başlayarak görsel odometri (VO) ve haritaya yeniden kilitlenme ile konum tutulabilir mi?

Başarı ölçütü (deneyden önce yazıldı): son konum 20 m yanlış verilse bile sistem haritaya yeniden kilitlenip hatayı düşürmeli.

**Sonuç: ölçüt karşılanmadı.** Gerçek DJI karelerinde 40 koşunun hiçbirinde harita güncellemesi olmadı. 20 m başlangıç hatası hiçbir koşuda geri çekilmedi.

## Senaryo ve veri kullanımı

- Veri: `lg_scratch/real/dji0022_ipm` (51 kare, 10 s, 5 Hz) ve `lg_scratch/real/dji0018_ipm` (36 kare, 7 s). Bunlar Adım O'da `tools/dji_oblique_to_dataset.py` ile üretilen yer düzlemi tuvalleridir (0,25 m/piksel, merkez uçağın altındaki nokta).
- **GNSS kullanımı (senaryonun parçası, açıkça):**
  - Kesinti başlangıcındaki son konum. `--start-offset-m 20` ile bu konuma 20 m doğu hatası eklenir.
  - `--calib-s 3` koşularında ilk 3 s GNSS hâlâ vardır. Bu pencerede VO izi GNSS izine tek bir dönüş + ölçek katsayısıyla oturtulur (pusula yönü sapması ve yer düzlemi ölçek hatası). Kesinti bu pencereden sonra başlar ve hata yalnızca kesinti karelerinde ölçülür.
  - Kesinti boyunca GNSS eşleştiriciye, harita arama penceresine veya duruma girmez. Yalnızca hata hesabı için okunur.
- **Kullanılan diğer sensörler:** gimbal yaw (pusula yönü; tuvali kuzeye çevirmek için), gimbal pitch, zoom/HFOV ve barometrik irtifa. Son üçü tuvalin üretiminde kullanıldı (Adım O). HFOV, FC9184 tele için sahadan ölçülen 24,8°'dir.
- **Yöntem** (`tools/step_q_outage.py`):
  - VO: ardışık kuzey-yukarı tuvaller ORB + RANSAC benzerlik dönüşümü ile hizalanır.
  - Haritaya yeniden kilitlenme (`--relock orb|aliked`): tahminin çevresinde 60 m yarıçaplı pencerede ayak izi haritayla eşleştirilir (0,5 m/piksel).
  - Kabul koşulları: en az 15 RANSAC inlier, ölçek 0,8–1,25 ve sonucun pencere içinde olması. Kabul edilen ölçüm Kalman filtresiyle birleştirilir.
- **Haritalar:** Esri (`maps_alt/kampus_esri_utm35n.tif`) ve Google (`../uav_final/uav_final/sakarya_kampus_ref.tif`). İkisi aynı ızgarada, 0,5 m/piksel.
- **Ortam:** Windows, `.venv-lg`, torch 2.14.1+cu126, CUDA açık, NVIDIA GeForce GTX 1650 Ti (`env.log`). ALIKED+LightGlue GPU'da çalıştı.

## Sonuçlar — gerçek DJI kareleri (`kesinti_ozet.csv`, kare bazında `kareler/`)

40 koşu yapıldı: 2 veri × (VO, ORB ve ALIKED; ORB ve ALIKED her iki haritayla) × kalibrasyon 0/3 s × başlangıç hatası 0/20 m.

| Veri | Kalibrasyon | Başlangıç hatası | Kesinti yolu | Ort. hata | Son hata | Harita güncellemesi |
|---|---|---|---|---|---|---|
| 0022 | yok | 0 m | 71,4 m / 10 s | 10,7 m | 27,7 m (%38,7) | 0 |
| 0022 | yok | 20 m | 71,4 m | 26,7 m | 38,8 m | 0 |
| 0022 | 3 s | 0 m | 62,6 m / 7 s | 4,1 m | 7,2 m (%11,5) | 0 |
| 0022 | 3 s | 20 m | 62,6 m | 19,7 m | 19,6 m | 0 |
| 0018 | yok | 0 m | 32,5 m / 7 s | 3,6 m | 7,8 m (%23,9) | 0 |
| 0018 | yok | 20 m | 32,5 m | 20,3 m | 22,0 m | 0 |
| 0018 | 3 s | 0 m | 16,3 m / 4 s | 2,2 m | 3,8 m (%23,3) | 0 |
| 0018 | 3 s | 20 m | 16,3 m | 20,2 m | 21,3 m | 0 |

Hiçbir koşuda harita güncellemesi olmadığı için VO, ORB ve ALIKED satırları ve Esri/Google satırları aynı hatayı verdi. Tabloda her grup bir satırla gösterildi; tüm satırlar CSV'dedir.

Eşleşme sayıları (kesinti kareleri; 15 inlier eşiğinin çok altında):

- ORB: oran testinden geçen ham eşleşme 0022'de medyan 92–124, 0018'de 15–29. RANSAC inlier en fazla 11, yani rastgele düzeyde.
- ALIKED+LightGlue: ham eşleşme medyanı 1–4, en fazla 11. Hiçbir karede 15'e ulaşmadı.
- Başlangıç hatası 0 m olan koşularda tahmin, pencerenin içinde ve gerçeğe en fazla ~28 m uzaktaydı. Bu koşular fiilen "konuma yakın" bir tanı testidir. Adım O'dan kalan "0022'de LightGlue ile doğru konuma yakın eşleşme" sorusu bununla kapanır: eşleşme yok.
- Kalibrasyonun öğrendiği düzeltme 0022'de 15,2° dönüş ve 0,864 ölçek, 0018'de 1,7° ve 1,136.

## Pozitif kontrol — haritadan üretilmiş kareler (`pozitif_kontrol.csv`, `pozitif_kareler/`)

**Etiket: doğru konum verilen tanı testi, konum sonucu değildir.** Kareler drone görüntüsü değildir. `tools/step_q_map_canvas.py`, aynı GNSS izinde, aynı yönde ve aynı geçerli alan maskesiyle Esri haritasından kusursuz bir kameranın göreceği tuvali üretir. Amaç iki şeyi ayırmaktır: yeniden kilitlenme kodu çalışıyor mu, ve eşleştirici görüntü kaynağı değişimine dayanıyor mu?

| Veri (ayak izi) | Referans harita | Eşleştirici | 20 m hata ile güncelleme | Son hata |
|---|---|---|---|---|
| 0022 (~112×98 m, 9062 m²) | Esri (aynı kaynak) | ALIKED+LG (GPU) | 50/51 | 0,49 m (ilk karede 20 → 0,11 m) |
| 0022 | Esri (aynı kaynak) | ORB (VM CPU) | 37/51 | 1,05 m (9. karede < 5 m) |
| 0022 | Google (farklı kaynak) | ALIKED+LG | 0/51 (en fazla 3 inlier) | 19,3 m |
| 0022 | Google (farklı kaynak) | ORB | 0/51 (en fazla 10 inlier) | 20,9 m |
| 0018 (~60×50 m, 2529 m²) | Esri / Google | ALIKED+LG, ORB | 0/36 | 22,3 m |

Aynı haritadan üretilen tuvallerde VO çok az kaydı: 0022'de 71 m yolda 0,7 m (Windows) ve 1,7 m (VM).

## Kesin bulgular

1. Gerçek DJI tele karelerinde (0022, 0018) haritaya yeniden kilitlenme hiç olmadı. Bu, ORB ve ALIKED+LightGlue için, Esri ve Google haritaları için, kalibrasyonlu ve kalibrasyonsuz tüm koşullarda geçerli (0/40). Başarı ölçütü karşılanmadı.
2. Yeniden kilitlenme kodu doğru çalışıyor. Aynı kaynaktan üretilen tuvallerde ALIKED 20 m hatayı ilk güncellemede 0,1 m'ye çekti.
3. 0022 ayak izinde (~110 m) iki farklı uydu kaynağı arasında bile eşleşme olmadı (Esri'den üretilen tuval ile Google haritası). Bu boyutta görüntü kaynağı farkı tek başına eşleşmeyi bitiriyor. Drone kamerasının farkı bunun üstüne geliyor.
4. 0018 ayak izi (~60×50 m, 0,5 m/pikselde ~120×100 piksel) aynı kaynakta bile eşleşmeye yetmiyor. Bu, Adım P'deki eğilimle tutarlı: alt kenarı 110 m'den dar ayak izlerinde 0/8.
5. Yalnız VO ile kayma, 0022'de 10 s'de 27,7 m'ye ulaştı (yolun %38,7'si). 3 s GNSS kalibrasyonu 7 s kesintide bunu 7,2 m'ye (%11,5) indirdi. 0018'de oran %23–24 kaldı.
6. Haritadan üretilen tuvallerde VO kayması 1–2 m. Gerçek karelerdeki büyük kayma algoritmadan değil, gerçek tuvalin geometrisinden geliyor (yön, eğim/ölçek, bina paralaksı).

## Varsayımlar ve belirsizlikler

- Yalnızca iki kısa kesit var (10 s ve 7 s). Uzun kesintideki kayma ölçülmedi.
- Kabul eşiği 15 inlier ve eşleşme 0,5 m/pikselde yapıldı. 0,25 m/pikselde ALIKED denenmedi (arama karesi ~2900–3500 piksel olurdu; 4 GB GPU belleğine sığmayabilir).
- Esri ve Google görüntülerinin çekim tarihleri bilinmiyor. Kaynaklar arası farkın nedeni (mevsim, gölge, tarih) ayrıştırılmadı.
- Tanı (GNSS ile, sonradan): 0022'de VO, kamera ekseninde ileri hareketi ~1,8 kat fazla, yanal hareketi ~0,6 kat az ölçtü. Pusula/gimbal yönü ile görsel iz arasında tüm kesit için ~22° fark var. Nedeni (gimbal yaw sapması, eğim hatası ya da zaman kayması) belirlenmedi.
- Kalibrasyonun öğrendiği açı kararlı değil. Aynı kod ve OpenCV 5.1.0 ile VM'de 27,5°, Windows'ta 15,2° çıktı. 0022'de kalibrasyonsuz son hata VM'de 29,7 m, Windows'ta 27,7 m. Her makine kendi içinde tekrarlanabilir. Tablodaki sayılar Windows koşularıdır.
- Pozitif kontrol tuvalleri GNSS ile üretildi. Bunlar yöntem testidir ve konum başarımı olarak okunmamalıdır.

## Komutlar

Gerçek kareler (Windows, `lg_scratch/step_q/run_step_q.cmd`; kopyası bu klasörde):

```
.venv-lg\Scripts\python.exe -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map maps_alt\kampus_esri_utm35n.tif --relock aliked --calib-s 3 --start-offset-m 20 --out lg_scratch\step_q\win\dji0022_ipm_esri_aliked_c3_o20.csv
python tools/collect_step_q.py lg_scratch/step_q/win results/step_q
```

Pozitif kontrol:

```
python tools/step_q_map_canvas.py lg_scratch/real/dji0022_ipm maps_alt/kampus_esri_utm35n.tif lg_scratch/step_q/pozitif/dji0022_ipm_harita
.venv-lg\Scripts\python.exe -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map ..\uav_final\uav_final\sakarya_kampus_ref.tif --relock aliked --start-offset-m 20 --out lg_scratch\step_q\pozitif_win\dji0022_ipm_harita_google_aliked_c0_o20.csv
```

ORB ve yalnız-VO pozitif kontrol koşuları VM'de (CPU, OpenCV 5.1.0) aynı betikle yapıldı (`ortam=vm_cpu`).

## Sonraki adım

Ayak izi kuralı artık uçuş yapmadan ölçülebilir. Yöntem: haritadan tuval üret, diğer kaynağa eşle, ayak izi genişliği/derinliği, eğim ve irtifayı tara. Sorulacak soru şu: iki uydu kaynağı arasında ALIKED hangi ayak izi boyutundan sonra kilitleniyor? Gerçek uçuş bundan daha kolay olamayacağı için bu eşik, yeni bir uçuşun en az ne kadar geniş görmesi gerektiğini verir. Geniş kamera FC9113 için nominal HFOV 74,2°'dir.
