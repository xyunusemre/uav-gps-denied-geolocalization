# Step G (December 2026)

Code: `uav_final_pipeline_v2.py` with the step-G options (defaults reproduce v2 exactly), `tools/dji_to_dataset.py`, `tools/oracle_match.py`.
Pipeline runs: four-core Linux VM, OpenCV 5.1; FPS values are comparable only among themselves (repeated runs of the same configuration differ by about 5 %).
Oracle test (E9): two-core Linux container, CPU only, PyTorch 2.16 + kornia 0.9.2.
Summary of all runs: `step_g_tum_kosular_ozet.csv` (Turkish column names as in step F, plus `Arama`, `Eslestirme/kare`, `Aday nokta/kare`, `Yeniden konumlama` and the kidnapping columns).

## Regression

With the default options the modified pipeline reproduces v2: `v3_k_sift` is identical frame by frame to the v2 run (lock 98.5 %, MAE 0.32 m, max 1.00 m); `v3_k_orb` has the same modes in every frame and the same summary (89.5 %, 0.65 m, 1.71 m), with per-frame differences up to 0.02 m from the randomness of MAGSAC.

## E7: tile search (campus, Google map)

| Run | Search | FPS | Lock (MAP %) | MAE (m) | Max (m) | Map keypoints compared per frame |
|---|---|---:|---:|---:|---:|---:|
| `v3_k_orb_roioff` | whole map every frame | 9.0 | 81.1 | 0.60 | 2.48 | 24 000 |
| `v3_k_orb` | fixed windows (v2) | 24.8 | 89.5 | 0.65 | 1.71 | 5 397 |
| `v3_k_orb_tiles` | tiles | 34.6 | 89.5 | 0.65 | 2.89 | 3 041 |
| `v3_k_sift` | fixed windows (v2) | 9.3 | 98.5 | 0.32 | 1.00 | 1 132 |
| `v3_k_sift_tiles` | tiles | 10.5 | 99.0 | 0.32 | 0.90 | 485 |

Tile search: the map is split into 256 m tiles with 50 % overlap (66 tiles). While tracking, the frame is matched against the map keypoints inside a circle of radius 3σ + v_max·(1 + failed frames) + half the footprint diagonal around the prediction; if that fails, the 3×3 and then the 5×5 neighbouring tiles are tried. After 5 failed frames in a row, or with no prediction, the frame is matched once against the whole map, the matches vote for tiles and the 5 tiles with most votes are verified separately (MAGSAC++ per tile). The larger maximum error of ORB with tiles comes from a few frames (1.5–2.9 m) matched against a smaller candidate set.

## E10: kidnapping (campus, ORB + VO + KF, no outage, position forgotten every 50 frames)

| Run | FPS | Lock (MAP %) | MAE (m) | Kidnaps | Mean / max frames to relock | False locks (> 5 m) |
|---|---:|---:|---:|---:|---|---:|
| `e10_orbkf_roi` | 17.1 | 89.8 | 0.58 | 11 | 0.09 / 1 | 0 |
| `e10_orbkf_tiles` | 19.3 | 89.1 | 0.62 | 11 | 0.27 / 2 | 0 |

On the synthetic Google map a whole-map search already relocks at once; the test needs a harder map (Sapanca, Esri) to separate the two strategies.

## E11: real frames (DJI Air 3S, video 0021, 116 frames, 58–89 m)

No configuration locks a single frame: SIFT and ORB, constant or per-frame barometric altitude, SIFT at full or reduced scale, Google or Esri map (`e11_*`). Even when the frame is scaled to the map resolution, rotated north-up and matched only against a 300 m crop around the true position, SIFT finds at most 5–8 consistent matches with positions 36–241 m off. Reasons visible in the images: at 58–89 m the frame covers only 84–128 m (170–255 map pixels), most of it a uniform court; the court has been repainted (bright blue with red areas today, grey-blue on the Google map, red on the Esri map).

## E9: oracle test, SIFT vs ALIKED + LightGlue (`oracle_results.csv`)

Frame scaled to 0.25 m/px, rotated north-up with the compass heading, matched against a 300 × 300 m crop centred on the true position (map upsampled ×2). Registered = at least 15 inliers and centre error below 10 m.

| Pair | SIFT | ALIKED + LightGlue |
|---|---|---|
| synthetic frame vs Google map (4 frames) | 4 of 4, 0.2–0.5 m | 4 of 4, 0.2–0.5 m |
| synthetic frame vs **Esri** map (4 frames) | 0 of 4 | **3 of 4, 1.1–2.4 m** |
| real 0021 frame vs Google or Esri map (3 frames each) | 0 of 6 | 0 of 6 |

ALIKED + LightGlue took 2.2–3.7 s per pair on two CPU cores with 2048 keypoints; on a GPU it is much faster. It is not rotation invariant, so the frame must be rotated with the heading (a magnetometer works without GNSS).

## Commands

```bash
python uav_final_pipeline_v2.py --dataset kampus --runs sift --out v3_k_sift                        # regression
python uav_final_pipeline_v2.py --dataset kampus --runs orb --search tiles --out v3_k_orb_tiles     # E7
python uav_final_pipeline_v2.py --dataset kampus --runs orb --roi off --out v3_k_orb_roioff        # E7
python uav_final_pipeline_v2.py --dataset kampus --runs orb_kf --blind none --kidnap 50 --search tiles --out e10_orbkf_tiles
python uav_final_pipeline_v2.py --dataset real_basket_0021 --runs sift,orb --blind none --alt-source sensors --sift-scale auto --out e11_google_auto
python tools/oracle_match.py e9_test --matchers sift,aliked_lg --sign -1 --out oracle_results.csv
```
