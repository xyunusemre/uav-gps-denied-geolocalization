# UAV Vision-Based Geo-Localization in GPS-Denied Environments

Estimating the latitude, longitude and heading of a UAV **without GNSS** by matching the frames of a downward-looking (nadir) camera to a georeferenced satellite map, and bridging frames without a reliable match with visual odometry and a Kalman filter.

SWE402 Senior Design Project, Department of Software Engineering, Sakarya University (2026–2027 Fall).
**Author:** Yunus Emre KAHRAMAN (B221202026) · **Supervisor:** Prof. Dr. Devrim AKGÜN

<p align="center"><img src="docs/figures/fig_architecture.png" width="430" alt="Pipeline architecture"></p>

## Method in brief

For every camera frame the pipeline:

1. **Pre-processes** the frame: masks the static logo band (rows ≥ 650); for ORB it applies CLAHE and resizes the frame so that the frame–map scale gap is about 1.5 (scale derived from altitude and field of view, never from the ground truth).
2. **Extracts features**: SIFT (10 000 map / 1500 frame keypoints) or grid-ORB (4 × 6 grid × 1000 map keypoints, 1500 per frame).
3. **Matches inside a search window** around the previous estimate (±300 px → ±600 px → whole map) with Lowe's ratio test (0.75 SIFT, 0.80 ORB).
4. **Verifies geometry**: MAGSAC++ homography (5 px threshold), determinant and perspective checks, 4-DoF refit for weak ORB solutions.
5. **Fuses** the map measurement with pyramidal Lucas–Kanade visual odometry (4-DoF, forward–backward check) in a Kalman filter with a Mahalanobis gate (γ = 25) and a consistency-checked relocking rule.
6. **Outputs** position and heading (frame centre and a probe point mapped through the homography → UTM 35N → WGS84).

A full description, the requirements, the UML design and all experiments are in the report: [`docs/SWE402_Report2_B221202026_YunusEmreKAHRAMAN.pdf`](docs/SWE402_Report2_B221202026_YunusEmreKAHRAMAN.pdf) (Turkish version in the same folder).

## Preliminary results (v2, synthetic flights)

| Scenario | Configuration | FPS* | Locked to map | Mean error | Max error |
|---|---|---:|---:|---:|---:|
| Campus, 599 frames, 1.09 km | SIFT | 7.6 | 98.5 % | 0.32 m | 1.00 m |
| | ORB | 16.8 | 89.5 % | 0.65 m | 1.71 m |
| | SIFT + VO + KF (outage 200–270) | 7.1 | 86.6 % | 0.33 m | 1.03 m |
| | ORB + VO + KF (outage 200–270) | 14.9 | 78.5 % | 0.64 m | 1.15 m |
| Sapanca lakeshore, 448 frames, 1.82 km | SIFT | 5.8 | 32.4 % | 20.89 m | 54.79 m |
| | ORB | 10.4 | 64.5 % | 1.31 m | 6.97 m |

\*Two-core VM on an Intel Core i7-10750H; a native run of ORB on the same laptop reached 23.8 FPS.
Switching the search window off makes ORB 3.5× slower and lowers its lock rate from 89.5 % to 81.1 %.
With a reference map from a different provider (Esri World Imagery) the classical features register no frame, the main open problem for the next phase.
All per-run tables are in [`results/`](results).

## Repository layout

```
uav_final_pipeline_v2.py   main pipeline (all experiments are selected with command-line options)
make_esri_utm_map.py       resamples the Esri campus map onto the reference grid (experiment E6)
diag_cross_source.py       diagnostic: SIFT matching on Google vs Esri maps around the true position
datasets/                  ground truth of both scenarios; imagery is not included (see data/README.md)
data/README.md             how to obtain and place the frames and maps
results/                   summary and per-frame result tables of the reported runs
docs/                      reports (PDF) and design figures
legacy/                    first pipeline version, kept for reference
```

## Installation

Python 3.10 or newer.

```bash
pip install -r requirements.txt
```

Developed and tested with OpenCV 5.0.0, NumPy 2.2, pandas 2.3, Matplotlib 3.10 and Pillow 12. `rasterio` is optional; without it GeoTIFF files are read with Pillow.

## Data

The camera frames and reference maps are **not part of this repository** because they are derived from Google Photorealistic 3D Tiles, Google Satellite and Esri World Imagery, whose terms restrict redistribution. Only the ground-truth trajectories are included. Expected layout:

```
datasets/kampus/frames/*.png              599 frames, 1280 × 720
datasets/kampus/sakarya_kampus_ref.tif    reference map, UTM 35N, 0.5 m/px
datasets/kampus/ground_truth.csv
datasets/coastal_agri/frames/*.png        448 frames, 1280 × 720
datasets/coastal_agri/coastal_agri_ref.tif
datasets/coastal_agri/ground_truth.csv
datasets/esri_campus/campus.png, campus_meta.json   (only for E6)
```

See [`data/README.md`](data/README.md) for how the data were produced and how to request them.

## Usage

Run all commands from the repository root. Each run writes its tables and figures to a separate results folder.

```bash
# E2 and E4: four configurations on the campus route (outage 200-270 for the KF runs)
python uav_final_pipeline_v2.py --dataset kampus --runs sift,orb,sift_kf,orb_kf

# E3: search window switched off
python uav_final_pipeline_v2.py --dataset kampus --runs sift,orb --roi off --out step_f_kampus_roioff

# E5: Sapanca lakeshore route
python uav_final_pipeline_v2.py --dataset coastal_agri

# E6: campus with a map from a different source (resample the Esri map first)
python make_esri_utm_map.py
python uav_final_pipeline_v2.py --dataset kampus --map maps_alt/kampus_esri_utm35n.tif --runs sift,orb --out step_f_esri
python diag_cross_source.py

# First version of the relocking rule, for comparison
python uav_final_pipeline_v2.py --dataset kampus --runs sift_kf --gate legacy
```

Main options:

| Option | Meaning | Default |
|---|---|---|
| `--dataset` | scenario folder (`kampus`, `coastal_agri` or a path) | `.` (campus) |
| `--runs` | configurations: `sift`, `orb`, `sift_kf`, `orb_kf` | all four |
| `--roi on\|off` | search window around the previous estimate | `on` |
| `--gate v2\|legacy` | relocking rule of the Kalman filter | `v2` |
| `--blind` | simulated outage of map matching (`auto`, `none`, `START-END`) | `auto` (campus: 200–270) |
| `--alt`, `--hfov` | altitude (m) and horizontal field of view (°) used for the scale limits | 250, 37.497 |
| `--map` | alternative reference map | first `.tif` of the dataset |
| `--out` | output folder | `step_f_<scenario>_results` |
| `--limit N` | use only the first N frames (quick test) | all |
| `--video` | also write a demo video (slow) | off |

Outputs per run: `final_summary.csv` (one row per configuration), `final_metrics.csv` (estimate, error and mode of every frame) and `final_benchmark.png`.

## Next steps

Learned matching (SuperPoint/XFeat + LightGlue) for cross-source maps, tile-based search around the last known position, adaptive filter noise, attitude correction for tilted cameras, a modular refactoring with unit tests, a ground-station interface and a test on embedded hardware. See Section 6.4 of the report.

## Citation

```bibtex
@misc{kahraman2026uavgeoloc,
  author       = {Kahraman, Yunus Emre},
  title        = {{UAV} Vision-Based Geo-Localization in {GPS}-Denied Environments},
  howpublished = {SWE402 Senior Design Project, Second Report, Sakarya University},
  note         = {Supervisor: Prof. Dr. Devrim Akg{\"u}n},
  year         = {2026}
}
```

## License

Code: MIT (see [`LICENSE`](LICENSE)). The license does not cover the imagery used to produce the results.

---

### Türkçe özet

Bu depo, GPS'in olmadığı ya da karıştırıldığı durumlarda bir İHA'nın konumunu ve yönünü, aşağı bakan kameranın görüntülerini coğrafi referanslı uydu haritasıyla eşleştirerek bulan sistemi içerir. Eşleşmenin olmadığı karelerde görsel odometri ve Kalman filtresi devreye girer. Sakarya Üniversitesi kampüsü üzerindeki sentetik uçuşta ortalama hata SIFT ile 0,32 m, ORB ile 0,65 m'dir. Kurulum ve çalıştırma komutları yukarıdadır; ayrıntılar `docs/` klasöründeki raporlardadır. Görüntü verileri lisans koşulları nedeniyle depoda yer almaz (`data/README.md`).
