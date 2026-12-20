# Results

Tables of the runs reported in the second report (code version v2). Each run folder holds `final_summary.csv` (one row per configuration and frame subset) and `final_metrics.csv` (ground truth, estimate, error, mode and inlier count of every frame). The benchmark figures and videos are not included because they show the map imagery.

## `step_f/` (two-core Linux VM, OpenCV 5.0.0)

| Folder | Scenario | Map | Configuration | Notes |
|---|---|---|---|---|
| `k_sift`, `k_orb` | campus | Google | SIFT, ORB | E2 |
| `k_siftkf_v2`, `k_orbkf_v2` | campus | Google | SIFT / ORB + VO + KF | E2, E4 (outage 200–270) |
| `k_siftkf_legacy` | campus | Google | SIFT + VO + KF | first relocking rule (`--gate legacy`) |
| `k_sift_roioff`, `k_orb_roioff` | campus | Google | SIFT, ORB | E3, search window off |
| `c_sift`, `c_orb` | Sapanca | Google | SIFT, ORB | E5 |
| `c_siftkf_v2`, `c_orbkf_v2` | Sapanca | Google | SIFT / ORB + VO + KF | E5 |
| `c_siftkf_legacy`, `c_orbkf_legacy` | Sapanca | Google | SIFT / ORB + VO + KF | first relocking rule |
| `e_sift`, `e_orb` | campus | Esri | SIFT, ORB | E6, map from a different source |

`v2_tum_kosular_ozet.csv` collects the summaries of all runs; `README_step_f.md` lists the changes of v2 and the commands (in Turkish).

## `native_windows_kampus/`

The four campus configurations run natively on Windows on the same laptop (Intel Core i7-10750H).

## Column names

The tables use Turkish column names: `Kume` subset of frames, `Yontem` configuration, `Kare` number of frames, `MAP (%)` share of frames with an accepted map match, `VO (%)` share carried by visual odometry, `LOST (%)` share without an estimate, `Ort. Inlier (MAP)` mean inlier count, `MAE`, `RMSE`, `Maks. Hata` mean, RMS and maximum position error (m), `MAE-MAP` / `MAE-VO` mean error in each mode, `Heading MAE (deg)` mean absolute heading error.

## `step_o/`

Real DJI flights, step O (Turkish): video inventory, camera and scale checks, ground-plane datasets of two oblique clips and initial-fix tests. Only summary tables without coordinates are kept here; see `step_o/README.md`.

## `step_p/`

Step P (Turkish): blind GNSS-free search of single real frames over the whole campus map with ALIKED + LightGlue and SuperPoint + LightGlue on the GPU. See `step_p/README.md`.

## `step_q/`

Step Q (Turkish): GNSS outage test on the DJI clips 0022 and 0018 (VO, ORB and ALIKED relock, Esri and Google maps) and a positive control with canvases rendered from the map. Per-frame tables hold only frame index, time, mode, match counts and errors, no coordinates. See `step_q/README.md`.

## `step_r/`

Step R (Turkish): footprint rule from map-to-map matching (Esri against Google and back) with ALIKED + LightGlue and ORB, by footprint width, shape and heading error. Per-query tables hold a random point index, width, match counts, error and outcome, no coordinates. See `step_r/README.md`.

## `step_s/`

Step S (Turkish): blind initial fix by footprint width, from map-to-map matching over the whole campus map (no position prior). Per-query tables hold a random point index, width, inlier counts, error and outcome, no coordinates. See `step_s/README.md`.

## `step_t/`

Step T (Turkish): temporal voting over blind-search candidates of the 29 labelled UAV-folder frames and their neighbours, and query-size tests. Tables hold frame names, inlier counts, support counts and errors; candidate positions and the query list stay in `lg_scratch`. See `step_t/README.md`.
