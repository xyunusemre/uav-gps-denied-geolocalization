"""Step Q: GPS outage on real DJI ground-plane datasets (0022, 0018).

Scenario: the last GNSS fix is known when the outage starts (frame 0, or the end of --calib-s), optionally with an added error
(--start-offset-m) to see whether map matching pulls the estimate back. From then on GNSS is not used:
  * visual odometry: consecutive ground-plane canvases (dji_oblique_to_dataset.py), turned north-up with
    the compass heading (gimbal yaw), are registered with ORB + RANSAC (translation + small rotation);
    the shift of the ground is the aircraft's motion;
  * with --calib-s, GNSS is kept for the first seconds and the VO track is fitted to it (one rotation + scale
    factor: compass/gimbal heading offset and ground-plane scale error); the outage starts after that window;
  * map relock (optional): every --every frames the projected area is matched against the map inside a
    window of --radius-m around the prediction (ALIKED + LightGlue or ORB) and fused with a Kalman filter.
GNSS is read up to the outage start (calibration window and last fix) and, for scoring only, for every frame.
"""
import argparse, glob, json, math, os, sys, time
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.real_inventory import ll_to_utm


def north_up(img, yaw, c):
    R = cv2.getRotationMatrix2D(c, -yaw, 1.0)
    return cv2.warpAffine(img, R, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR), R


class OrbPair:
    def __init__(self, n=3000):
        self.det = cv2.ORB_create(n, fastThreshold=10); self.bf = cv2.BFMatcher(cv2.NORM_HAMMING)

    def match(self, a, b, ma=None, mb=None, ratio=0.85):
        ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY) if a.ndim == 3 else a
        gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) if b.ndim == 3 else b
        k1, d1 = self.det.detectAndCompute(ga, ma); k2, d2 = self.det.detectAndCompute(gb, mb)
        if d1 is None or d2 is None or len(k1) < 4 or len(k2) < 4:
            return np.zeros((0, 2), np.float32), np.zeros((0, 2), np.float32)
        m = [p for p, q in self.bf.knnMatch(d1, d2, k=2) if p.distance < ratio * q.distance]
        return (np.float32([k1[p.queryIdx].pt for p in m]).reshape(-1, 2),
                np.float32([k2[p.trainIdx].pt for p in m]).reshape(-1, 2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset"); ap.add_argument("--map", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--relock", default="none", choices=["none", "orb", "aliked"])
    ap.add_argument("--every", type=int, default=1); ap.add_argument("--radius-m", type=float, default=60.0)
    ap.add_argument("--start-offset-m", type=float, default=0.0, help="error added to the last GNSS fix (east)")
    ap.add_argument("--min-inliers", type=int, default=15)
    ap.add_argument("--match-gsd", type=float, default=0.0,
                    help="ground sampling used for map relock (m/px); 0 = the map's own GSD")
    ap.add_argument("--calib-s", type=float, default=0.0,
                    help="GNSS available until this time: frames up to it fit a rotation+scale correction of the VO")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    meta = json.load(open(os.path.join(a.dataset, "meta.json")))
    g = meta["canvas"]["gsd_m"]
    paths = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    yaw = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["gimbal_yaw_deg"].to_numpy()   # compass
    t_s = gt["t_s"].to_numpy()
    vm = cv2.imread(os.path.join(a.dataset, "valid_mask.png"), cv2.IMREAD_GRAYSCALE)
    side = vm.shape[0]; cc = ((side - 1) / 2.0, (side - 1) / 2.0)
    im = Image.open(a.map); sc, tp = im.tag_v2[33550], im.tag_v2[33922]; G = sc[0]
    M = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    ms = a.match_gsd if a.match_gsd > 0 else G    # relock works at this GSD
    up = G / ms                                    # map crop resize factor
    tw = g / ms                                    # template (canvas) resize factor
    ux, uy = ll_to_utm(gt.lat.to_numpy(), gt.lon.to_numpy())
    gx, gy = (ux - tp[3]) / G, (tp[4] - uy) / G    # GNSS in map px (scoring; frame 0 = outage start)
    orb = OrbPair()
    lg = None
    if a.relock == "aliked":
        from tools.oracle_match import AlikedLightGlue
        lg = AlikedLightGlue(2048)
    k0 = int(np.searchsorted(t_s, t_s[0] + a.calib_s, side="right")) - 1 if a.calib_s > 0 else 0
    corr = 1.0 + 0j                                  # complex factor: rotation + scale applied to VO steps
    vo_steps = {}
    # state in map px (set at the outage start k0)
    x = np.array([gx[0], gy[0]], float)
    P = (max(a.start_offset_m, 5.0) / G) ** 2
    Q = (0.5 / G) ** 2; Rm = (2.0 / G) ** 2
    rows = []; prev = None; prev_mask = None
    t_loop = time.perf_counter()
    for k, p in enumerate(paths):
        img = cv2.imread(p)
        nu, Rr = north_up(img, yaw[k], cc)
        mk, _ = north_up(vm, yaw[k], cc); mk = cv2.erode((mk > 0).astype(np.uint8) * 255, np.ones((15, 15), np.uint8))
        mode, inl, nm, vo_ok = "START" if k == 0 else "VO", 0, 0, False
        if prev is not None:
            p1, p2 = orb.match(prev, nu, prev_mask, mk)
            if len(p1) >= 8:
                A, msk = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=2.0)
                if A is not None and msk.sum() >= 8:
                    c2 = A @ np.array([cc[0], cc[1], 1.0])
                    shift = c2 - np.array(cc)                 # ground content moved by this (canvas px)
                    d_px = -shift * g / G                     # aircraft motion in map px (north-up, y down)
                    vo_steps[k] = d_px
                    if k > k0:
                        dz = corr * complex(d_px[0], d_px[1]); x = x + np.array([dz.real, dz.imag]); P = P + Q
                    vo_ok = True
            if not vo_ok:
                P = P + 25 * Q; mode = "VO?"
        if k <= k0:                                   # GNSS still available (calibration window)
            x = np.array([gx[k], gy[k]], float); mode = "GNSS" if k < k0 else "START"
            if k == k0:
                if k0 > 0:
                    # fit on the cumulative tracks (long baselines), not on per-frame steps (GNSS noise dominates)
                    steps = np.array([complex(*vo_steps.get(j, (0.0, 0.0))) for j in range(1, k0 + 1)])
                    zv = np.cumsum(steps)
                    zg = np.array([complex(gx[j] - gx[0], gy[j] - gy[0]) for j in range(1, k0 + 1)])
                    if len(zv) and np.vdot(zv, zv).real > 0:
                        corr = np.vdot(zv, zg) / np.vdot(zv, zv)
                x = x + np.array([a.start_offset_m / G, 0.0])
        elif lg is not None or a.relock == "orb":
            if k % a.every == 0:
                r = int(a.radius_m / G) + int(0.75 * side * g / G)
                x0, y0 = int(x[0]) - r, int(x[1]) - r
                crop = np.zeros((2 * r, 2 * r, 3), np.uint8)
                sx0, sy0 = max(0, x0), max(0, y0); sx1, sy1 = min(M.shape[1], x0 + 2 * r), min(M.shape[0], y0 + 2 * r)
                if sx1 > sx0 and sy1 > sy0:
                    crop[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = M[sy0:sy1, sx0:sx1]
                cu = cv2.resize(crop, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC)
                # heading/scale correction learned in the GNSS window, applied to the template as well
                s_c, ang_c = abs(corr), -math.degrees(np.angle(corr))
                side2 = int(math.ceil(side * max(1.0, s_c))); cc2 = ((side2 - 1) / 2.0, (side2 - 1) / 2.0)
                Rc = cv2.getRotationMatrix2D(cc, ang_c, s_c); Rc[:, 2] += np.array(cc2) - np.array(cc)
                nu_c = cv2.warpAffine(nu, Rc, (side2, side2), flags=cv2.INTER_LINEAR)
                mk_c = cv2.warpAffine(mk, Rc, (side2, side2), flags=cv2.INTER_NEAREST)
                ys_, xs_ = np.where(mk_c > 0)
                bx0, bx1, by0, by1 = xs_.min(), xs_.max() + 1, ys_.min(), ys_.max() + 1
                tmpl = nu_c[by0:by1, bx0:bx1].copy(); tmask = mk_c[by0:by1, bx0:bx1]
                tmpl[tmask == 0] = 0
                if abs(tw - 1.0) > 1e-6:
                    tmpl = cv2.resize(tmpl, None, fx=tw, fy=tw, interpolation=cv2.INTER_AREA)
                    tmask = cv2.resize(tmask, (tmpl.shape[1], tmpl.shape[0]), interpolation=cv2.INTER_NEAREST)
                if lg is not None:
                    q1, q2 = lg.match(tmpl, cu)
                    keep = tmask[np.clip(q1[:, 1].astype(int), 0, tmask.shape[0] - 1), np.clip(q1[:, 0].astype(int), 0, tmask.shape[1] - 1)] > 0 if len(q1) else []
                    q1, q2 = (q1[keep], q2[keep]) if len(q1) else (q1, q2)
                else:
                    q1, q2 = orb.match(tmpl, cu, tmask, None)
                nm = len(q1)
                if len(q1) >= a.min_inliers:
                    A, msk = cv2.estimateAffinePartial2D(q1, q2, method=cv2.RANSAC, ransacReprojThreshold=4.0)
                    if A is not None:
                        s = math.hypot(A[0, 0], A[1, 0])
                        inl = int(msk.sum())
                        if inl >= a.min_inliers and 0.8 < s < 1.25:
                            z_up = A @ np.array([(cc2[0] - bx0) * tw, (cc2[1] - by0) * tw, 1.0])
                            z = z_up / up + np.array([x0, y0])
                            if np.hypot(*(z - x)) <= a.radius_m / G:
                                Kg = P / (P + Rm); x = x + Kg * (z - x); P = (1 - Kg) * P; mode = "MAP"
        err = math.hypot((x[0] - gx[k]) * G, (x[1] - gy[k]) * G)
        rows.append(dict(frame=k, t_s=round(float(t_s[k]), 3), mode=mode, matches=nm, inliers=inl, error_m=round(err, 2),
                         sigma_m=round(math.sqrt(P) * G, 2)))
        prev, prev_mask = nu, mk
    dt = time.perf_counter() - t_loop
    df = pd.DataFrame(rows); df.to_csv(a.out, index=False)
    out_df = df[df.frame >= k0]
    path_m = float(np.hypot(np.diff(gx), np.diff(gy)).sum() * G)
    path_out = float(np.hypot(np.diff(gx[k0:]), np.diff(gy[k0:])).sum() * G)
    summ = dict(dataset=os.path.basename(os.path.normpath(a.dataset)), map=os.path.basename(a.map), relock=a.relock,
                start_offset_m=a.start_offset_m, calib_s=a.calib_s, match_gsd_m=ms,
                max_inliers=int(out_df.inliers.max()),
                vo_correction_rot_deg=round(math.degrees(np.angle(corr)), 2), vo_correction_scale=round(abs(corr), 3),
                outage_frames=len(out_df), outage_s=round(float(t_s[-1] - t_s[k0]), 2),
                outage_path_m=round(path_out, 1), map_updates=int((out_df["mode"] == "MAP").sum()),
                vo_failures=int((out_df["mode"] == "VO?").sum()),
                mean_error_m=round(float(out_df.error_m.mean()), 2), max_error_m=round(float(out_df.error_m.max()), 2),
                final_error_m=round(float(out_df.error_m.iloc[-1]), 2),
                final_error_pct_of_path=round(100 * float(out_df.error_m.iloc[-1]) / max(path_out, 1e-6), 1),
                fps=round(len(df) / dt, 2))
    json.dump(summ, open(a.out.replace(".csv", "_ozet.json"), "w"), indent=1)
    print(json.dumps(summ), flush=True)


if __name__ == "__main__":
    main()
