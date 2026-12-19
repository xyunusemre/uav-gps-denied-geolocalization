# Data

The imagery used in the experiments is **not included** in this repository. The camera frames are rendered from Google Photorealistic 3D Tiles, and the reference maps are exported from Google Satellite and Esri World Imagery. The terms of these services restrict storing and redistributing their content, so only the ground-truth trajectories (`datasets/*/ground_truth.csv`) are published. The imagery can be made available to the course supervisor on request.

## Expected layout

```
datasets/
├── kampus/                         Sakarya University campus (urban, turning route)
│   ├── frames/KampusFinalMap.0000.png … .0598.png     599 frames, 1280 × 720, nadir
│   ├── sakarya_kampus_ref.tif      reference map, GeoTIFF, UTM 35N (EPSG:32635), 0.5 m/px, 2983 × 1696 px
│   └── ground_truth.csv            included
├── coastal_agri/                   Sapanca lakeshore (water, farmland, woodland, road crossing)
│   ├── frames/CoastalAgriMap.0000.png …               448 frames, 1280 × 720, nadir
│   ├── coastal_agri_ref.tif        reference map, UTM 35N, 0.5 m/px, 3900 × 2217 px
│   └── ground_truth.csv            included
└── esri_campus/                    only for experiment E6
    ├── campus.png                  Esri World Imagery mosaic, zoom 18, 4864 × 3840 px
    └── campus_meta.json            tile range and zoom of the mosaic
```

The older layout, in which the campus data sit next to `uav_final_pipeline_v2.py`, is still supported.

## How the data were produced

1. **Reference maps.** Google Satellite imagery of each area was exported with QGIS as a GeoTIFF in UTM zone 35N at 0.5 m/px.
2. **Flights.** The routes were flown in Unreal Engine 5 with the Cesium for Unreal plug-in, which streams Google Photorealistic 3D Tiles at real geographic coordinates. The camera looks straight down (pitch −90°), has a 35 mm lens and a 37.5° horizontal field of view, and flies at about 250 m. Frames were rendered as PNG sequences.
3. **Ground truth.** For every frame the camera pose was exported from the Unreal sequencer. The localization code never reads this file; it is used only for evaluation.
4. **Esri map (E6).** Esri World Imagery tiles at zoom 18 were mosaicked into `campus.png`; `make_esri_utm_map.py` resamples the mosaic onto the grid of `sakarya_kampus_ref.tif` and writes `maps_alt/kampus_esri_utm35n.tif`.

## Real flights (DJI Air 3S, campus)

The real drone videos of the campus are kept in a Google Drive folder:
**[üni-drone videos](https://drive.google.com/drive/folders/1YGz9RtFArazdxPJDY-YCjqNPYnHonepb?usp=drive_link)**
(13 videos, about 4 minutes; nine DJI Air 3S MP4 files with embedded per-frame telemetry and four MOV files without it).

Only `DJI_20261103092543_0021_D.MP4` looks straight down (gimbal −90°): 579 frames, hovering over a basketball court while climbing from 58 m to 89 m. The other videos are oblique (gimbal −5° to −29°). A dataset is built from a video with

```bash
python tools/dji_to_dataset.py DJI_20261103092543_0021_D.MP4 --out datasets/real_basket_0021 \
       --stride 5 --width 1280 --nadir-only
cp datasets/kampus/sakarya_kampus_ref.tif datasets/real_basket_0021/   # the campus map covers the court
python uav_final_pipeline_v2.py --dataset real_basket_0021 --blind none --alt-source sensors --runs sift,orb
```

The tool needs no ffmpeg: it parses the MP4 boxes in Python, decodes the telemetry track (`djmd`, protobuf) without its schema and reads the frames with OpenCV. It writes

| File | Content |
|---|---|
| `frames/*.png` | selected frames (every 5th, 1280 × 720) |
| `ground_truth.csv` | aircraft GNSS position, `heading_deg` = gimbal yaw (camera heading), attitudes; **evaluation only** |
| `sensors.csv` | barometric height above the take-off point per frame; read by the pipeline with `--alt-source sensors` |
| `telemetry_all.csv` | telemetry of every video frame |
| `meta.json` | source, camera, assumptions and the pipeline settings (`hfov_deg`, `alt_m`, `mask_bottom_y`) |

**Correction (step O):** the embedded metadata names the camera of `0021` (and of 0016, 0018, 0019, 0022, 0023) as `DJI FC9184`, the 70 mm medium tele camera (focal length 19.35 mm). The court markings give a horizontal FOV of 24.8°, not 71.5°; pass `--hfov 24.8` for this video. 0012, 0017 and 0063 use the wide camera `FC9113` (8.67 mm). Oblique clips are turned into ground-plane datasets with `tools/dji_oblique_to_dataset.py`; see [`results/step_o/README.md`](../results/step_o/README.md).

Notes: the ground truth is consumer GNSS (metre level), so real-data errors below a few metres are not meaningful. The horizontal field of view (71.5°) is derived from DJI's 84° diagonal FOV assuming a 4:3 sensor without crop and should be calibrated. The Air 3S gimbal pans ±27°, so the camera heading is the gimbal yaw, not the aircraft yaw.

## Ground-truth columns

| Column | Meaning |
|---|---|
| `frame` | frame index (matches the sorted frame file names) |
| `lat`, `lon` | WGS84 latitude and longitude of the camera (degrees) |
| `heading_deg` | true heading (degrees, clockwise from north) |
| `east_m`, `north_m`, `up_m` | position in the local Cesium frame (metres) |
| `ue_x_cm`, `ue_y_cm`, `ue_z_cm` | position in Unreal units (centimetres) |
| `yaw_deg`, `pitch_deg`, `roll_deg` | camera orientation in Unreal |
| `height_m` | height reported by Cesium (metres) |
| `hfov_deg`, `focal_mm`, `sensor_w_mm` | camera intrinsics |
