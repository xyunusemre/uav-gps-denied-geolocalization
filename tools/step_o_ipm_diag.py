"""Step O: placing ground-plane (IPM) frames of oblique DJI video on the map, without the pipeline.

For sampled frames of a dataset written by dji_oblique_to_dataset.py:
  * NCC (several image representations) of the projected area against the whole map, heading from
    the gimbal yaw (on-board), scale from the canvas GSD   -> global search (an initial fix)
  * the same restricted to 400 m x 400 m around the GNSS position          -> diagnostic ("tani")
  * SIFT and ORB + RANSAC (similarity) inside that crop                     -> diagnostic ("tani")
The error is the distance between the estimated and the GNSS position of the aircraft (canvas centre).
"""
import argparse, glob, json, math, os, sys
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_inventory import ll_to_utm
from step_o_ncc import rep


def ncc_masked(Mr, Tr, Tm):
    if Mr.ndim == 2:
        Mr, Tr = Mr[..., None], Tr[..., None]
    acc = 0
    for k in range(Mr.shape[2]):
        r = cv2.matchTemplate(np.ascontiguousarray(Mr[..., k]), np.ascontiguousarray(Tr[..., k]),
                              cv2.TM_CCOEFF_NORMED, mask=Tm)
        acc = acc + np.nan_to_num(r, nan=-1, posinf=-1, neginf=-1)
    return acc / Mr.shape[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("--map", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=int, default=5); ap.add_argument("--kinds", default="gri,gradyan,yon,kirmizi")
    ap.add_argument("--crop-m", type=float, default=200.0)
    a = ap.parse_args()
    meta = json.load(open(os.path.join(a.dataset, "meta.json"))); g = meta["canvas"]["gsd_m"]
    paths = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    sens = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))
    vm = cv2.imread(os.path.join(a.dataset, "valid_mask.png"), cv2.IMREAD_GRAYSCALE)
    im = Image.open(a.map); sc, tp = im.tag_v2[33550], im.tag_v2[33922]; G = sc[0]
    M = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR); Hh, Ww = M.shape[:2]
    s = g / G
    ys, xs = np.where(vm > 0); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    side = vm.shape[0]; cc = (side - 1) / 2.0
    Tm = cv2.resize(vm[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    Tm = cv2.erode(Tm, np.ones((5, 5), np.uint8))
    off = np.array([(cc - x0) * s, (cc - y0) * s])          # aircraft position inside the template (px)
    sift = cv2.SIFT_create(4000); orb = cv2.ORB_create(4000, fastThreshold=10)
    rows, cache = [], {}
    for i in range(0, len(paths), a.every):
        f = cv2.imread(paths[i])[y0:y1, x0:x1]
        T = cv2.resize(f, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        th, tw = T.shape[:2]
        heading = float(sens.gimbal_yaw_deg[i])
        hk = round(heading, 1)
        if hk not in cache:
            R = cv2.getRotationMatrix2D((Ww / 2, Hh / 2), heading, 1.0)
            c, sn = abs(R[0, 0]), abs(R[0, 1]); W2, H2 = int(Hh * sn + Ww * c), int(Hh * c + Ww * sn)
            R[0, 2] += W2 / 2 - Ww / 2; R[1, 2] += H2 / 2 - Hh / 2
            MR = cv2.warpAffine(M, R, (W2, H2)); valid = cv2.warpAffine(np.ones((Hh, Ww), np.uint8), R, (W2, H2))
            cache = {hk: (R, MR, valid, {k: rep(MR, k) for k in a.kinds.split(",")})}
        R, MR, valid, mreps = cache[hk]; Ri = cv2.invertAffineTransform(R)
        ux, uy = ll_to_utm(gt.lat[i], gt.lon[i]); gx, gy = (ux - tp[3]) / G, (tp[4] - uy) / G
        gtr = R @ np.array([gx, gy, 1.0])
        def err_at(x, y):
            cx, cy = Ri @ np.array([x + off[0], y + off[1], 1.0]); return float(np.hypot(cx - gx, cy - gy) * G)
        for kind in a.kinds.split(","):
            res = ncc_masked(mreps[kind], rep(T, kind), Tm)
            okm = cv2.erode(valid, np.ones((th, tw), np.uint8), anchor=(0, 0))[:res.shape[0], :res.shape[1]] > 0
            res[~okm] = -1
            _, v, _, (bx, by) = cv2.minMaxLoc(res)
            ex, ey = int(round(gtr[0] - off[0])), int(round(gtr[1] - off[1]))
            r = int(a.crop_m / G)
            sub = res[max(0, ey - r):ey + r, max(0, ex - r):ex + r]
            _, ov, _, (ox, oy) = cv2.minMaxLoc(sub)
            loc = res[max(0, ey - 4):ey + 5, max(0, ex - 4):ex + 5]
            gv = float(loc.max()) if loc.size else np.nan
            rows.append(dict(frame=i, yontem="ncc_" + kind, global_hata_m=round(err_at(bx, by), 1), global_skor=round(v, 3),
                             tani_hata_m=round(err_at(ox + max(0, ex - r), oy + max(0, ey - r)), 1), tani_skor=round(ov, 3),
                             gercek_konum_skoru=round(gv, 3),
                             daha_iyi_oran=round(float((res > gv).sum()) / float(okm.sum()), 5)))
        # feature matching inside the crop (diagnostic): template north-up via the compass heading
        Rf = cv2.getRotationMatrix2D((0, 0), -heading, 1.0)
        corners = np.array([[0, 0], [tw, 0], [0, th], [tw, th]], float)
        rc = corners @ Rf[:, :2].T; mn = rc.min(0); Rf[:, 2] = -mn; W3, H3 = (rc.max(0) - mn).astype(int) + 1
        Tn = cv2.warpAffine(cv2.cvtColor(T, cv2.COLOR_BGR2GRAY), Rf, (W3, H3))
        Mn = cv2.warpAffine(Tm, Rf, (W3, H3), flags=cv2.INTER_NEAREST)
        offn = Rf @ np.array([off[0], off[1], 1.0])
        r = int(a.crop_m / G); cx0, cy0 = max(0, int(gx) - r), max(0, int(gy) - r)
        crop = cv2.cvtColor(M[cy0:int(gy) + r, cx0:int(gx) + r], cv2.COLOR_BGR2GRAY)
        for name, det, norm, ratio in [("sift", sift, cv2.NORM_L2, 0.8), ("orb", orb, cv2.NORM_HAMMING, 0.85)]:
            k1, d1 = det.detectAndCompute(Tn, Mn); k2, d2 = det.detectAndCompute(crop, None)
            inl, e = 0, np.nan
            if d1 is not None and d2 is not None and len(k1) >= 4:
                m = [p for p, q in cv2.BFMatcher(norm).knnMatch(d1, d2, k=2) if p.distance < ratio * q.distance]
                if len(m) >= 4:
                    A, msk = cv2.estimateAffinePartial2D(np.float32([k1[p.queryIdx].pt for p in m]),
                                                         np.float32([k2[p.trainIdx].pt for p in m]),
                                                         method=cv2.RANSAC, ransacReprojThreshold=3.0)
                    if A is not None:
                        inl = int(msk.sum()); px = A @ np.array([offn[0], offn[1], 1.0])
                        e = float(np.hypot(px[0] + cx0 - gx, px[1] + cy0 - gy) * G)
            rows.append(dict(frame=i, yontem=name + "_tani", tani_hata_m=round(e, 1) if np.isfinite(e) else None,
                             inlier=inl, nokta_kare=len(k1), nokta_harita=len(k2)))
        print(i, flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
