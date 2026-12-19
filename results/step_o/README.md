# Adım O (Aralık 2026) · Gerçek DJI kayıtlarında ilk konum

Soru: Gerçek DJI Air 3S kayıtlarında, GNSS kullanmadan, haritadan doğru bir **ilk konum** alınabiliyor mu?
Kısa cevap: **Hayır.** Bu adımda denenen hiçbir yöntem ve harita, hiçbir karede 10 m içinde bir ilk konum vermedi. Doğru konumun verildiği tanı testlerinde de sonuç aynı. Aşağıda kesin bulgular, varsayımlar ve tekrar komutları var.

Ortam: Boru hattı koşuları ve tanılar, Linux sanal makinede çalıştı (4 çekirdek, yalnız CPU, OpenCV 5.1, Python 3.10). FPS değerleri yalnız birbirleriyle karşılaştırılabilir. GPU yolu, Windows `.venv-lg` ortamında (GeForce GTX 1650 Ti) 3 karelik bir otomatik koşuyla doğrulandı. Kayıtta `ALIKED + LightGlue: cuda` yazıyor. Yeni yer düzlemi veri kümelerinde otomatik (ORB/LightGlue) koşular henüz yapılmadı (aşağıda "Açık işler").

Veri depoda yok. Videolar `D:\SAU_DRONE` içindeki iki Drive zip arşivinden okundu. Kareler, haritalar ve kare bazındaki CSV dosyaları `lg_scratch/` altında, yalnız yerelde duruyor. Bu klasördeki CSV dosyalarında enlem ve boylam yok.

## 1. Video envanteri (13 kayıt)

Ayrıntılar `video_envanteri.csv` dosyasında: süre, kare sayısı, kamera, gimbal açısı, barometrik irtifa, yol, harita kapsamı, netlik ve karar.

| Video | Kamera (dosyadan) | Süre | Gimbal eğimi | Baro irtifa | Karar |
|---|---|---:|---|---|---|
| DJI_0026.MOV | bilinmiyor, telemetri yok | 16,0 s | – | – | ufuk kadrajda, puslu |
| DJI_0029.MOV | bilinmiyor, telemetri yok | 20,6 s | – | – | sisli |
| DJI_0204.MOV | bilinmiyor, telemetri yok | 48,2 s | – | – | yataya yakın |
| kapi.MOV | bilinmiyor, telemetri yok | 18,7 s | – | – | eğik, telemetri yok |
| 0012 | FC9113 geniş (8,67 mm) | 14,1 s | −6,9° | 9–50 m | yataya yakın |
| 0016 | FC9184 tele (19,35 mm) | 27,4 s | −6,4 … −29,1° | 31–53 m | yedek: son 6 s, ağaç ve şemsiye |
| 0017 | FC9113 geniş | 26,0 s | −4,8° | 53 m | yataya yakın |
| **0018** | FC9184 tele | 22,6 s | −6,2 … −26,0° | 20–46 m | **seçildi: kare 385–560 (−18 … −26°)** |
| 0019 | FC9184 tele | 12,9 s | −12,1 … −19,8° | 45–46 m | en fazla −20° |
| 0021 | FC9184 tele | 23,2 s | −90° | 58–89 m | önceki kesit, dik bakış |
| **0022** | FC9184 tele | 10,0 s | −23,3° | 78–89 m | **seçildi: tüm kayıt** |
| 0023 | FC9184 tele | 1,4 s | −10,5° | 78 m | çok kısa |
| 0063 | FC9113 geniş | 12,5 s | −5,4° | 79–80 m | gece |

Dört MOV dosyası ffmpeg ile yeniden paketlenmiş (`Lavf56`). Telemetri ve kamera bilgisi yok. 0021 dışında dik bakan kayıt yok. Seçim gerekçesi:

- **0022**: Kayıt boyunca gimbal açısı sabit (−23,3°), irtifa 78–89 m. Tele kamera görüntüsü, aracın 150–250 m önünde yaklaşık 100 m × 100 m'lik bir alan kaplıyor. Bu, 0021'in 26–40 m'lik alanından çok daha büyük. Bina, kırmızı döşeli bahçe yolları ve yürüyüş yolu haritada da görünüyor.
- **0018 (son 7 s)**: −18° ile −26° arası. Tenis kortları ve futbol sahası düzlemsel ve iki haritada da görünüyor. Alan küçük (≈45 m × 60 m) ve irtifa düşük (39–46 m), bu yüzden ikinci sırada.
- 0016'nın son bölümü yedek aday. Sahnede ağaç tepeleri ve kafe şemsiyeleri gibi geçici nesneler baskın.

## 2. Kamera, ölçek, zaman ve eksen kontrolleri (kesin bulgular)

- **Kamera.** Gömülü telemetri iki kamera modeli gösteriyor. FC9113 geniş açılı kamera (odak 8,67 mm, etkin genişlik 13,107 mm, nominal yatay görüş açısı 74,2°). FC9184 ise 70 mm eşdeğer orta tele kamera (odak 19,35 mm, etkin genişlik 9,192 mm, nominal 26,7°). **0021 ve seçilen iki kesit FC9184 ile çekilmiş.** Önceki 71,5° varsayımı 84° köşegen değerinden geliyordu ve geniş açılı kameraya aitti. 0021'de bu varsayım kare ayak izini 3,3 kat büyük alıyordu.
- **Görüş açısı kalibrasyonu (GNSS yok).** Saha işaretleri 0021'in 47 ölçümünde birbiriyle tutarlı. Kırmızı orta daire yatay görüş açısını 24,83° veriyor (çeyrekler arası 24,80–24,87). Boyalı alan 24,47° veriyor. Ortanca değer 24,8°. FIBA ölçüleri (daire 3,6 m, boyalı alan 4,9 × 5,8 m) **varsayım**. Nominal 26,7° ile aradaki %8'lik fark, görüntü sabitleme kırpmasıyla açıklanabilir. Bu bir **varsayım**. (`tools/step_o_court_fov.py`, `0021_saha_fov*.json/csv`)
- **İrtifa referansı.** Kareler arası homografi ölçeği barometrik irtifa oranına çok iyi uyuyor (RMS 0,007). Kalkış noktası sahadan +1,4 m yüksek. Yani 0021'de barometrik irtifa, sahadan yüksekliğe 1–2 m içinde eşit. (`tools/step_o_scale.py`, `0021_olcek.json`)
- **Zaman senkronu.** Her videoda telemetri örneği sayısı kare sayısına eşit. Bu yüzden k. örnek k. kareye ait. Barometre ile görüntü ölçeği arasındaki en iyi uyum 0,32 s kaydırmada bulundu, ama kazanç küçük (RMS 0,0068'den 0,0064'e). (`tools/step_o_sync.py`, `0021_zaman_senkronu.json`)
- **Eksen ve yön.** Kuzeye çevirmek için kare −(gimbal yaw) kadar döndürülüyor. 0021'de kalibre ölçekle kuzeye çevrilmiş kare, GNSS konumundaki saha ile boyut ve yönde örtüşüyor. Görsel kontrol `lg_scratch/step_o/vis/` klasöründe.
- **Harita.** Esri ve Google GeoTIFF dosyaları UTM 35N (EPSG:32635), 0,5 m/piksel ve aynı ızgarada. Saha Esri haritasında yeşil, Google haritasında gri-mavi. Videoda parlak mavi, yani **saha yeniden boyanmış**. Kırmızı daire ve boyalı alan aynı yerde duruyor.

## 3. GNSS sızıntısı kontrolü ve kullanılan sensörler

- `uav_final_pipeline_v2.py`, `ground_truth.csv` dosyasını yalnız kare sayısı, haritanın kapsadığını kontrol etmek ve hata hesabı için okuyor. Eşleştiriciye, başlangıç konumuna ya da arama alanına GNSS verisi gitmiyor. Kod incelendi; bu adımda boru hattında değişiklik yapılmadı.
- `tools/dji_oblique_to_dataset.py` yer düzlemi karelerini yalnız araç üstü sensörlerle kuruyor. GNSS yalnız `ground_truth.csv` dosyasına yazılıyor.
- Barometrik irtifa dışında kullanılan sensörler şunlar: **gimbal eğimi (IMU)**, **gimbal yaw (IMU + manyetometre, pusula yönü)**, dosyadaki **kamera modeli, odak ve zoom** bilgisi. Gimbal yaw yalnız yer düzlemi izdüşümünde ve NCC tanısında kullanıldı. ORB/SIFT boru hattı yönü kendisi buluyor.
- Doğru konumun kullanıldığı her satır `tani_ozet.csv` dosyasında "tanı" diye etiketli. İlk konum testi yalnız "global" satırlar.

## 4. Sonuçlar

### Boru hattı koşuları (`karsilastirma.csv`)

Tüm koşularda `--search tiles --blind none --sift-scale auto` kullanıldı. Haritalar Esri ve Google.

| Video | Ölçek önbilgisi | Yöntem | Kare | MAP / VO / LOST | İlk doğru konum | Yanlış kilit | Ort. / maks. hata | 5 m içi |
|---|---|---|---:|---|---|---:|---|---|
| 0021 | FOV 71,5° (eski) | ORB, SIFT × 2 harita | 116 | 0 / 0 / 116 | yok | 0 | – | – |
| 0021 | FOV 24,8° (kalibre) | ORB, SIFT × 2 harita | 116 | 0 / 0 / 116 | yok | 0 | – | – |
| 0022 | yer düzlemi, 0,25 m/px | ORB, SIFT × 2 harita | 51 | 0 / 0 / 51 | yok | 0 | – | – |
| 0018 | yer düzlemi, 0,25 m/px | ORB, SIFT × 2 harita | 36 | 0 / 0 / 36 | yok | 0 | – | – |
| 0021 | FOV 71,5° | Otomatik (GPU), 3 kare | 3 | 0 / 0 / 3 | yok | 0 | – | – |

FPS değerleri CSV dosyasında. 0021'de kalibre ölçekle ORB'nin 152 ve 401 FPS değerleri anlamsız: kare 77–115 piksele küçülüyor ve çoğu karede eşleştirme hiç çalışmıyor.

### Tanılar (`tani_ozet.csv` ve ayrıntı CSV dosyaları)

- **0021, kalibre ölçek + pusula, NCC.** Beş görüntü temsili (gri, gradyan, kenar, kırmızı, gradyan yönü) ve 3 kare denendi. Tüm haritada 0/15 deneme 10 m içinde. GNSS çevresindeki 300 m'lik kesitte de 0/15. SIFT kesitte 0–2 inlier buldu.
- **0022 ve 0018, yer düzlemi izdüşümü, NCC.** Dört temsil ve 6 kare denendi. Tüm haritada 0/24. 400 m'lik tanı kesitinde de 0/24. ORB ve SIFT + RANSAC tanı kesitinde 0/6 (inlier medyanı 0–6).
- **Görülen nedenler.** (a) 0021'de kare yerde yalnız 26–40 m kaplıyor, yani 0,5 m/px haritada 52–80 piksel. Görülen alanın çoğu yeniden boyanmış saha. (b) Eğik kesitlerde binalar yer düzlemi izdüşümünde kayıyor. Bu kayma çatı yüksekliği × cot(bakış açısı) kadar; örneğin 15 m'lik bir çatı 20° bakışta ≈40 m kayar (hesap). Yalnız yer seviyesindeki yollar ve çimler yerinde kalıyor. (c) Harita ile video arasında mevsim ve renk farkı var.

## 5. Kesin bulgular ve varsayımlar

Kesin (ölçüldü):
- Kamera modelleri ve odak uzaklıkları dosyadan okundu. 0021 ile 0022 ve 0018 tele kamerayla çekilmiş.
- Saha işaretlerinden yatay görüş açısı 24,8°. Kalkış–saha farkı +1,4 m.
- Bu adımın tüm yöntem ve harita birleşimlerinde ilk konum 10 m içinde değil. Kabul edilen yanlış kilit de yok.
- Sentetik kampüs ORB tiles koşusu (`--blind 200-270`), Adım G arşiviyle kare kare aynı (599 karenin tamamında mod aynı, hata farkı 0 m). Sapanca ORB tiles: 448 kare, %60,5 MAP, MAE 1,58 m. Bunun için arşivde aynı ayarlı bir karşılaştırma yok.

Varsayım (doğrulanmadı):
- Saha FIBA ölçülerinde. Görüş açısındaki %8 fark sabitleme kırpmasından geliyor. Sapma yok, ana nokta görüntünün merkezinde.
- Eğik kesitlerde yer düz ve kalkış yüksekliğinde. Kampüs eğimli olduğu için bu birkaç metrelik ölçek ve konum hatası getirebilir.
- Daha yüksek çözünürlüklü bir harita (≤0,15 m/px) ya da daha geniş bir ayak izi ilk konumu mümkün kılabilir. Bu henüz denenmedi.

## 6. Açık işler

1. **Otomatik (ORB/LightGlue) yöntemi yeni verilerde.** Panel sunucusu 18.12'den beri açık olduğu için yeni rotaları tanımıyor. Panel penceresini kapatıp `Ucus-Paneli.cmd` dosyasını yeniden açınca "DJI 0022/0018 · eğik → yer düzlemi" ve "DJI 0021 · kalibre FOV 24,8°" rotaları görünür. Oradan Otomatik ve Tüm uçuş seçilebilir. Aynı koşular PowerShell'den de çalıştırılabilir (aşağıda).
2. Kalibre ölçek ve pusula yönüyle ALIKED + LightGlue tanısı: `tools/oracle_match.py`, GPU'da.
3. Geniş açılı kamerayla (FC9113), dik bakışta ve 100–120 m'de yeni bir kampüs uçuşu. Kare ayak izi ≈180 m × 100 m olur.
4. Yer düzlemi izdüşümünde binaları maskelemek, ya da yalnız yer seviyesindeki yapıları kullanmak.
5. Yerel MP4/MOV ve telemetri içe aktarımı: `tools/dji_oblique_to_dataset.py` herhangi bir Air 3S MP4 dosyasından veri kümesi kuruyor (`--start/--end/--max-pitch`). Panelden yükleme eklenmedi.

## Komutlar

Linux sanal makine (CPU). Windows'ta `python` yerine `.\.venv-lg\Scripts\python.exe` kullan.

```bash
python tools/real_inventory.py ../uni-drone-analiz --map maps_alt/kampus_esri_utm35n.tif --out results/step_o/envanter_telemetri.csv
python tools/step_o_scale.py lg_scratch/dji0021 --out results/step_o/0021_olcek
python tools/step_o_court_fov.py lg_scratch/dji0021 --offset-m 1.36 --out results/step_o/0021_saha_fov
python tools/step_o_sync.py lg_scratch/dji0021 --telemetry ../uni-drone-analiz/datasets/real_basket_0021/telemetry_all.csv --out results/step_o/0021_zaman_senkronu.json
python tools/dji_oblique_to_dataset.py DJI_20261103092637_0022_D.MP4 --out lg_scratch/real/dji0022_ipm --stride 5 --range-m 250
python tools/dji_oblique_to_dataset.py DJI_20261103092340_0018_D.MP4 --out lg_scratch/real/dji0018_ipm --stride 5 --max-pitch -18 --range-m 200
# boru hattı: MAP = maps_alt/kampus_esri_utm35n.tif veya ../uav_final/uav_final/sakarya_kampus_ref.tif
python uav_final_pipeline_v2.py --dataset lg_scratch/dji0021 --map MAP --runs orb --search tiles --blind none --alt-source sensors --sift-scale auto --hfov 24.8 --out lg_scratch/step_o/0021_esri_orb_h25
python uav_final_pipeline_v2.py --dataset lg_scratch/real/dji0022_ipm --map MAP --runs sift --search tiles --blind none --alt-source sensors --sift-scale auto --out lg_scratch/step_o/0022_esri_sift
python tools/step_o_ncc.py lg_scratch/dji0021 --map MAP --telemetry .../telemetry_all.csv --hfov 24.8 --offset-m 1.36 --frames 0,57,115 --out results/step_o/0021_ncc_esri.csv
python tools/step_o_ipm_diag.py lg_scratch/real/dji0022_ipm --map MAP --every 10 --out results/step_o/0022_ipm_tani_esri.csv
```

GPU (Windows, otomatik yöntem):

```powershell
$env:TORCH_HOME = "$PWD\.torch"; $env:MPLBACKEND = "Agg"; $env:OMP_NUM_THREADS = "4"
$py = ".\.venv-lg\Scripts\python.exe"
foreach ($d in "dji0022_ipm","dji0018_ipm") { foreach ($m in "esri","google") {
  $map = if ($m -eq "esri") { "maps_alt/kampus_esri_utm35n.tif" } else { "..\uav_final\uav_final\sakarya_kampus_ref.tif" }
  & $py uav_final_pipeline_v2.py --dataset "lg_scratch/real/$d" --map $map --runs auto_kf --search tiles --blind none --alt-source sensors --sift-scale auto --cuda-vision split --reuse-color --profile --out "lg_scratch/step_o/gpu_${d}_$m" } }
```

Yeni araçlar: `tools/real_inventory.py`, `tools/dji_oblique_to_dataset.py`, `tools/step_o_scale.py`, `tools/step_o_court_fov.py`, `tools/step_o_sync.py`, `tools/step_o_ncc.py`, `tools/step_o_ipm_diag.py`. Panel: `panel/server.py` ve `panel/index.html` dosyalarına gerçek uçuş rotaları, tanı bölümü, ham eğik kare görünümü ve CUDA durum satırı eklendi.
