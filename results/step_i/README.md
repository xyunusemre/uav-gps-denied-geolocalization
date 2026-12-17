# Step I — ORB and periodic LightGlue on Esri

Each method ran once, sequentially, on the same 599 synthetic campus frames with the Esri map, default 256 m tiles, VO, Kalman fusion and no injected outage. NVIDIA GTX 1650 Ti, PyTorch 2.14.1+cu126. FPS covers the frame loop, excluding map preparation. Timing is indicative. The rerun of commit cca871b reproduced the Step H metrics CSV byte for byte.

| Method | FPS | MAP | VO | LOST | MAE m | RMSE m | P95 m | Max m | Frames above 5 m |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| lg_kf | 2.87 | 449 | 150 | 0 | 1.66 | 1.91 | 3.29 | 7.29 | 9 |
| hybrid_kf | 7.02 | 153 | 446 | 0 | 1.39 | 1.49 | 2.40 | 2.81 | 0 |
| sparse_kf | 8.86 | 153 | 446 | 0 | 1.39 | 1.49 | 2.40 | 2.81 | 0 |

The hybrid searches locally with ORB around the predicted centre. In the absence of a valid ORB transform, the learned matcher normally runs every three frames. Without a prior or a successful VO step it can run immediately. Both scheduled modes retry global search every 30 consecutive misses by default (six times --reloc-after), versus after five and every ten thereafter for lg_kf. The comparison with lg_kf therefore includes both scheduling changes.

All 153 accepted hybrid map updates came from LightGlue. ORB made 598 local comparisons. Removing ORB while keeping the schedule gave identical per-frame estimates, modes, inliers and LG call counts. Both scheduled runs used LG on 201 frames, with 411 tile comparisons and up to 51 consecutive VO frames. A lower MAP fraction is partly a consequence of skipping checks. The lower errors on this trajectory may not generalize to longer outages or real imagery.

## Reproduction

Use the Step H environment and campus data layout. The original runs used a separate copy of the campus dataset. Output directories below are for new runs. To check the archived results run python tools/compare_step_i.py.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:OMP_NUM_THREADS = "4"
$env:MPLBACKEND = "Agg"
foreach ($run in "lg_kf","hybrid_kf","sparse_kf") {
    .\.venv-lg\Scripts\python.exe uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --search tiles --blind none --runs $run --hybrid-interval 3 --out "lg_scratch/$run"
}
```

Positive control on the campus Google map (first 15 frames): LG initialized frame 0 and ORB provided all subsequent 14 accepted map updates. This checks routing only.
