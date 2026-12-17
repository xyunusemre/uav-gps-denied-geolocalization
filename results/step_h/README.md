# Step H — Campus across imagery sources

Synthetic campus sequence, 599 frames, Esri GeoTIFF (0.5 m/px). No injected outage. Both methods use 256 m tiles, VO and the v2 Kalman gate. The driver reads ground truth for sequence length, validation and scoring. The matcher receives neither labelled position nor labelled heading. Altitude is fixed at 250 m with a 37.497° horizontal FOV.

## Reproduce

Use the input layout in data/README.md, including the Esri map under maps_alt. In this run the dataset path pointed to an external copy of the campus folder with the same ground_truth.csv. Run from the repository root. The first learned run downloads ALIKED and LightGlue weights.

```powershell
$env:TORCH_HOME = "$PWD\.torch"
$py = ".\.venv-lg\Scripts\python.exe"
& $py uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --search tiles --blind none --runs lg_kf --out lg_scratch/esri
python uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --search tiles --blind none --runs sift_kf --out lg_scratch/sift
& $py -m unittest discover -s tests
```

Environment used for learned matching on Windows with Python 3.14, base requirements and Kornia 0.9.2 already installed:

```powershell
python -m venv --system-site-packages .venv-lg
.\.venv-lg\Scripts\python -m pip install torch==2.14.1+cu126 torchvision==0.29.1+cu126 --index-url https://download.pytorch.org/whl/cu126
```

## Method

The lg and lg_kf runs require --search tiles. ALIKED extracts up to 1024 features per 2x upsampled tile. Cold start searches headings every 30 degrees. Each heading ranks map tiles by descriptor similarity and checks up to five with LightGlue. A 4-DoF RANSAC similarity must have at least 15 inliers within 3 map pixels and scale within 20% of the altitude prior. Search exits early at 35 inliers. Tracking uses the projected forward direction and up to two nearby tiles. Global recovery retries after five consecutive misses and then every ten misses. A failed measurement falls through to the existing VO/Kalman path.

FPS excludes map preprocessing. The learned path rereads colour frames inside the loop. SIFT used preloaded grayscale frames and ran concurrently with CPU testing, so timing is descriptive only. No real DJI imagery was used here.

Regression on the original Google map: combined ORB and SIFT tile runs before and after integration produced byte-identical 599-row final_metrics.csv on this machine (SHA-256 a94c075302feb34a2185ec96729fe3b918fba9600b917814e02632bfdafac2ba).

## Results

| Configuration | MAP | VO | LOST | Mean error | RMSE | Maximum | Heading MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| SIFT + VO + KF | 0 | 0 | 599 | — | — | — | — |
| ALIKED + LightGlue + VO + KF | 449 | 150 | 0 | 1.66 m | 1.91 m | 7.29 m | 0.88° |

GTX 1650 Ti, 2.61 FPS after 19.89 s preparation (66 tiles). MAP mean error was 1.53 m and VO mean error 2.06 m. The 95th percentile was 3.29 m. The longest VO span lasted 45 frames (184–228). All nine errors above 5 m were at frames 229–237, including two accepted MAP estimates (229 and 237). The maximum was frame 236 in VO. These are errors of the fused output. Investigate this recovery interval before drawing conclusions about robustness on other routes.
