"""Step R: footprint rule from map-to-map matching (no flight needed).

A query is rendered from map A as a perfect nadir camera would see it: a w x (w*aspect) m rectangle centred on a
test point, north-up with an optional heading error. It is matched against map B (another imagery source of
the same place) inside a relock window: the window is centred on a prediction that is off by up to
--pred-err-m and is --margin-m larger than the footprint on every side. The estimate is the query centre
mapped through a RANSAC similarity. Outcome per query: correct (< --ok-m), near (< --far-m), wrong, or rejected.

Two imagery sources of the same campus differ less than a drone frame and a satellite map do, so the width at
which this succeeds is a lower bound on what a real flight needs. Test points are drawn at random (seeded),
not from any flight; no GNSS is involved.

    python tools/step_r_footprint_sweep.py --map-a maps_alt/kampus_esri_utm35n.tif \
        --map-b ../uav_final/uav_final/sakarya_kampus_ref.tif --matcher aliked --out lg_scratch/step_r/esri_google.csv
"""
import argparse, json, math, os, sys, time
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_map(path):
    im = Image.open(path)
    G = im.tag_v2[33550][0] if 33550 in im.tag_v2 else 0.5
    return cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR), G


def render(M, G, px, py, w_m, h_m, gsd, theta):
    """Footprint centred on map pixel (px, py): w_m wide (east at theta=0), h_m deep, at gsd m/px."""
    W, H = int(round(w_m / gsd)), int(round(h_m / gsd))
    u, v = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    right, fwd = (u - (W - 1) / 2.0) * gsd, -(v - (H - 1) / 2.0) * gsd
    E = right * math.cos(theta) + fwd * math.sin(theta)
    N = -right * math.sin(theta) + fwd * math.cos(theta)
    return cv2.remap(M, (px + E / G).astype(np.float32), (py - N / G).astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def n_kp(img, fixed, density):
    """Keypoint budget: fixed, or density per 1000 pixels so that a larger window is not thinned out."""
    return fixed if density <= 0 else max(256, int(density * img.shape[0] * img.shape[1] / 1000.0))


class Orb:
    def __init__(self, n=4000, density=0.0):
        self.n, self.density = n, density
        self.det = cv2.ORB_create(n, fastThreshold=10); self.bf = cv2.BFMatcher(cv2.NORM_HAMMING)

    def _det(self, img):
        self.det.setMaxFeatures(n_kp(img, self.n, self.density))
        return self.det.detectAndCompute(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), None)

    def match(self, a, b):
        k1, d1 = self._det(a)
        k2, d2 = self._det(b)
        if d1 is None or d2 is None or len(k1) < 4 or len(k2) < 4:
            return np.zeros((0, 2)), np.zeros((0, 2))
        m = [p for p, q in self.bf.knnMatch(d1, d2, k=2) if p.distance < 0.85 * q.distance]
        return (np.float32([k1[p.queryIdx].pt for p in m]).reshape(-1, 2),
                np.float32([k2[p.trainIdx].pt for p in m]).reshape(-1, 2))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map-a", required=True, help="source the query is rendered from")
    ap.add_argument("--map-b", required=True, help="reference map searched")
    ap.add_argument("--out", required=True)
    ap.add_argument("--matcher", default="aliked", choices=["aliked", "orb"])
    ap.add_argument("--widths", default="50,75,100,125,150,200,300,400")
    ap.add_argument("--aspect", type=float, default=1.0, help="footprint depth / width")
    ap.add_argument("--points", type=int, default=40); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--margin-m", type=float, default=60.0); ap.add_argument("--pred-err-m", type=float, default=30.0)
    ap.add_argument("--heading-err-deg", type=float, default=0.0, help="uniform in +-this")
    ap.add_argument("--gsd", type=float, default=0.5); ap.add_argument("--min-inliers", type=int, default=15)
    ap.add_argument("--ok-m", type=float, default=5.0); ap.add_argument("--far-m", type=float, default=15.0)
    ap.add_argument("--max-kp", type=int, default=2048, help="fixed keypoint budget (ALIKED; ORB uses 4000)")
    ap.add_argument("--kp-density", type=float, default=0.0,
                    help="keypoints per 1000 px instead of a fixed budget (0 = fixed)")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    MA, GA = load_map(a.map_a); MB, GB = load_map(a.map_b)
    assert MA.shape == MB.shape and abs(GA - GB) < 1e-6, "maps must share one grid"
    G = GA
    widths = [float(x) for x in a.widths.split(",")]
    big = max(widths) * max(1.0, a.aspect) * math.sqrt(2) / 2 + a.margin_m + a.pred_err_m   # metres from edge
    rng = np.random.default_rng(a.seed)
    lo_x, hi_x = big / G, MA.shape[1] - big / G; lo_y, hi_y = big / G, MA.shape[0] - big / G
    assert hi_x > lo_x and hi_y > lo_y, "largest footprint does not fit in the map"
    pts = np.c_[rng.uniform(lo_x, hi_x, a.points), rng.uniform(lo_y, hi_y, a.points)]
    thetas = np.radians(rng.uniform(-a.heading_err_deg, a.heading_err_deg, a.points))
    pred = rng.uniform(0, a.pred_err_m, a.points); pang = rng.uniform(0, 2 * math.pi, a.points)
    if a.matcher == "aliked":
        if a.kp_density > 0:
            mt = AlikedLG(a.max_kp, a.kp_density)
        else:
            from tools.oracle_match import AlikedLightGlue
            mt = AlikedLightGlue(a.max_kp)
    else:
        mt = Orb(4000, a.kp_density)
    rows = []; t0 = time.perf_counter()
    for w in widths:
        h = w * a.aspect
        for i, (px, py) in enumerate(pts):
            q = render(MA, G, px, py, w, h, a.gsd, thetas[i])
            # relock window on map B, centred on the prediction
            cx, cy = px + pred[i] * math.cos(pang[i]) / G, py - pred[i] * math.sin(pang[i]) / G
            side_m = max(w, h) * math.sqrt(2) + 2 * a.margin_m if a.heading_err_deg > 0 else max(w, h) + 2 * a.margin_m
            win = render(MB, G, cx, cy, side_m, side_m, a.gsd, 0.0)
            ts = time.perf_counter(); p1, p2 = mt.match(q, win); dt = time.perf_counter() - ts
            r = dict(point=i, width_m=w, depth_m=h, heading_err_deg=round(math.degrees(thetas[i]), 2),
                     matches=len(p1), inliers=0, scale=np.nan, rot_deg=np.nan, err_m=np.nan, outcome="ret",
                     match_s=round(dt, 3))
            if len(p1) >= 4:
                A, msk = cv2.estimateAffinePartial2D(np.float32(p1), np.float32(p2), method=cv2.RANSAC,
                                                     ransacReprojThreshold=4.0)
                if A is not None:
                    s = math.hypot(A[0, 0], A[1, 0]); inl = int(msk.sum())
                    r.update(inliers=inl, scale=round(s, 3), rot_deg=round(math.degrees(math.atan2(A[1, 0], A[0, 0])), 2))
                    if inl >= a.min_inliers and 0.8 < s < 1.25:
                        Hq, Wq = q.shape[:2]; Sw = win.shape[0]
                        z = A @ np.array([(Wq - 1) / 2.0, (Hq - 1) / 2.0, 1.0])          # window px
                        ex = (z[0] - (Sw - 1) / 2.0) * a.gsd; ny = -(z[1] - (Sw - 1) / 2.0) * a.gsd   # east, north of window centre
                        e_true = (px - cx) * G; n_true = -(py - cy) * G
                        err = math.hypot(ex - e_true, ny - n_true)
                        r.update(err_m=round(err, 2),
                                 outcome="dogru" if err < a.ok_m else ("yakin" if err < a.far_m else "yanlis"))
            rows.append(r)
        d = pd.DataFrame([x for x in rows if x["width_m"] == w])
        print(f"w={w:.0f} m: dogru {(d.outcome == 'dogru').sum()}/{len(d)}, yanlis {(d.outcome == 'yanlis').sum()}, "
              f"medyan inlier {d.inliers.median():.0f}, {time.perf_counter() - t0:.0f} s", flush=True)
    df = pd.DataFrame(rows); df.to_csv(a.out, index=False)
    summ = (df.groupby("width_m")
            .agg(sorgu=("point", "size"), dogru=("outcome", lambda s: int((s == "dogru").sum())),
                 yakin=("outcome", lambda s: int((s == "yakin").sum())),
                 yanlis=("outcome", lambda s: int((s == "yanlis").sum())), ret=("outcome", lambda s: int((s == "ret").sum())),
                 medyan_eslesme=("matches", "median"), medyan_inlier=("inliers", "median"),
                 medyan_hata_dogru_m=("err_m", lambda s: float(s[s < a.ok_m].median()) if (s < a.ok_m).any() else np.nan),
                 ort_sure_s=("match_s", "mean"))
            .reset_index())
    summ["dogru_oran"] = (summ.dogru / summ.sorgu).round(3)
    summ.to_csv(a.out.replace(".csv", "_ozet.csv"), index=False)
    cfg = {k: v for k, v in vars(a).items()}; cfg["map_a"] = os.path.basename(a.map_a); cfg["map_b"] = os.path.basename(a.map_b)
    json.dump(cfg, open(a.out.replace(".csv", "_ayar.json"), "w"), indent=1)
    print(summ.to_string(index=False))


class AlikedLG:
    """ALIKED + LightGlue (kornia) with a keypoint budget that can follow the image size."""
    def __init__(self, n=2048, density=0.0):
        import torch, kornia.feature as KF
        self.torch, self.KF, self.n, self.density = torch, KF, n, density
        self.dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.ext = {}; self.lg = KF.LightGlue("aliked").eval().to(self.dev)

    def _feats(self, img):
        k = n_kp(img, self.n, self.density); k = int(math.ceil(k / 512.0) * 512)
        if k not in self.ext:
            self.ext[k] = self.KF.ALIKED.from_pretrained("aliked-n16", max_num_keypoints=k).eval().to(self.dev)
        t = self.torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float()[None] / 255.0
        with self.torch.inference_mode():
            f = self.ext[k](t.to(self.dev))[0]
        return {"keypoints": f.keypoints[None], "descriptors": f.descriptors[None],
                "image_size": self.torch.tensor([[img.shape[1], img.shape[0]]], device=self.dev)}

    def match(self, a, b):
        fa, fb = self._feats(a), self._feats(b)
        with self.torch.inference_mode():
            m = self.lg({"image0": fa, "image1": fb})["matches"][0].cpu().numpy()
        if len(m) == 0:
            return np.zeros((0, 2)), np.zeros((0, 2))
        return fa["keypoints"][0].cpu().numpy()[m[:, 0]], fb["keypoints"][0].cpu().numpy()[m[:, 1]]


if __name__ == "__main__":
    main()
