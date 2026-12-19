"""Step O: oblique DJI video segment -> ground-plane (bird's-eye) dataset for the pipeline.

Each selected frame is projected onto a flat ground plane (inverse perspective mapping) using only
on-board sensors: gimbal pitch and yaw (IMU / magnetometer), barometric height above the take-off
point and the camera intrinsics. No GNSS is used to build the frames. The canvas is centred on the
point straight below the aircraft and turned so that the camera heading points up, like a nadir
frame of the earlier datasets; the pipeline's frame centre is therefore the aircraft position.

Assumptions written to meta.json: flat ground at take-off height, horizontal FOV calibrated on
video 0021 (same camera, step O), principal point at the image centre, no lens distortion.

Outputs (folder per segment):
  frames/<name>.<NNNN>.png   canvas, GSD --gsd m/px; outside the projected area a smooth fill
  ground_truth.csv           aircraft GNSS position, heading = gimbal yaw   (evaluation only)
  sensors.csv                barometric height, gimbal pitch/yaw, time      (on-board sensors)
  pipeline_scale.csv         equivalent height for the pipeline's scale prior (canvas GSD, 90 deg)
  meta.json                  source, camera, assumptions, pipeline settings
"""
import argparse, csv, json, math, os, subprocess, sys, tempfile, glob
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dji_to_dataset import decode_telemetry, read_tracks, read_samples, pb_parse, pb_flat

# Horizontal FOV of the 16:9 video at zoom 1.0, per camera model.
# FC9184 (Air 3S 70 mm medium tele): 24.8 deg from the court markings of video 0021 (step O);
# the metadata (focal 19.35 mm, active width 9.192 mm) gives 26.7 deg before the stabilisation crop.
CALIBRATED_HFOV = {"DJI FC9184": 24.8}


def lens_info(path):
    """Camera model, focal length (mm) and active sensor size (mm) from the first djmd sample."""
    tr = [t for t in read_tracks(path) if t["fourcc"] == "djmd"][0]
    d = pb_flat(pb_parse(next(read_samples(path, tr))))
    cam = d.get("3.2.1.4", b"").decode("latin1")
    raw = d.get("3.2.33.1", b"")
    vals, i = [], 0
    while i < len(raw):
        v = s = 0
        while True:
            c = raw[i]; i += 1; v |= (c & 0x7F) << s; s += 7
            if c < 0x80:
                break
        vals.append(v)
    focal = vals[0] / vals[1] if len(vals) == 2 and vals[1] else None
    sw, sh = d.get("3.2.38.1"), d.get("3.2.38.2")
    return cam, focal, (sw / 1000.0 if sw else None), (sh / 1000.0 if sh else None)


def ground_to_image(h, yaw, pitch, F, cx, cy, g, ccx, ccy):
    """3x3 matrix: canvas pixel (i, j, 1) -> image pixel (homogeneous)."""
    p, y = math.radians(pitch), math.radians(yaw)
    f = np.array([math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)])
    r = np.array([math.cos(y), -math.sin(y), 0.0])
    d = np.cross(f, r)
    Rm = np.vstack([r, d, f])
    B = np.array([[g * math.cos(y), -g * math.sin(y), -g * math.cos(y) * ccx + g * math.sin(y) * ccy],
                  [-g * math.sin(y), -g * math.cos(y), g * math.sin(y) * ccx + g * math.cos(y) * ccy],
                  [0.0, 0.0, -h]])
    K = np.array([[F, 0, cx], [0, F, cy], [0, 0, 1.0]])
    return K @ Rm @ B, Rm[2] @ B          # second: camera depth as a linear function of (i, j, 1)


def smooth_fill(img, mask, sigma=25):
    m = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigma)
    acc = cv2.GaussianBlur(img.astype(np.float32) * mask[..., None], (0, 0), sigma)
    fill = acc / np.maximum(m[..., None], 1e-3)
    fill[m < 1e-3] = acc.sum((0, 1)) / max(1.0, mask.sum())
    soft = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 2)[..., None]
    return np.clip(img * soft + fill * (1 - soft), 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video"); ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0, help="first video frame"); ap.add_argument("--end", type=int, default=10 ** 9)
    ap.add_argument("--stride", type=int, default=5)
    ap.add_argument("--max-pitch", type=float, default=-15.0, help="use frames with gimbal pitch <= this (deg)")
    ap.add_argument("--gsd", type=float, default=0.25, help="canvas m/px")
    ap.add_argument("--range-m", type=float, default=250.0, help="largest ground range kept (m)")
    ap.add_argument("--min-dep", type=float, default=12.0, help="smallest depression angle kept (deg)")
    ap.add_argument("--src-width", type=int, default=1920)
    ap.add_argument("--hfov", type=float, default=None, help="override the calibrated FOV at zoom 1.0")
    a = ap.parse_args()

    rows, info = decode_telemetry(a.video)
    cam, focal, sw, sh = lens_info(a.video)
    hfov0 = a.hfov or CALIBRATED_HFOV.get(cam)
    if hfov0 is None:
        raise SystemExit(f"{cam}: no calibrated FOV, pass --hfov")
    keep = [r for r in rows if a.start <= r["src_frame"] <= a.end and (r["src_frame"] - a.start) % a.stride == 0
            and r["gimbal_pitch_deg"] <= a.max_pitch and not math.isnan(r["lat"])]
    if not keep:
        raise SystemExit("no frame selected")
    name = os.path.splitext(os.path.basename(a.video))[0]
    os.makedirs(os.path.join(a.out, "frames"), exist_ok=True)
    side = int(round(2 * a.range_m / a.gsd)); ccx = ccy = (side - 1) / 2.0
    jj, ii = np.mgrid[0:side, 0:side].astype(np.float32)
    rng = np.hypot(ii - ccx, jj - ccy) * a.gsd
    common = np.ones((side, side), np.uint8)
    with tempfile.TemporaryDirectory() as tmp:
        sel = "+".join(f"eq(n\\,{r['src_frame']})" for r in keep)
        subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", f"select='{sel}',scale={a.src_width}:-2",
                        "-vsync", "0", "-q:v", "1", os.path.join(tmp, "%05d.png")], check=True)
        outs = sorted(glob.glob(os.path.join(tmp, "*.png")))
        if len(outs) != len(keep):
            raise SystemExit(f"decoded {len(outs)} frames, expected {len(keep)}")
        for k, (r, p) in enumerate(zip(keep, outs)):
            img = cv2.imread(p); H, W = img.shape[:2]
            hfov = 2 * math.degrees(math.atan(math.tan(math.radians(hfov0) / 2) / (r["zoom"] or 1.0)))
            F = (W / 2) / math.tan(math.radians(hfov) / 2)
            h = r["rel_alt_m"]
            M, depth = ground_to_image(h, r["gimbal_yaw_deg"], r["gimbal_pitch_deg"], F, (W - 1) / 2, (H - 1) / 2,
                                       a.gsd, ccx, ccy)
            warped = cv2.warpPerspective(img, M, (side, side), flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP)
            inside = cv2.warpPerspective(np.full((H, W), 255, np.uint8), M, (side, side),
                                         flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) > 0
            z = depth[0] * ii + depth[1] * jj + depth[2]
            dep_ok = rng <= min(a.range_m, h / math.tan(math.radians(a.min_dep)))
            mask = inside & (z > 1.0) & dep_ok
            common &= mask
            cv2.imwrite(os.path.join(a.out, "frames", f"{name}.{k:04d}.png"), smooth_fill(warped, mask))
            r.update(out_frame=k, hfov_used=round(hfov, 3), valid_px=int(mask.sum()))
    cv2.imwrite(os.path.join(a.out, "valid_mask.png"), common.astype(np.uint8) * 255)
    t0 = keep[0]["t_s"]
    with open(os.path.join(a.out, "ground_truth.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "src_frame", "t_s", "lat", "lon", "heading_deg", "height_m", "abs_alt_m", "gimbal_pitch_deg",
                    "gimbal_yaw_deg", "ac_yaw_deg", "vx", "vy", "vz"])
        for r in keep:
            w.writerow([r["out_frame"], r["src_frame"], round(r["t_s"] - t0, 3), r["lat"], r["lon"], r["gimbal_yaw_deg"],
                        r["rel_alt_m"], r["abs_alt_m"], r["gimbal_pitch_deg"], r["gimbal_yaw_deg"], r["ac_yaw_deg"],
                        r["vx"], r["vy"], r["vz"]])
    with open(os.path.join(a.out, "sensors.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "src_frame", "t_s", "baro_alt_m", "gimbal_pitch_deg", "gimbal_yaw_deg", "zoom", "hfov_deg"])
        for r in keep:
            w.writerow([r["out_frame"], r["src_frame"], round(r["t_s"] - t0, 3), r["rel_alt_m"], r["gimbal_pitch_deg"],
                        r["gimbal_yaw_deg"], r["zoom"], r["hfov_used"]])
    eq_alt = a.gsd * side / 2.0          # 2 * alt * tan(45 deg) / side = gsd
    with open(os.path.join(a.out, "pipeline_scale.csv"), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["frame", "baro_alt_m"])
        for r in keep:
            w.writerow([r["out_frame"], eq_alt])
    meta = dict(
        source_video=os.path.basename(a.video), aircraft=info.get("model"), camera=cam, focal_mm=focal,
        sensor_active_mm=[sw, sh], hfov_nominal_deg=round(2 * math.degrees(math.atan(sw / (2 * focal))), 2) if focal and sw else None,
        hfov_calibrated_deg=hfov0, frames_in_video=len(rows), frames_written=len(keep),
        src_frames=[keep[0]["src_frame"], keep[-1]["src_frame"]], stride=a.stride, max_pitch_deg=a.max_pitch,
        canvas=dict(side_px=side, gsd_m=a.gsd, range_m=a.range_m, min_depression_deg=a.min_dep,
                    centre="point below the aircraft", up="camera heading (gimbal yaw)"),
        pitch_range_deg=[min(r["gimbal_pitch_deg"] for r in keep), max(r["gimbal_pitch_deg"] for r in keep)],
        baro_range_m=[min(r["rel_alt_m"] for r in keep), max(r["rel_alt_m"] for r in keep)],
        sensors_used=["barometric height above take-off (rel_alt)", "gimbal pitch (IMU)", "gimbal yaw (IMU + magnetometer)",
                      "camera zoom and lens model from the file"],
        gnss_used_for="ground_truth.csv only (evaluation)",
        assumptions=["flat ground at take-off height", "principal point at image centre, no distortion",
                     "telemetry sample k belongs to video frame k (counts are equal)",
                     f"horizontal FOV {hfov0} deg at zoom 1.0 calibrated on video 0021"],
        pipeline=dict(hfov_deg=90.0, alt_m=eq_alt, sensors="pipeline_scale.csv", mask_bottom_y=int(side // 2),
                      note="hfov 90 and alt are virtual: together they give the canvas GSD; they are not camera values"))
    json.dump(meta, open(os.path.join(a.out, "meta.json"), "w"), indent=1)
    print(json.dumps({k: meta[k] for k in ("camera", "focal_mm", "hfov_nominal_deg", "hfov_calibrated_deg", "frames_written",
                                            "src_frames", "pitch_range_deg", "baro_range_m")}))


if __name__ == "__main__":
    main()
