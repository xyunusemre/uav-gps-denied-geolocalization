"""Step O: inventory of the real campus videos from extracted telemetry and the preview sheet.

Inputs (outside the repository, not redistributed):
  <uni>/telemetri/*_telemetry.csv   per-frame DJI telemetry (9 Air 3S MP4 files)
  <uni>/onizleme_tum_videolar.jpg   preview sheet, 13 rows x 3 frames (10 %, 50 %, 90 % of each video)
  --map GeoTIFF (UTM 35N) for the coverage check
GNSS columns are used here only to describe where each video was filmed and whether
the map covers it. They are never passed to a matcher.
"""
import argparse, csv, glob, math, os
import numpy as np, pandas as pd, cv2
from PIL import Image

A = 6378137.0; F = 1 / 298.257223563; E2 = F * (2 - F); EP2 = E2 / (1 - E2); K0 = 0.9996


def ll_to_utm(lat, lon, zone=35):
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    la = np.radians(np.asarray(lat, float)); lo = np.radians(np.asarray(lon, float))
    N = A / np.sqrt(1 - E2 * np.sin(la) ** 2); T = np.tan(la) ** 2; C = EP2 * np.cos(la) ** 2
    Av = np.cos(la) * (lo - lon0)
    M = A * ((1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256) * la - (3 * E2 / 8 + 3 * E2 ** 2 / 32 + 45 * E2 ** 3 / 1024) * np.sin(2 * la)
             + (15 * E2 ** 2 / 256 + 45 * E2 ** 3 / 1024) * np.sin(4 * la) - (35 * E2 ** 3 / 3072) * np.sin(6 * la))
    x = K0 * N * (Av + (1 - T + C) * Av ** 3 / 6 + (5 - 18 * T + T ** 2 + 72 * C - 58 * EP2) * Av ** 5 / 120) + 500000
    y = K0 * (M + N * np.tan(la) * (Av ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * Av ** 4 / 24
                                    + (61 - 58 * T + T ** 2 + 600 * C - 330 * EP2) * Av ** 6 / 720))
    return x, y


def map_box(path):
    im = Image.open(path)
    sc, tp = im.tag_v2[33550], im.tag_v2[33922]
    w, h = im.size
    return tp[3], tp[3] + w * sc[0], tp[4] - h * sc[1], tp[4]


def sharp_tiles(sheet):
    """Variance of the Laplacian of each preview tile (rough: depends on scene content and JPEG)."""
    g = cv2.cvtColor(cv2.imread(sheet), cv2.COLOR_BGR2GRAY)
    H, W = g.shape; th, tw = H // 13, W // 3
    out = []
    for r in range(13):
        vals = []
        for c in range(3):
            t = g[r * th + 25:(r + 1) * th - 5, c * tw + 5:(c + 1) * tw - 5]
            vals.append(cv2.Laplacian(t, cv2.CV_64F).var())
        out.append(round(float(np.median(vals)), 0))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("uni"); p.add_argument("--map", required=True); p.add_argument("--out", required=True)
    p.add_argument("--hfov", type=float, default=71.532)
    a = p.parse_args()
    x0, x1, y0, y1 = map_box(a.map)
    sharp = sharp_tiles(os.path.join(a.uni, "onizleme_tum_videolar.jpg"))
    # Row order of the preview sheet (read from its labels).
    order = ["DJI_0026", "DJI_0029", "DJI_0204", "DJI_20261103091713_0012_D", "DJI_20261103092127_0016_D",
             "DJI_20261103092210_0017_D", "DJI_20261103092340_0018_D", "DJI_20261103092417_0019_D",
             "DJI_20261103092543_0021_D", "DJI_20261103092637_0022_D", "DJI_20261103092736_0023_D",
             "DJI_20261201170426_0063_D", "kapi"]
    rows = []
    for path in sorted(glob.glob(os.path.join(a.uni, "telemetri", "*_telemetry.csv"))):
        name = os.path.basename(path).replace("_telemetry.csv", "")
        d = pd.read_csv(path)
        ux, uy = ll_to_utm(d.lat, d.lon)
        pitch = d.gimbal_pitch_deg.to_numpy(); alt = d.rel_alt_m.to_numpy()
        dep = np.radians(-pitch)                       # depression of the optical axis
        # Optical-axis ground point on a flat plane at take-off height (barometric height).
        rng = np.where(dep > np.radians(2), alt / np.tan(np.maximum(dep, 1e-3)), np.nan)
        yaw = np.radians(d.gimbal_yaw_deg.to_numpy())
        gx = ux + rng * np.sin(yaw); gy = uy + rng * np.cos(yaw)
        inside = (gx >= x0) & (gx <= x1) & (gy >= y0) & (gy <= y1)
        cam_in = (ux >= x0) & (ux <= x1) & (uy >= y0) & (uy <= y1)
        dt = np.diff(d.pts_s.to_numpy())
        steep = pitch <= -20
        rows.append(dict(
            video=name, kaynak="DJI Air 3S MP4, gomulu telemetri", kare=len(d),
            fps=round(1 / np.median(dt), 2) if len(dt) else None, sure_s=round(len(d) * np.median(dt), 2) if len(dt) else None,
            gimbal_pitch_min=pitch.min(), gimbal_pitch_max=pitch.max(), gimbal_pitch_medyan=float(np.median(pitch)),
            nadir_kare_le_m80=int((pitch <= -80).sum()), egik_kare_le_m20=int(steep.sum()),
            irtifa_min_m=alt.min(), irtifa_max_m=alt.max(),
            yol_m=round(float(np.hypot(np.diff(ux), np.diff(uy)).sum()), 1),
            gimbal_yaw_aralik_deg=round(float(np.ptp(np.unwrap(yaw)) * 180 / np.pi), 1),
            zoom_max=round(float(d.zoom.max()), 3),
            kamera_harita_icinde_pct=round(100 * cam_in.mean(), 1),
            eksen_yer_noktasi_harita_icinde_pct=round(100 * np.nanmean(np.where(np.isnan(rng), np.nan, inside)), 1) if np.isfinite(rng).any() else 0.0,
            eksen_menzil_medyan_m=round(float(np.nanmedian(rng)), 0) if np.isfinite(rng).any() else None,
            onizleme_netlik_laplace=sharp[order.index(name)] if name in order else None))
    for name in ["DJI_0026", "DJI_0029", "DJI_0204", "kapi"]:
        rows.append(dict(video=name, kaynak="MOV, telemetri yok", onizleme_netlik_laplace=sharp[order.index(name)]))
    pd.DataFrame(rows).to_csv(a.out, index=False)
    print(pd.DataFrame(rows).to_string())


if __name__ == "__main__":
    main()
