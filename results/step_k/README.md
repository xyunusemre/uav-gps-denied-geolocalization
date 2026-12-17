# Step K — Adaptive LightGlue on Esri

599 synthetic nadir campus frames, fixed 250 m AGL, Esri GeoTIFF. The labelled trajectory is used by the evaluation harness, never by the scheduler. See Step H for Python setup. On a GTX 1650 Ti the timed frame loop reached 15.93 and 15.87 FPS. This excludes frame preload, map preparation (12.92 and 10.90 seconds) and reporting. Both per-frame CSV files had the same SHA-256. These measurements describe throughput, not a deadline guarantee or independent flight validation.

| Method | FPS | MAE m | RMSE m | P95 m | Max m | MAP frames | Tile comparisons |
|---|---:|---:|---:|---:|---:|---:|---:|
| Step J interval 3 | 8.92 | 1.39 | 1.49 | 2.40 | 2.81 | 153 | 411 |
| Step J interval 7 | 10.90 | 1.67 | 1.93 | 4.25 | 4.68 | 65 | 386 |
| Adaptive | 15.93 | 1.56 | 1.65 | 2.43 | 2.77 | 109 | 226 |

Adaptive estimates were available on all 599 frames, with 490 VO frames and none above 5 m. Mean error increased by 0.17 m relative to interval 3. Keep the fixed mode available for accuracy-sensitive comparisons. This sequence informed tuning, so generalization requires another route.

## Algorithm

After an accepted fix with at least 50 inliers wait six frames, otherwise three. Request an earlier check on weak flow. Every 30 frames without a fix, search globally with the estimated heading. Expand to all angles on initialization, unreliable motion at recovery, or prolonged drift. Tile retrieval scores descriptor batches of up to 16 tiles. During full search the strongest candidate at each angle gets priority. Cold start used nine LightGlue comparisons. Three guided searches used 15 total. Local matching used 202.

VO runs at half resolution, constrains scale using the ratio of consecutive altitudes and estimates translation by median residual. Use positive, synchronized heights above ground. This assumes nadir imagery and locally flat terrain. The measured speedup includes the VO change. Full-resolution adaptive scheduling before optimizing VO and heading ordering gave 11.27 FPS, 1.63 m mean and 5.33 m maximum. Half resolution alone gave 14.00 FPS, 1.82 m mean and 7.61 m maximum.

## Reproduce

Use the campus data layout or pass an absolute dataset path. The repeat also set OPENCV_FOR_THREADS_NUM to 4.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:OMP_NUM_THREADS = "4"
$env:MPLBACKEND = "Agg"
.\.venv-lg\Scripts\python.exe uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --search tiles --blind none --runs adaptive_kf --out lg_scratch/adaptive
.\.venv-lg\Scripts\python.exe -m unittest discover -s tests
```
