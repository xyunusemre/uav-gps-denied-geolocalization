"""Step S on real frames: blind initial fix of DJI ground-plane canvases (no position prior, no GNSS).

Each canvas (dji_oblique_to_dataset.py) is turned north-up with the compass (gimbal yaw), cut to its valid
footprint and resampled to the map GSD. The whole map is covered with tiles (footprint diagonal + 2*margin,
stride 2*margin) and the footprint is matched against every tile (ALIKED + LightGlue, RANSAC similarity with a
wide scale range, because the canvases carry a scale error). The best tile gives the footprint position; the
aircraft is placed by stepping back from the footprint centre with the match's own rotation and scale.
GNSS is read only to score. A second, GNSS-free check groups the per-frame answers: frames whose aircraft
estimates agree with a constant-velocity track within --track-m are counted as one consistent group.
"""
import argparse, glob, json, math, os, sys, time
import cv2, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.step_r_footprint_sweep import load_map, render, AlikedLG
from tools.real_inventory import ll_to_utm


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset"); ap.add_argument("--map", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=int, default=1); ap.add_argument("--margin-m", type=float, default=60.0)
    ap.add_argument("--gsd", type=float, default=0.5); ap.add_argument("--min-inliers", type=int, default=15)
    ap.add_argument("--smin", type=float, default=0.7); ap.add_argument("--smax", type=float, default=1.4)
    ap.add_argument("--max-kp", type=int, default=2048); ap.add_argument("--track-m", type=float, default=15.0)
    ap.add_argument("--track-min-inliers", type=int, default=8,
                    help="second, GNSS-free decision: frames with at least this many inliers that fit one track")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    MB, G = load_map(a.map)
    from PIL import Image
    tp = Image.open(a.map).tag_v2[33922]
    meta = json.load(open(os.path.join(a.dataset, "meta.json"))); g = meta["canvas"]["gsd_m"]
    paths = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    yaw = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["gimbal_yaw_deg"].to_numpy()
    vm = cv2.imread(os.path.join(a.dataset, "valid_mask.png"), cv2.IMREAD_GRAYSCALE)
    side = vm.shape[0]; cc = ((side - 1) / 2.0, (side - 1) / 2.0)
    ux, uy = ll_to_utm(gt.lat.to_numpy(), gt.lon.to_numpy())
    ge, gn = ux - tp[3], uy - tp[4]                       # GNSS east/north from the map origin (m), scoring only
    mt = AlikedLG(a.max_kp, 0.0); torch = mt.torch
    Wm, Hm = MB.shape[1] * G, MB.shape[0] * G
    tiles = None; rows = []; t0 = time.perf_counter(); tw = g / a.gsd
    for k in range(0, len(paths), a.every):
        R = cv2.getRotationMatrix2D(cc, -yaw[k], 1.0)
        nu = cv2.warpAffine(cv2.imread(paths[k]), R, (side, side), flags=cv2.INTER_LINEAR)
        mk = cv2.warpAffine(vm, R, (side, side), flags=cv2.INTER_NEAREST)
        mk = cv2.erode((mk > 0).astype(np.uint8) * 255, np.ones((9, 9), np.uint8))
        ys, xs = np.where(mk > 0); bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        tm = nu[by0:by1, bx0:bx1].copy(); tmk = mk[by0:by1, bx0:bx1]; tm[tmk == 0] = 0
        tm = cv2.resize(tm, None, fx=tw, fy=tw, interpolation=cv2.INTER_AREA)
        tmk = cv2.resize(tmk, (tm.shape[1], tm.shape[0]), interpolation=cv2.INTER_NEAREST)
        fcx, fcy = xs.mean(), ys.mean()                    # footprint centre (canvas px)
        off = complex((fcx - cc[0]) * g, (fcy - cc[1]) * g)   # canvas offset footprint - aircraft (m, x east, y south)
        if tiles is None:                                  # tile size from the first footprint, with room for rotation
            ext = math.hypot(*tm.shape[:2]) * a.gsd * 1.1
            tside = ext + 2 * a.margin_m; stride = 2 * a.margin_m
            cxs = np.unique(np.minimum(np.arange(tside / 2, Wm - tside / 2 + stride, stride), Wm - tside / 2))
            cys = np.unique(np.minimum(np.arange(tside / 2, Hm - tside / 2 + stride, stride), Hm - tside / 2))
            tiles = []
            for cy in cys:
                for cx in cxs:
                    img = render(MB, G, cx / G, cy / G, tside, tside, a.gsd, 0.0)
                    tiles.append((cx, cy, mt._feats(img), img.shape[0]))
        fq = mt._feats(tm); kq = fq["keypoints"][0].cpu().numpy()
        inm = tmk[np.clip(kq[:, 1].astype(int), 0, tmk.shape[0] - 1), np.clip(kq[:, 0].astype(int), 0, tmk.shape[1] - 1)] > 0
        Hq, Wq = tm.shape[:2]; cfx, cfy = (fcx - bx0) * tw, (fcy - by0) * tw
        cands = []
        for cx, cy, ft, S in tiles:
            with torch.inference_mode():
                m = mt.lg({"image0": fq, "image1": ft})["matches"][0].cpu().numpy()
            m = m[inm[m[:, 0]]] if len(m) else m
            if len(m) < 4:
                continue
            p1 = kq[m[:, 0]]; p2 = ft["keypoints"][0].cpu().numpy()[m[:, 1]]
            A, msk = cv2.estimateAffinePartial2D(np.float32(p1), np.float32(p2), method=cv2.RANSAC, ransacReprojThreshold=4.0)
            if A is None:
                continue
            s = math.hypot(A[0, 0], A[1, 0]); inl = int(msk.sum())
            if not (a.smin < s < a.smax):
                continue
            z = A @ np.array([cfx, cfy, 1.0])                # footprint centre in the tile (px)
            fe = cx + (z[0] - (S - 1) / 2.0) * a.gsd; fs = cy + (z[1] - (S - 1) / 2.0) * a.gsd   # east, south (m)
            st = complex(A[0, 0], A[1, 0]) * off             # step back with the match's rotation and scale
            cands.append((inl, fe - st.real, -(fs - st.imag), s, math.degrees(math.atan2(A[1, 0], A[0, 0])), len(m)))
        r = dict(frame=k, t_s=round(float(gt.t_s.iloc[k]), 3), tiles=len(tiles), best_inliers=0, second_inliers=0,
                 scale=np.nan, rot_deg=np.nan, err_m=np.nan, est_e=np.nan, est_n=np.nan, accepted=False)
        if cands:
            cands.sort(key=lambda c: -c[0]); b = cands[0]
            sec = [c for c in cands[1:] if math.hypot(c[1] - b[1], c[2] - b[2]) > 50]
            r.update(best_inliers=b[0], second_inliers=sec[0][0] if sec else 0, scale=round(b[3], 3), rot_deg=round(b[4], 2),
                     est_e=b[1], est_n=b[2], err_m=round(math.hypot(b[1] - ge[k], b[2] - gn[k]), 2),
                     accepted=b[0] >= a.min_inliers)
        rows.append(r)
        print(json.dumps({kk: (vv if not isinstance(vv, float) or np.isfinite(vv) else None) for kk, vv in r.items()
                          if kk not in ("est_e", "est_n")}), flush=True)
    df = pd.DataFrame(rows)

    def track(sub):
        """Largest set of frames whose estimates fit one constant-velocity track (<= 25 m/s) within track-m."""
        best = np.zeros(len(sub), bool)
        if len(sub) < 3:
            return best
        t = sub.t_s.to_numpy(); E = sub.est_e.to_numpy(); N = sub.est_n.to_numpy()
        for i in range(len(sub)):
            for j in range(i + 1, len(sub)):
                if t[j] == t[i]:
                    continue
                ve, vn = (E[j] - E[i]) / (t[j] - t[i]), (N[j] - N[i]) / (t[j] - t[i])
                if math.hypot(ve, vn) > 25:
                    continue
                inn = np.hypot(E - (E[i] + ve * (t - t[i])), N - (N[i] + vn * (t - t[i]))) < a.track_m
                if inn.sum() > best.sum():
                    best = inn
        return best
    acc = df[df.accepted]; grp = int(track(acc).sum())
    low = df[df.best_inliers >= a.track_min_inliers].copy(); low["iz"] = track(low)
    df["iz_uyumlu"] = df.frame.isin(low.frame[low.iz])          # GNSS-free decision on the low bar
    df[["frame", "t_s", "best_inliers", "est_e", "est_n", "err_m"]].to_csv(a.out.replace(".csv", "_konum.csv"), index=False)  # local only
    df.drop(columns=["est_e", "est_n"]).to_csv(a.out, index=False)       # no positions in the output
    summ = dict(dataset=os.path.basename(os.path.normpath(a.dataset)), map=os.path.basename(a.map), frames=len(df),
                tiles=int(df.tiles.iloc[0]), accepted=int(df.accepted.sum()),
                accepted_within_15m=int((df.accepted & (df.err_m < 15)).sum()),
                accepted_within_30m=int((df.accepted & (df.err_m < 30)).sum()),
                best_within_30m=int((df.err_m < 30).sum()), consistent_track_frames=grp,
                low_bar_frames=int(len(low)), low_bar_track_frames=int(df.iz_uyumlu.sum()),
                low_bar_track_median_err_m=float(df[df.iz_uyumlu].err_m.median()) if df.iz_uyumlu.any() else None,
                low_bar_track_max_err_m=float(df[df.iz_uyumlu].err_m.max()) if df.iz_uyumlu.any() else None,
                median_scale=float(df.scale.median()), median_rot_deg=float(df.rot_deg.median()),
                s_per_frame=round((time.perf_counter() - t0) / len(df), 2))
    json.dump(summ, open(a.out.replace(".csv", "_ozet.json"), "w"), indent=1)
    print(json.dumps(summ), flush=True)


if __name__ == "__main__":
    main()
