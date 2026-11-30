# Adım F (v2) — değişiklikler ve deney sonuçları

Kod: `uav_final_pipeline_v2.py` (orijinal `uav_final_pipeline.py` ve eski sonuç klasörleri değiştirilmedi).
Tüm koşular aynı makinede (2 çekirdekli VM, OpenCV 5.0.0) yapıldı; FPS değerleri yalnızca kendi aralarında karşılaştırılabilir.
Toplu özet: `v2_tum_kosular_ozet.csv`. Her koşunun klasöründe `final_summary.csv`, `final_metrics.csv`, `final_benchmark.png` var.

## v2'de ne değişti?
1. **ORB + VO + KF** yapılandırması eklendi (`--runs orb_kf`).
2. **ROI aç/kapa** bayrağı: `--roi on|off` (araştırma sorusu için ablasyon).
3. **Tutarlılık kontrollü yeniden kilitlenme** (`--gate v2`, varsayılan): kapıdan geçemeyen ölçüm ancak son 3 reddedilen ölçümün
   (ölçüm − tahmin) farkı birbirine 10 px'ten yakınsa ve en az 20 inlier varsa kabul edilir. Eski kural `--gate legacy`.
4. **Ölçek ön bilgisi irtifadan**: `--alt 250 --hfov 37.497` → ORB küçültme oranı ve homografi determinant sınırları otomatik
   hesaplanır (250 m'de v1 ile aynı değerler: 0.40 ve 0.005–0.50). Ground truth dosyası okunmaz.
5. İsimlendirme: "SIFT" → "SIFT (+VO yedek)" (eşleşme başarısız olunca VO devreye giriyor).
6. `--map` ile farklı referans harita, `--out` ile ayrı çıktı klasörü, `--limit` ile hızlı deneme, `--video` isteğe bağlı.

## Yeniden üretmek için
```
python uav_final_pipeline_v2.py --dataset kampus --runs sift,orb,sift_kf,orb_kf
python uav_final_pipeline_v2.py --dataset kampus --runs sift,orb --roi off --out step_f_kampus_roioff
python uav_final_pipeline_v2.py --dataset coastal_agri
python make_esri_utm_map.py
python uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --runs sift,orb --out step_f_esri
python diag_cross_source.py
```
