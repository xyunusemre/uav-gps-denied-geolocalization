"""Step O: can a single DJI 0021 frame be placed on the map once its scale and heading are right?

Inputs the matcher receives: the frame, the barometric height (+ take-off offset), the calibrated
horizontal FOV and the compass heading (gimbal yaw from IMU/magnetometer). No GNSS.
Two searches per frame and per image representation:
  global : the whole map (an initial fix)
  oracle : a 300 m x 300 m crop centred on the GNSS position (diagnostic, labelled "tani")
The frame is scaled to the map resolution, the map is rotated so that the camera heading points up,
and normalised cross-correlation is evaluated everywhere. The GNSS position is read only to score.
SIFT inside the oracle crop is added for comparison with the E9 test of step G.
"""
import argparse, glob, math, os, sys
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_inventory import ll_to_utm


def rep(bgr, kind):
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    if kind == "gri":
        return g
    if kind == "gradyan":
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
        return cv2.GaussianBlur(np.sqrt(gx * gx + gy * gy), (0, 0), 1.0)
    if kind == "kenar":   # binary edges, blurred so that small offsets still overlap
        e = cv2.Canny(g.astype(np.uint8), 40, 120).astype(np.float32)
        return cv2.GaussianBlur(e, (0, 0), 1.5)
    if kind == "kirmizi":  # red chroma: red markings that survived the repaint
        b, gg, r = [c.astype(np.float32) for c in cv2.split(bgr)]
        return cv2.GaussianBlur(np.maximum(r - np.maximum(gg, b), 0), (0, 0), 1.0)
    if kind == "yon":      # gradient orientation, doubled angle: unchanged when contrast is inverted
        g = cv2.GaussianBlur(g, (0, 0), 1.0)
        gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
        m = np.sqrt(gx * gx + gy * gy) + 1e-6
        c2 = (gx * gx - gy * gy) / m; s2 = 2 * gx * gy / m      # |g| * (cos 2t, sin 2t)
        return np.dstack([c2, s2])
    raise ValueError(kind)


def ncc(Mr, Tr):
    """TM_CCOEFF_NORMED, averaged over channels; positions with a flat map window get -1."""
    if Mr.ndim == 2:
        Mr, Tr = Mr[..., None], Tr[..., None]
    acc = None
    for k in range(Mr.shape[2]):
        r = cv2.matchTemplate(np.ascontiguousarray(Mr[..., k]), np.ascontiguousarray(Tr[..., k]), cv2.TM_CCOEFF_NORMED)
        th, tw = Tr.shape[:2]
        mu = cv2.boxFilter(Mr[..., k], -1, (tw, th), anchor=(0, 0), normalize=True, borderType=cv2.BORDER_CONSTANT)
        mu2 = cv2.boxFilter(Mr[..., k] ** 2, -1, (tw, th), anchor=(0, 0), normalize=True, borderType=cv2.BORDER_CONSTANT)
        flat = (mu2 - mu ** 2)[:r.shape[0], :r.shape[1]] < 1e-3 * max(1e-6, float(np.var(Tr[..., k])))
        r = np.where(flat, -1, np.nan_to_num(r, nan=-1, posinf=-1, neginf=-1))
        acc = r if acc is None else acc + r
    return acc / Mr.shape[2]


def peaks(R, n=5, nms=20):
    R = R.copy(); out = []
    for _ in range(n):
        _, v, _, (x, y) = cv2.minMaxLoc(R)
        out.append((x, y, v))
        R[max(0, y - nms):y + nms + 1, max(0, x - nms):x + nms + 1] = -2
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("--map", required=True); ap.add_argument("--telemetry", required=True)
    ap.add_argument("--hfov", type=float, required=True); ap.add_argument("--offset-m", type=float, default=0.0)
    ap.add_argument("--frames", default="0,25,57,85,115"); ap.add_argument("--up", type=float, default=2.0)
    ap.add_argument("--kinds", default="gri,gradyan,kenar,kirmizi,yon"); ap.add_argument("--no-sift", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    paths = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    tel = pd.read_csv(a.telemetry).set_index("src_frame")
    baro = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["baro_alt_m"].to_numpy()
    im = Image.open(a.map); sc, tp = im.tag_v2[33550], im.tag_v2[33922]
    M0 = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    G = sc[0] / a.up
    M = cv2.resize(M0, None, fx=a.up, fy=a.up, interpolation=cv2.INTER_CUBIC)
    Hh, Ww = M.shape[:2]
    sift = cv2.SIFT_create(8000); bf = cv2.BFMatcher(cv2.NORM_L2)
    rows = []; cache = {}
    frames_sel = range(0, len(paths), int(a.frames[1:])) if a.frames.startswith("/") else [int(x) for x in a.frames.split(",")]
    kinds = a.kinds.split(",")
    for i in frames_sel:
        f = cv2.imread(paths[i]); fh, fw = f.shape[:2]
        agl = baro[i] + a.offset_m
        heading = float(tel.loc[int(gt.src_frame[i]), "gimbal_yaw_deg"])        # compass, not GNSS
        gsd = 2 * agl * math.tan(math.radians(a.hfov) / 2) / fw
        s = gsd / G
        T = cv2.resize(f, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        # rotate the map so that the camera heading points up (frame needs no rotation)
        hk = round(heading, 1)
        if hk not in cache:
            R = cv2.getRotationMatrix2D((Ww / 2, Hh / 2), heading, 1.0)
            c, sn = abs(R[0, 0]), abs(R[0, 1]); W2, H2 = int(Hh * sn + Ww * c), int(Hh * c + Ww * sn)
            R[0, 2] += W2 / 2 - Ww / 2; R[1, 2] += H2 / 2 - Hh / 2
            MR = cv2.warpAffine(M, R, (W2, H2), borderValue=(0, 0, 0))
            valid = cv2.warpAffine(np.ones(M.shape[:2], np.uint8), R, (W2, H2))
            cache = {hk: (R, MR, valid, {k: rep(MR, k) for k in kinds})}
        R, MR, valid, mreps = cache[hk]
        Ri = cv2.invertAffineTransform(R)
        ux, uy = ll_to_utm(gt.lat[i], gt.lon[i])
        gtx, gty = (ux - tp[3]) / G, (tp[4] - uy) / G                       # GNSS in map px (score only)
        gtr = R @ np.array([gtx, gty, 1.0])
        th, tw = T.shape[:2]
        for kind in kinds:
            res = ncc(mreps[kind], rep(T, kind))
            # only positions whose template window lies fully on the map
            ok = cv2.erode(valid, np.ones((th, tw), np.uint8), anchor=(0, 0))[:res.shape[0], :res.shape[1]] > 0
            res[~ok] = -1
            def err(x, y):
                cx, cy = Ri @ np.array([x + tw / 2, y + th / 2, 1.0])
                return float(np.hypot(cx - gtx, cy - gty) * G)
            gx0, gy0 = int(round(gtr[0] - tw / 2)), int(round(gtr[1] - th / 2))
            gv = float(res[gy0, gx0]) if 0 <= gy0 < res.shape[0] and 0 <= gx0 < res.shape[1] else np.nan
            gv_local = float(res[max(0, gy0 - 8):gy0 + 9, max(0, gx0 - 8):gx0 + 9].max())   # within 2 m
            pk = peaks(res, 5, int(20 / G))
            better = float((res > gv_local).sum()) / float(ok.sum())
            # oracle: 300 m x 300 m around the GNSS position
            r = int(150 / G); sub = res[max(0, gy0 - r):gy0 + r, max(0, gx0 - r):gx0 + r]
            _, ov, _, (ox, oy) = cv2.minMaxLoc(sub)
            ox += max(0, gx0 - r); oy += max(0, gy0 - r)
            rows.append(dict(frame=i, agl_m=round(agl, 1), heading_deg=heading, temsil=kind,
                             sablon_px=f"{tw}x{th}", kare_ayak_izi_m=f"{fw*gsd:.1f}x{fh*gsd:.1f}",
                             global_en_iyi_hata_m=round(err(*pk[0][:2]), 1), global_en_iyi_skor=round(pk[0][2], 3),
                             global_ilk5_min_hata_m=round(min(err(x, y) for x, y, _ in pk), 1),
                             gercek_konum_skoru=round(gv_local, 3), daha_iyi_konum_orani=round(better, 5),
                             tani_kesit_hata_m=round(err(ox, oy), 1), tani_kesit_skor=round(ov, 3)))
        if a.no_sift:
            continue
        # SIFT inside the oracle crop (diagnostic), frame north-up via the compass heading
        r = int(150 / G); x0, y0 = int(gtx) - r, int(gty) - r
        crop = cv2.cvtColor(M[max(0, y0):y0 + 2 * r, max(0, x0):x0 + 2 * r], cv2.COLOR_BGR2GRAY)
        Rf = cv2.getRotationMatrix2D((tw / 2, th / 2), -heading, 1.0)
        c, sn = abs(Rf[0, 0]), abs(Rf[0, 1]); W3, H3 = int(th * sn + tw * c), int(th * c + tw * sn)
        Rf[0, 2] += W3 / 2 - tw / 2; Rf[1, 2] += H3 / 2 - th / 2
        Tn = cv2.warpAffine(cv2.cvtColor(T, cv2.COLOR_BGR2GRAY), Rf, (W3, H3))
        k1, d1 = sift.detectAndCompute(Tn, None); k2, d2 = sift.detectAndCompute(crop, None)
        inl, e = 0, np.nan
        if d1 is not None and d2 is not None and len(k1) >= 4:
            m = [p for p, q in bf.knnMatch(d1, d2, k=2) if p.distance < 0.8 * q.distance]
            if len(m) >= 4:
                src = np.float32([k1[p.queryIdx].pt for p in m]); dst = np.float32([k2[p.trainIdx].pt for p in m])
                A, msk = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3 / G * 0.5)
                if A is not None:
                    inl = int(msk.sum()); cx, cy = A @ np.array([W3 / 2, H3 / 2, 1.0])
                    e = float(np.hypot(cx + max(0, x0) - gtx, cy + max(0, y0) - gty) * G)
        rows.append(dict(frame=i, agl_m=round(agl, 1), heading_deg=heading, temsil="sift_tani_kesit",
                         sablon_px=f"{tw}x{th}", kare_ayak_izi_m=f"{fw*gsd:.1f}x{fh*gsd:.1f}",
                         tani_kesit_hata_m=round(e, 1) if np.isfinite(e) else None, sift_inlier=inl,
                         sift_nokta_kare=len(k1), sift_nokta_harita=len(k2)))
        print(i, flush=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
