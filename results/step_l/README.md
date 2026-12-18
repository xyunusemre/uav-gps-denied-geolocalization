# Step L — Sapanca transfer test

Commit 4472841, synthetic coastal_agri route, local coastal_agri_ref.tif (0.5 m/px), GTX 1650 Ti. The folder contains 448 consecutive frames 0000–0447 and 450 reference records. Only the corresponding first 448 records are scored. The comparison script checks frame numbers and labelled positions and headings against the repository CSV. No artificial outage. Each configuration ran once, sequentially. FPS excludes preload, map preparation and reporting.

| Method | FPS | MAP / 448 | Longest VO span | Mean error m | Max m | Frames above 5 m |
|---|---:|---:|---:|---:|---:|---:|
| Adaptive LG | 6.97 | 10 | 389 | 37.56 | 128.67 | 306 |
| Periodic LG 3 | 5.70 | 15 | 393 | 39.91 | 121.34 | 327 |
| Periodic LG 7 | 6.43 | 2 | 440 | 49.91 | 120.07 | 362 |
| ORB control | 10.46 | 269 | 72 | 1.30 | 8.08 | 25 |

Between accepted adaptive updates at frames 12 and 402, the tracker produced 389 consecutive VO outputs. There were no valid map measurements reaching the Kalman filter during that span. The peak error occurred at frame 398. Twelve full searches consumed 518 of the 770 adaptive tile comparisons. An estimate on every frame does not establish accuracy. The ORB control performed best on this sequence. This compares complete pipelines, including their different VO settings. It does not isolate the cause of failed matches.

## Reproduction

Use the Step H environment and data layout. The recorded runs used an external copy of coastal_agri with identical reference CSV. Set OMP_NUM_THREADS to 4 and MPLBACKEND to Agg. For each row below run the command with the listed method, interval and output name. Output paths keep archived data intact.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:OMP_NUM_THREADS = "4"
$env:MPLBACKEND = "Agg"
foreach ($case in "adaptive_kf,3,adaptive","sparse_kf,3,n3","sparse_kf,7,n7","orb_kf,3,orb") {
    $method,$interval,$name = $case.Split(",")
    .\.venv-lg\Scripts\python.exe uav_final_pipeline_v2.py --dataset coastal_agri --runs $method --search tiles --blind none --hybrid-interval $interval --out "lg_scratch/sapanca/$name"
}
python tools/compare_step_l.py
```

The comparison script reads the archived CSV files in results/step_l.
