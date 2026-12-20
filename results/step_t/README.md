# Adım T — UAV klasöründeki 29 etiketli karede zamansal oylama

Tarih: 20.12.2026. Gerçek görüntü (üçüncü taraf kampüs videoları: giris_full, video2, video3). GNSS yok; etiketler (elle tıklanmış kare merkezi) yalnızca puanlamada okunur.

## Soru

Adım P'de tek kare kör arama (ALIKED+LightGlue, tüm kampüs haritası) 29 karenin 4'ünü 5 m içinde buldu. 3 karede bölge doğruydu ama merkez 55–62 m kaymıştı; 2 karede yanlış yere kilitlendi (990 m ve 1623 m). Yanlış kilitler 15–19 inlier ile oluşmuştu. İnlier eşiğini 20'ye yükseltmek bunları elerdi, ama 15 inlier'lı doğru bir sonucu da kaybettirirdi.

Soru: aynı videonun komşu kareleri (±1–2 s) aynı yeri gösteriyorsa, bu yanlış kilitleri doğruları kaybetmeden eleyebilir mi?

## Yöntem

- **Kare zamanları:** etiketli karelerin videodaki zamanı görüntü karşılaştırmasıyla bulundu (`kare_zamanlari.csv`).
  - giris_full'da kareler sahnenin ilk karesi; komşular +0,5 / +1 / +1,5 / +2 s.
  - video2 ve video3'te kareler sahnenin ortası; komşular −2 / −1 / +1 / +2 s.
  - Komşular aynı sahnenin içinden alındı. 29 karenin hepsine 4 komşu düştü; toplam 145 sorgu.
- **Kör arama:** Adım P protokolü aynen kullanıldı (`tools/step_p_blind_search.py`): karo 1200, adım 600, 640 piksel, dört dönüş, MAGSAC homografi, ayak izi makullük kontrolü, en az 15 inlier. Yeni `--topk 5` seçeneği her karenin 5 farklı adayını da kaydeder. Varsayılan çıktı değişmedi; seg_25 ve seg_27 Adım P ile aynı sonucu verdi.
- **Oylama** (`tools/step_t_vote.py`, kurallar sonuçlara bakılmadan sabitlendi):
  - Bir aday, komşu karenin adaylarından biri R0 + V·|Δt| içindeyse o komşudan destek alır. R0 = 25 m, V = 15 m/s.
  - **P:** karenin kendi en iyi adayı (Adım P).
  - **V1:** P, ancak en az 2 komşu destekliyorsa; yoksa ret.
  - **V2:** karenin 5 adayından en çok desteklenen; en az 2 destek yoksa ret.
- Sınıflar: doğru < 5 m, yakın 5–15 m, bölge 15–100 m, yanlış > 100 m, ret.
- Ortam: Windows, GTX 1650 Ti, CUDA, OpenCV 5.1.0; sorgu başına ortalama 16,2 s.

## Sonuçlar (`oylama.csv`, `oylama_ozet.csv`, `oylama_duyarlilik.csv`, `kor_arama_komsular.csv`)

| Kural | Doğru < 5 m | Yakın | Bölge (55–62 m) | Yanlış | Ret |
|---|---|---|---|---|---|
| P (Adım P) | 4 | 0 | 3 | 2 | 20 |
| V1 | 4 | 0 | 3 | **0** | 22 |
| V2 | 4 | 0 | 3 | **0** | 22 |

- Elenen yanlış kilitler:
  - v2_35: 15 inlier, 1623 m, komşu desteği 0.
  - v3_09: 19 inlier, 990 m, komşu desteği 0.
- Korunan zayıf doğru: v2_37, 15 inlier, 1,51 m, 2 komşu desteği. Adım P'deki "eşiği yükselt" çözümü bunu kaybettirirdi.
- Diğer doğrular: seg_25 (3,13 m, 2 destek), seg_27 (2,86 m, 4 destek), v2_31 (2,45 m, 4 destek).
- "Bölge" sınıfındaki üç kare (seg_09, seg_28, v2_04) 2–4 komşudan destek aldı. Yani yer doğru bulunuyor, kayma sistematik. Muhtemel neden eğik karede kare merkezinin eşleşen bölgeden uzakta kalması (kaldıraç), Adım Q'daki gibi. Doğrulanmadı.
- **Duyarlılık:** denenen 6 ayarın hiçbirinde yanlış kilit kalmadı (R0 15–100 m, V 10–25 m/s, destek ≥1–3). Daha sıkı ayarlar doğru sonuç kaybettirdi (R0 = 15, V = 10: 3 doğru; destek ≥3: 2 doğru).
- **Kapsama:** 29 etiketli karenin yalnızca 9'unda, 116 komşunun 27'sinde aday çıktı. Oylama yeni doğru eklemedi; V2 hiçbir karede farklı bir aday seçmedi. Eksik bulmanın sebebi kör aramanın kendisi.

## Sorgu boyutu denemeleri (yalnız 29 etiketli kare, tek kare kararı)

Adım P sorguyu ve karoları aynı boyuta (640 piksel) küçültür. Bu durumda sorgu, karolardan 1,4–3,3 kat daha ince çözünürlükte kalır. Yeni `--qproc` seçeneği sorguyu ayrıca küçültür.

| Ayar | Doğru | Yakın | Bölge | Yanlış | Ret | Sorgu başına |
|---|---|---|---|---|---|---|
| 640 piksel (Adım P) | 4 | 0 | 3 | 2 | 20 | 16,1 s |
| karo ve sorgu 960 piksel | 1 | 0 | 1 | 0 | 27 | 20,7 s |
| sorgu 320 piksel | 3 | 0 | 1 | 1 | 24 | 9,4 s |
| sorgu 448 piksel | 4 | 1 | 6 | 0 | 18 | 11,6 s |

- 448 pikselde daha çok kare bulundu: 11 karede aday var (640'ta 9). Yanlış kilit yok. Doğrular aynı dört kare.
- 960 piksel belirgin şekilde kötü. Sabit 2048 anahtar nokta büyük görüntülerde seyreliyor; Adım R'deki gözlemle uyumlu.
- 320 piksel daha kötü ve bir yanlış kilit üretti.

## Sorgu 448 pikselde oylama (`oylama_q448.csv`)

Komşular da 448 pikselde arandı (116 sorgu), sonra aynı kuralla oylandı.

| Kural | Doğru | Yakın | Bölge | Yanlış | Ret |
|---|---|---|---|---|---|
| P (448) | 4 | 1 | 6 | 0 | 18 |
| V1 / V2 (448) | 4 | 1 | 4 | 0 | 20 |

- Oylama iki bölge sonucunu (seg_23 ve v2_14) yeterli destek bulamadığı için reddetti. Bunlar doğru bölgedeydi (33 m ve 39 m), yani oylama burada iki doğru bölge sonucunu kaybettirdi.
- 640 piksel + oylama ile karşılaştırma: doğru bölgede (< 100 m) kalan kare 7'den 9'a çıktı. 5 m içindeki doğru sayısı değişmedi (4).

## Kesin bulgular

1. Komşu karelerle zamansal oylama, bu veride kör aramanın iki yanlış kilidini de eledi ve hiçbir doğru sonucu kaybettirmedi (yanlış 2 → 0, doğru 4 → 4).
2. Oylama bulma oranını artırmadı: 640 pikselde 29 karenin 20'sinde tek kare de, komşular da aday vermedi. Sorguyu 448 piksele küçültmek, yanlış kilit üretmeden daha çok kareyi doğru bölgede buldu (oylamadan sonra 7 yerine 9). Ama 5 m içindeki doğru sayısı 4'te kaldı.
3. Adım P'nin hata değerleri float32 yuvarlama yüzünden 0,5 m'ye kadar sapıyordu. Düzeltildi; ALIKED için "3 m içinde 4/29" yerine "5 m içinde 4/29 (3 m içinde 3/29)" (Adım P README'ye not eklendi).

## Sınırlar

- 29 kare ve 2 yanlış kilit küçük bir örnek. Oylamanın yanlış eleme gücü daha çok veriyle doğrulanmalı.
- Komşular aynı videodan gelir. Aynı nedenle yanlış eşleşen ardışık kareler (tekrar eden doku) oylamayı yanıltabilir; burada görülmedi.
- Bu videolar üçüncü taraf kaydıdır; telemetri ve kamera bilgisi yoktur.

## Komutlar

```
.venv-lg\Scripts\python.exe -u tools\step_p_blind_search.py --queries lg_scratch\step_t\queries_t.csv --map "%UAV%\maps\campus.png" --meta "%UAV%\maps\campus_meta.json" --topk 5 --out lg_scratch\step_t\aliked_t1200_topk
python tools/step_t_vote.py --results lg_scratch/step_t/aliked_t1200_topk/blind_results.csv --queries lg_scratch/step_t/queries_t.csv --meta ../UAV/UAV/maps/campus_meta.json --out lg_scratch/step_t/oylama.csv
```

Sorgu listesi ve aday konumları yerel klasörde (`lg_scratch/step_t`) kaldı. İçlerinde koordinatlar ve kişisel klasör yolları olduğu için Git'e eklenmedi.

Diğer iş dosyaları: `run_step_t_p960.cmd`, `run_step_t_qproc.cmd`, `run_step_t_q448_komsu.cmd`. Sorgu boyutu denemelerinin kare bazında sonuçları `sorgu_boyutu_kareler.csv` içinde (hata float64 ile hesaplandı).
