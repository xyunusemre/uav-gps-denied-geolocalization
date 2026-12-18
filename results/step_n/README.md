# Step N — Frame profiling and CUDA vision experiments

The existing auto_kf router still runs ALIKED and LightGlue on the GTX 1650 Ti. OpenCV 5.1 has no CUDA devices in this Python environment. The optional kernels in tools/vision.cu use the NVRTC library bundled with PyTorch 2.14.1+cu126 through the private torch.cuda._compile_kernel interface. Other PyTorch versions may require changes. ORB detection, description and Shi–Tomasi corner selection remain on the CPU. CUDA Hamming search compares 256-bit descriptors and returns the nearest two with deterministic index ordering. The optional GPU flow uses four pyramid levels, a 21x21 patch and forward/backward Lucas–Kanade. Its floating-point results can change the subsequent trajectory.

| Folder | --cuda-vision | Optical flow | --reuse-color |
|---|---|---|---|
| baseline | off | OpenCV | no |
| cuda | both | CUDA | yes |
| orb | orb | OpenCV | yes |
| split | split | CUDA at full size, OpenCV at half size | yes |

The orb option preserves both reference per-frame CSV files exactly on these synthetic sequences. Reuse retains BGR frames instead of grayscale frames and converts to gray in the loop. It avoids decoding a PNG again for each LG call at a cost of about 1.03 GiB extra RAM for 599 frames at 1280 x 720. Speedups combine this change and CUDA acceleration. The original settings remain the default.

## Timing

One full run per configuration per route, sequentially, in the same order as the table. Each run includes initial localization. FPS is measured over the processing loop, excluding frame preload, map preparation, kernel compilation and output generation. This benchmark measures average throughput rather than a guaranteed per-frame deadline. Read comparison.csv for latency percentiles and the number of frames above 66.67 ms.

Each auto_ms.csv reports frame wall times in milliseconds. stages_ms.csv averages over all frames including skipped stages. GPU results are consumed on the CPU before the matching and flow calls return. Measurements include transfers and are not isolated kernel timings. Prepare covers frame handling, corners covers feature selection, flow covers both directions, motion covers the remaining VO work and prediction. ORB extraction includes resize and CLAHE. ORB match includes KNN and for CUDA also the ratio test. ORB verify covers homography estimation. Routing includes remaining search, filtering and bookkeeping. Decode is repeated color loading. LG includes ALIKED, tile scoring, LightGlue and geometry. Fusion includes correction and accounting.

## Reproduce

Use the Step H GPU environment. The original runs used external copies of both datasets. The archived evaluation script checks the frame IDs and coordinates against Step M. Run from the repo root with the standard dataset layout.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$env:OMP_NUM_THREADS = "4"
$env:MPLBACKEND = "Agg"
$py = ".\.venv-lg\Scripts\python.exe"
foreach ($case in "baseline,off","cuda,both","orb,orb","split,split") {
    $folder,$mode = $case.Split(",")
    $options = @("--profile","--runs","auto_kf","--blind","none","--search","tiles","--cuda-vision",$mode)
    if ($mode -ne "off") { $options += "--reuse-color" }
    & $py uav_final_pipeline_v2.py @options --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --out "lg_scratch/$folder/esri"
    & $py uav_final_pipeline_v2.py @options --dataset coastal_agri --out "lg_scratch/$folder/sapanca"
}
& $py -m unittest discover -s tests
& $py tools/compare_step_n.py
```

## Results

| Route | Profile | FPS | Mean error m | Max m | Frames above 66.67 ms |
|---|---|---:|---:|---:|---:|
| Campus Esri | baseline | 14.06 | 1.5575 | 2.7690 | 178/599 |
| Campus Esri | both | 18.88 | 2.0030 | 7.4176 | 155/599 |
| Campus Esri | orb | 18.10 | 1.5575 | 2.7690 | 154/599 |
| Campus Esri | split | 18.32 | 1.5575 | 2.7690 | 155/599 |
| Sapanca | baseline | 12.24 | 1.2806 | 8.0848 | 169/448 |
| Sapanca | both | 21.35 | 1.2796 | 8.0484 | 19/448 |
| Sapanca | orb | 15.79 | 1.2806 | 8.0848 | 75/448 |
| Sapanca | split | 19.71 | 1.2796 | 8.0484 | 38/448 |

Use split for throughput with comparable position errors on these routes. Use orb for identical outputs. Running GPU LK at half resolution changed 30 Esri frame modes and increased the number of errors above 5 m from zero to 46. Further validation on other sequences is needed. In split mode the main remaining costs were learned matching on Esri (40.40 ms/frame) and CPU corner selection on Sapanca (22.38 ms/frame).
