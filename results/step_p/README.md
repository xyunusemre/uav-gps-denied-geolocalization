# Adım P (Aralık 2026) · Gerçek karelerde kör ilk konum

Soru: Tek bir gerçek drone karesi, konum, ölçek ya da yön verilmeden tüm kampüs haritasında bulunabiliyor mu? İndirilenler/UAV klasöründeki üç videonun elle etiketlenmiş 29 karesi ve bizim DJI karelerimiz aynı kurallarla denendi.

## Kurgu
- **Arama.** `tools/step_p_blind_search.py`, UAV klasöründeki `scripts/localize_frame.py` ile aynı protokolü uygular. Harita 1200 piksellik karolara bölünür (adım 600), karo ve kare en fazla 640 piksele küçültülür ve kare dört 90°'lik yönde denenir. Her karoyla eşleştirme yapılır, homografi kurulur (MAGSAC, 8 px) ve izi makul olanlar arasından en çok inlier'ı olan aday seçilir. GNSS, ölçek ve yön verilmez.
- **Harita.** Esri World Imagery, zoom 18 (yaklaşık 0,45 m/px), UAV klasöründeki `maps/campus.png`. 42 karodan oluşuyor.
- **Eşleştiriciler.** ALIKED + LightGlue (kornia, bu deponun yöntemi) ve SuperPoint + LightGlue (`lightglue` paketi, önceki testin yöntemi).
- **Ortam.** Windows, `.venv-lg`, torch 2.14.1+cu126, **GeForce GTX 1650 Ti**, OpenCV 5.1. Kare başına süre ALIKED ile ortalama 13–18 s, SuperPoint ile 8–10 s.
- **Referans konumlar (yalnız puanlama).**
  - UAV kareleri: elle tıklanmış homografinin verdiği kare merkezi; uyum hatası 0,8–4,9 m.
  - DJI 0022 ve 0018: araç GNSS konumu, gimbal açısı ve barometrik irtifadan hesaplanan optik eksen yer noktası. Burada düz yer varsayılıyor.
  - DJI 0021: araç GNSS konumu.

## Sonuçlar (`kor_arama_*.csv`)

| Kaynak | Kare | ALIKED + LG: ≤15 m | doğru bölge, merkez 55–61 m kayık | yanlış kilit | SuperPoint + LG: ≤15 m |
|---|---:|---:|---:|---:|---:|
| UAV giris_full | 6 | 2 (2,7 / 3,0 m) | 2 | 0 | 1 (4,4 m) |
| UAV video2 | 21 | 2 (1,1 / 2,3 m) | 1 | 1 (1624 m) | 0 |
| UAV video3 | 2 | 0 | 0 | 1 (990 m) | 0 |
| DJI 0022 (eğik, tele) | 6 | 0 | 0 | 0 | 0 |
| DJI 0018 (eğik, tele) | 6 | 0 | 0 | 0 | 0 |
| DJI 0021 (dik, tele) | 3 | 0 | 0 | 0 | 0 |

- **UAV kareleri.** ALIKED + LightGlue, UAV karelerinde 29'dan 4'ünü GPS'siz olarak 3 m içinde buldu. SuperPoint + LightGlue ise 1'ini buldu.
- **Kayık merkez.** Çok eğik üç karede doğru bölge bulundu ama kare merkezi 55–61 m kaydı.
- **Yanlış kilitler.** İkisi de 15–19 inlier ile oluştu. Eşiği 20 inlier'a çıkarmak bunları eler, ama 15 inlier'lı ve 1,1 m hatalı doğru sonucu da kaybettirir.
- **DJI kareleri.** Bizim tele kamerayla çekilmiş 15 karemizin hiçbirinde makul bir aday çıkmadı.
- **Düzeltme (20.12.2026, Adım T):** Bu tablodaki hatalar, boylamın float32 hassasiyetle hesaplanmasından dolayı 0,5 m'ye kadar sapıyordu. float64 ile yeniden hesaplanan değerler:
  - ALIKED: seg_25 3,13 m, seg_27 2,86 m, v2_31 2,45 m, v2_37 1,51 m.
  - SuperPoint: seg_27 4,31 m.
  - Bölge hataları 54,7–61,6 m arasında kaldı.
  - ALIKED için doğru sayı "3 m içinde 4/29" değil, "5 m içinde 4/29 (3 m içinde 3/29)". Betik düzeltildi; kararlar değişmedi.
- **Önceki testle tutarlılık.** Önceki kör testte sahne_27 4,15 m, sahne_09 58,6 m hatayla bulunmuştu. Bu çalışmada SuperPoint ile 4,4 m ve 56,1 m çıktı; sonuçlar tutarlı.

## Yorum
- **Önceki "16/29 başarı" kör arama değildi.** O sonuç, kareyi elle tıklanmış homografiyle haritaya hizalayıp yalnız kalan kaymayı ölçen bir testten geliyor. Aynı veride kör arama 1–4/29 başarı veriyor.
- **Veri farkı başarıyı belirliyor.** UAV karelerinde görüntü yüzlerce metrelik bir alanı kaplıyor (alt kenar ortanca 127 m) ve stadyum gibi büyük yapılar görünüyor. Bizim DJI karelerimiz ise tele kamerayla 26–150 m'lik bir alanı görüyor.
- **UAV videoları tam test için uygun değil.** Videolarda üçüncü taraf filigranları var ("Videos of Drone", "Enes Tanış"), telemetri yok ve yalnız seyrek kareler etiketli. Kareler depoya alınmadı; kaynak ve kullanım hakkı doğrulanmadan yayımlanmamalı.

## Komut

```bat
lg_scratch\step_p\run_step_p.cmd
```

ya da:

```powershell
$env:TORCH_HOME = "$PWD\.torch"
.\.venv-lg\Scripts\python.exe tools\step_p_blind_search.py --queries lg_scratch\step_p\queries.csv --map "$env:USERPROFILE\Downloads\UAV\UAV\maps\campus.png" --meta "$env:USERPROFILE\Downloads\UAV\UAV\maps\campus_meta.json" --out lg_scratch\step_p\aliked_t1200
.\.venv-lg\Scripts\python.exe tools\step_p_blind_search.py --matcher superpoint --max-kp 1024 ... --out lg_scratch\step_p\superpoint_t1200
```

`queries.csv` dosyası kare yollarını ve referans koordinatları içerdiği için `lg_scratch` altında, yalnız yerelde tutuluyor.
