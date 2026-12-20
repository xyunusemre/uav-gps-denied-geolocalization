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

### Step G (December 2026): tile search, kidnapping, real flight, learned matching

| Experiment | Result |
|---|---|
| E7 tile search, campus, ORB | 34.6 FPS vs 24.8 FPS with the fixed windows (+40 %) and 9.0 FPS without them; lock rate 89.5 % in both; 44 % fewer map keypoints compared per frame |
| E7 tile search, campus, SIFT | 10.5 vs 9.3 FPS; lock rate 99.0 % vs 98.5 %; mean error 0.32 m in both |
| E10 kidnapping every 50 frames, ORB + VO + KF | 11 of 11 relocks without a false lock (mean 0.09 frames with windows, 0.27 with tiles) |
| E11 real DJI frames (0021), Google and Esri maps | 0 % lock; even with the true position given, SIFT finds no correct match (low altitude, uniform and repainted court) |
| E9 oracle, synthetic frame vs **Esri** map | SIFT registers 0 of 4 frames; ALIKED + LightGlue registers 3 of 4 (1.1–2.4 m) |

FPS values of step G come from a four-core Linux VM and are comparable only among themselves. Details and commands: [`results/step_g/README.md`](results/step_g/README.md).

## Repository layout

```
uav_final_pipeline_v2.py   main pipeline (all experiments are selected with command-line options)
tools/dji_to_dataset.py    DJI video with embedded telemetry -> dataset folder (frames, ground truth, sensors)
tools/oracle_match.py      E9: can a matcher register a frame to the map when the position is known?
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

# Step G
python uav_final_pipeline_v2.py --dataset kampus --runs sift,orb --search tiles --out step_g_tiles       # E7
python uav_final_pipeline_v2.py --dataset kampus --runs orb_kf --blind none --kidnap 50 --search tiles    # E10
python uav_final_pipeline_v2.py --dataset real_basket_0021 --blind none --alt-source sensors              # E11
python tools/oracle_match.py e9_test --matchers sift,aliked_lg                                            # E9
```

Main options:

| Option | Meaning | Default |
|---|---|---|
| `--dataset` | scenario folder (`kampus`, `coastal_agri` or a path) | `.` (campus) |
| `--runs` | configurations: `sift`, `orb`, `sift_kf`, `orb_kf` | all four |
| `--roi on\|off` | search window around the previous estimate | `on` |
| `--gate v2\|legacy` | relocking rule of the Kalman filter | `v2` |
| `--blind` | simulated outage of map matching (`auto`, `none`, `START-END`) | `auto` (campus: 200–270) |
| `--alt`, `--hfov` | altitude (m) and horizontal field of view (°) used for the scale limits | `meta.json`, else 250, 37.497 |
| `--alt-source const\|sensors` | one altitude, or barometric altitude per frame from `sensors.csv` (never the ground truth) | `const` |
| `--search roi\|tiles` | fixed windows (±300 → ±600 px → whole map), or uncertainty-sized window → neighbouring tiles (3×3, 5×5) → tile voting for relocalization | `roi` |
| `--tile-m`, `--vmax`, `--reloc-after`, `--topk` | tile size (m), maximum motion per frame (m), failed frames before relocalization, tiles verified when relocalizing | 256, 5, 5, 5 |
| `--kidnap N` | E10: forget the position every N frames and measure the time to relock | 0 (off) |
| `--mask-bottom`, `--sift-scale` | rows masked at the bottom (logo band, −1: none); SIFT frame scale (`auto`: from altitude and FOV) | 650, 1.0 |
| `--map` | alternative reference map | first `.tif` of the dataset |
| `--out` | output folder | `step_f_<scenario>_results` |
| `--limit N` | use only the first N frames (quick test) | all |
| `--video` | also write a demo video (slow) | off |

Outputs per run: `final_summary.csv` (one row per configuration), `final_metrics.csv` (estimate, error and mode of every frame) and `final_benchmark.png`.

## Next steps

Learned matching (ALIKED + LightGlue) inside the pipeline for cross-source maps (the oracle test in step G is promising), a nadir waypoint flight over the campus at 100–120 m, adaptive filter noise, attitude correction for tilted cameras, a modular refactoring with unit tests, a ground-station interface and a test on embedded hardware. See Section 6.4 of the report.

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
Real drone videos: [Google Drive folder](https://drive.google.com/drive/folders/1YGz9RtFArazdxPJDY-YCjqNPYnHonepb?usp=drive_link) (see [`data/README.md`](data/README.md)).

---

### Türkçe özet

Bu depo, GPS'in olmadığı ya da karıştırıldığı durumlarda bir İHA'nın konumunu ve yönünü, aşağı bakan kameranın görüntülerini coğrafi referanslı uydu haritasıyla eşleştirerek bulan sistemi içerir. Eşleşmenin olmadığı karelerde görsel odometri ve Kalman filtresi devreye girer. Sakarya Üniversitesi kampüsü üzerindeki sentetik uçuşta ortalama hata SIFT ile 0,32 m, ORB ile 0,65 m'dir. Kurulum ve çalıştırma komutları yukarıdadır; ayrıntılar `docs/` klasöründeki raporlardadır. Görüntü verileri lisans koşulları nedeniyle depoda yer almaz (`data/README.md`).

## Learned cross-source matching

[Step H](results/step_h/README.md) documents the optional ALIKED + LightGlue tile matcher, setup, and 599-frame Esri benchmark without labelled pose input to the matcher.

[Step I](results/step_i/README.md) compares the hybrid ORB path and periodic LightGlue with the full-rate Esri baseline.

[Step M](results/step_m/README.md) documents automatic ORB / LightGlue selection (--runs auto_kf --search tiles) on campus and Sapanca.

[Step N](results/step_n/README.md) profiles auto_kf and compares optional CUDA Hamming and optical flow kernels. Use --cuda-vision split --reuse-color --profile with --runs auto_kf --search tiles.

[Step O](results/step_o/README.md) (Turkish) inventories the 13 real campus videos, shows from the embedded metadata that 0021 and the other oblique Air 3S clips were filmed with the 70 mm medium tele camera (horizontal FOV 24.8° calibrated on the court markings, not 71.5°), projects two oblique clips (0022, 0018) onto the ground plane with on-board sensors only, and finds no correct initial fix with ORB, SIFT or dense correlation on the Esri and Google maps.

[Step P](results/step_p/README.md) (Turkish) runs a blind, GNSS-free search of single real frames over the whole campus map on the GPU: ALIKED + LightGlue places 4 of 29 hand-labelled frames of three third-party campus videos within 5 m (3 within 3 m after a float32 rounding fix) (SuperPoint + LightGlue: 1 of 29) and none of the 15 DJI tele-camera frames.

[Step Q](results/step_q/README.md) (Turkish) tests a GNSS outage on the two oblique DJI clips: visual odometry from the last fix, optional 3 s GNSS calibration of heading and scale, and map relock with ORB or ALIKED + LightGlue on the GPU. No real frame relocked in 40 runs, so a 20 m start error was never pulled back; VO alone drifted 7.2 m over 62.6 m with calibration and 27.7 m over 71.4 m without. A positive control with canvases rendered from the Esri map relocks at once against the same map (20 m to 0.5 m) but not against the Google map, so at this footprint size (~110 m) a change of imagery source alone stops the match. Update: that last point was largely an artefact of an ~870 m search window; with a footprint-centred window and a GNSS-free temporal consistency check the real 0022 frames relock, the heading/scale error of the ground-plane projection is recovered from the map (about 12° and 0.82, in line with the GNSS calibration) and VO stops drifting, but a constant offset of about 16 m remains.

[Step R](results/step_r/README.md) (Turkish) measures the footprint rule without flying: a footprint rendered from one satellite source is matched against the other inside a relock window. ALIKED + LightGlue locks 92-98 % of square north-up footprints at 150 m and all at 200 m; 16:9 frames with a ±10° heading error need about 200 m (80-93 %) to 300 m (98-100 %); ORB needs about twice the width. No wrong lock in 3840 queries. With the wide FC9113 camera looking straight down, 200 m is about 132 m altitude; the tele camera cannot reach it at practical heights.

[Step S](results/step_s/README.md) (Turkish) repeats the map-to-map test as a blind initial fix: no position prior, the whole campus map tiled and searched. ALIKED + LightGlue finds 35 of 40 16:9 footprints with a ±10° heading error at 200 m width and all at 300 m (square north-up: 38 of 40 at 150 m), with no wrong fix in 400 queries; wrong places never reached more than 12 inliers against the threshold of 15. A blind fix needs about the same footprint as a relock. On the real DJI 0022 ground-plane frames the same blind search (whole campus map, no prior, no GNSS) accepts 28 of 51 frames against the Google map, all in the right place (9.5-21.5 m from GNSS, median 16.6 m) and all on one track; with Esri no frame reaches the threshold. Frames rendered from the map along the same track still show a 10 m median aircraft error against the other source, so most of the remaining offset comes from the 150-250 m lever arm of the oblique view.

[Step T](results/step_t/README.md) (Turkish) adds temporal voting to the blind search of the 29 labelled UAV-folder frames: each frame's candidates must be supported by its own ±2 s neighbours. Both wrong fixes of Step P (990 m and 1623 m) are removed and all four correct ones kept; the number of frames found does not grow.
