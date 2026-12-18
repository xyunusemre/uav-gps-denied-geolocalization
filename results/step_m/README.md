# Step M — Automatic ORB / LightGlue selection

Use --runs auto_kf --search tiles. The matcher starts with ORB and uses only online tracking evidence. On a missing initial fix it tries LightGlue immediately. With an existing fix, two preceding misses and a failed current ORB attempt trigger a probe, as does lost optical flow, subject to a 12-frame retry delay after failed probes. An accepted alternative measurement changes the primary for the next frame. While LG is primary, ORB is probed every 30 frames, sooner after repeated LG misses. Scheduled skips do not count as misses. A simulated kidnapping resets the router. VO uses the current primary's resolution and scale model, with the preceding frame resized from its original when switching.

The primary CSV field records the choice at the start of the frame. Source records the accepted measurement after geometric validation and Kalman gating. A blank source means there was no accepted map measurement.

## Paired full runs

Single sequential runs, no injected outage, GTX 1650 Ti, torch 2.14.1+cu126 for ALIKED and LightGlue. OpenCV ran ORB, optical flow and geometric verification on CPU. FPS excludes frame preload and map preprocessing. Auto prepares both feature banks. Timings are indicative and do not establish a sustained minimum.

| Route | Method | FPS | Mean error m | RMSE m | Max m | ORB / LG locks |
|---|---|---:|---:|---:|---:|---:|
| Campus Esri | Auto | 15.01 | 1.56 | 1.65 | 2.77 | 0 / 109 |
| Campus Esri | Adaptive LG | 16.96 | 1.56 | 1.65 | 2.77 | 0 / 109 |
| Sapanca | Auto | 12.19 | 1.28 | 1.98 | 8.08 | 257 / 5 |
| Sapanca | ORB | 12.69 | 1.30 | 2.00 | 8.08 | 269 / 0 |

On campus, LG initialized frame 0. In Sapanca, LG acquired the fix at frame 407 and ORB took over at 437. Both Sapanca configurations exceeded 5 m on 25 frames. All four runs produced positions throughout. Sapanca has 448 frames and 450 reference rows, so we used rows 0–447. These are synthetic routes previously used during development.

## Reproduce

See Step H for the environment. Use the standard data layout or an absolute dataset path. Each pair uses identical frames and reference map. Run from the repository root.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:MPLBACKEND = "Agg"
$env:OMP_NUM_THREADS = "4"
$py = ".\.venv-lg\Scripts\python.exe"
foreach ($run in "auto_kf","adaptive_kf") {
    & $py uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --runs $run --search tiles --blind none --out "lg_scratch/esri_$run"
}
foreach ($run in "auto_kf","orb_kf") {
    & $py uav_final_pipeline_v2.py --dataset coastal_agri --runs $run --search tiles --blind none --out "lg_scratch/sapanca_$run"
}
& $py -m unittest discover -s tests
& $py tools/compare_step_m.py
```

The comparison script validates and summarizes the four archived CSV pairs in results/step_m.
