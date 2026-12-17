# Step J — LightGlue interval sweep

Four sequential runs on commit dc90541, GTX 1650 Ti, CUDA 12.6, 599 synthetic campus frames per run, Esri map, no artificial outage. Timings cover the frame loop and exclude map preparation. Single runs are descriptive, especially the 0.11 FPS difference between 7 and 10. The interval controls routine matching. Loss of motion tracking and global retries can trigger extra work.

| Interval | FPS | MAP / 599 | MAE m | P95 m | Max m | Above 5 m |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 8.92 | 153 | 1.39 | 2.40 | 2.81 | 0 |
| 5 | 9.72 | 91 | 1.79 | 4.17 | 8.69 | 10 |
| 7 | 10.90 | 65 | 1.67 | 4.25 | 4.68 | 0 |
| 10 | 10.79 | 44 | 3.25 | 15.22 | 17.17 | 95 |

All runs returned positions for all frames. The interval 3 output reproduced Step I exactly. Choose 3 to preserve accuracy or consider 7 if the higher error is acceptable. The latter was 4.10 FPS short of 15. At intervals 7 and 10, LightGlue ran on 89 and 62 frames respectively but both required 386 tile comparisons. The longest VO-only span increased from 111 to 130 frames.

## Reproduction

Use the Step H environment with the campus dataset layout. The benchmark used an external copy of those frames. Run from the repo root. The comparison script validates the archived per-frame files and writes comparison.csv.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:OMP_NUM_THREADS = "4"
$env:MPLBACKEND = "Agg"
foreach ($i in 3,5,7,10) {
    .\.venv-lg\Scripts\python.exe uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --runs sparse_kf --search tiles --blind none --hybrid-interval $i --out "lg_scratch/n$i"
}
python tools/compare_step_j.py
```
