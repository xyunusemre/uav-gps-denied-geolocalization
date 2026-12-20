"""Step P: blind (GNSS-free) search of single real frames over the whole campus map.

Same protocol as the earlier blind test in the UAV folder (scripts/localize_frame.py): the map is cut
into tiles (default 1200 px, stride 600), tiles and frame are resized to at most --proc px, the frame
is tried in four 90-degree rotations, every tile is matched, a homography is fitted (MAGSAC, 8 px)
and the candidate with most inliers whose footprint is plausible wins. No position, scale or heading
is given to the matcher. The label (lat, lon of the frame centre on the ground) is read only to score.

Matchers: ALIKED + LightGlue from kornia (this repository's learned matcher) or, if the `lightglue`
package is installed, SuperPoint + LightGlue as in the earlier test.

Map: a Web Mercator mosaic (PNG) with a JSON describing its tile range and zoom (maps/campus.png and
campus_meta.json of the UAV folder: Esri World Imagery, zoom 18, about 0.45 m/px).
"""
import argparse, json, math, os, sys, time
import cv2, numpy as np, pandas as pd
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def px_to_latlon(px, py, meta):
    n = 2.0 ** meta["zoom"]
    xt = meta["x_min"] + px / meta["tile_size"]
    yt = meta["y_min"] + py / meta["tile_size"]
    lon = xt / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * yt / n))))
    return lat, lon


def latlon_to_px(lat, lon, meta):
    n = 2.0 ** meta["zoom"]
    xt = (lon + 180.0) / 360.0 * n
    lr = math.radians(lat)
    yt = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n
    return (xt - meta["x_min"]) * meta["tile_size"], (yt - meta["y_min"]) * meta["tile_size"]


def haversine_m(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371000.0 * math.asin(math.sqrt(h))


def resize_max(img, side):
    h, w = img.shape[:2]
    s = min(1.0, side / float(max(h, w)))
    if s < 1.0:
        img = cv2.resize(img, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA)
    return img, s


def rot90(img, ang):
    return {0: img, 90: cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), 180: cv2.rotate(img, cv2.ROTATE_180),
            270: cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)}[ang]


def tiles_of(w, h, size, stride):
    xs = list(range(0, max(1, w - size), stride))
    if not xs or (w - size) - xs[-1] > 150:
        xs.append(max(0, w - size))
    ys = list(range(0, max(1, h - size), stride))
    if not ys or (h - size) - ys[-1] > 150:
        ys.append(max(0, h - size))
    return [(x, y, min(w, x + size), min(h, y + size)) for y in ys for x in xs]


def plausible(poly, w, h):
    if not np.all(np.isfinite(poly)) or not cv2.isContourConvex(poly.reshape(-1, 1, 2).astype(np.float32)):
        return False
    area = abs(cv2.contourArea(poly.astype(np.float32)))
    if area < 15000 or area > 3500000:
        return False
    e = [np.linalg.norm(poly[(i + 1) % 4] - poly[i]) for i in range(4)]
    if min(e) < 50 or max(e) / max(min(e), 1e-6) > 8.0:
        return False
    cx, cy = poly.mean(axis=0)
    return 0 <= cx < w and 0 <= cy < h


class Matcher:
    def __init__(self, kind, max_kp, dev):
        self.kind, self.dev = kind, dev
        if kind == "aliked":
            import kornia.feature as KF
            self.ext = KF.ALIKED.from_pretrained("aliked-n16", max_num_keypoints=max_kp).eval().to(dev)
            self.lg = KF.LightGlue("aliked").eval().to(dev)
        else:
            from lightglue import LightGlue, SuperPoint
            self.ext = SuperPoint(max_num_keypoints=max_kp).eval().to(dev)
            self.lg = LightGlue(features="superpoint").eval().to(dev)

    @torch.inference_mode()
    def feats(self, rgb):
        t = torch.from_numpy(rgb).permute(2, 0, 1).float()[None].to(self.dev) / 255.0
        if self.kind == "aliked":
            f = self.ext(t)[0]
            return {"keypoints": f.keypoints[None], "descriptors": f.descriptors[None],
                    "image_size": torch.tensor([[rgb.shape[1], rgb.shape[0]]], device=self.dev)}
        return self.ext.extract(t)

    @torch.inference_mode()
    def match(self, fa, fb):
        out = self.lg({"image0": fa, "image1": fb})
        m = out["matches"][0] if self.kind == "aliked" else out["matches"][0]
        if m.numel() == 0:
            return np.zeros((0, 2), np.float32), np.zeros((0, 2), np.float32)
        m = m.cpu().numpy()
        ka = fa["keypoints"][0].cpu().numpy(); kb = fb["keypoints"][0].cpu().numpy()
        return ka[m[:, 0]].astype(np.float32), kb[m[:, 1]].astype(np.float32)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queries", required=True, help="CSV: query_id,source,image,gt_lat,gt_lon,mask_logo,...")
    ap.add_argument("--map", required=True); ap.add_argument("--meta", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--matcher", default="aliked", choices=["aliked", "superpoint"])
    ap.add_argument("--tile", type=int, default=1200); ap.add_argument("--stride", type=int, default=600)
    ap.add_argument("--proc", type=int, default=640); ap.add_argument("--max-kp", type=int, default=2048)
    ap.add_argument("--min-inliers", type=int, default=15)
    ap.add_argument("--qproc", type=int, default=0,
                    help="largest side of the query frame (0 = same as --proc); smaller brings its GSD closer to the tiles'")
    ap.add_argument("--topk", type=int, default=0,
                    help="also store the K best distinct candidates (map px, inliers, angle) in a 'candidates' column")
    ap.add_argument("--topk-distinct-px", type=float, default=110.0, help="candidates closer than this are one place")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    env = dict(torch=torch.__version__, cuda=torch.cuda.is_available(),
               gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None, opencv=cv2.__version__)
    print("ENV", json.dumps(env), flush=True)
    json.dump(env, open(os.path.join(a.out, "env.json"), "w"))
    meta = json.load(open(a.meta, encoding="utf-8"))
    M = cv2.cvtColor(cv2.imread(a.map), cv2.COLOR_BGR2RGB); mh, mw = M.shape[:2]
    mt = Matcher(a.matcher, a.max_kp, dev)
    t0 = time.perf_counter()
    tiles = tiles_of(mw, mh, a.tile, a.stride)
    bank = []
    for (x1, y1, x2, y2) in tiles:
        small, s = resize_max(M[y1:y2, x1:x2], a.proc)
        bank.append(((x1, y1), s, mt.feats(np.ascontiguousarray(small))))
    if dev == "cuda":
        torch.cuda.synchronize()
    prep = time.perf_counter() - t0
    print(f"MAP {len(tiles)} tiles prepared in {prep:.1f} s", flush=True)
    q = pd.read_csv(a.queries)
    rows = []
    flag = getattr(cv2, "USAC_MAGSAC", cv2.RANSAC)
    for _, r in q.iterrows():
        t1 = time.perf_counter()
        img = cv2.cvtColor(cv2.imread(r.image), cv2.COLOR_BGR2RGB)
        h0, w0 = img.shape[:2]
        mask = np.full((h0, w0), 255, np.uint8)
        if int(r.get("mask_logo", 0)):
            mask[int(h0 * 0.80):, int(w0 * 0.82):] = 0      # watermark corner of the UAV-folder videos
        best = dict(inliers=0)
        second = 0
        allc = []
        for ang in (0, 90, 180, 270):
            ri, rm = rot90(img, ang), rot90(mask, ang)
            qp = a.qproc if a.qproc > 0 else a.proc
            small, sd = resize_max(ri, qp); smask, _ = resize_max(rm, qp)
            fq = mt.feats(np.ascontiguousarray(small))
            hr, wr = ri.shape[:2]
            for (x1, y1), st, ft in bank:
                p1, p2 = mt.match(fq, ft)
                if len(p1) < a.min_inliers:
                    continue
                xs = np.clip(np.round(p1[:, 0]).astype(int), 0, smask.shape[1] - 1)
                ys = np.clip(np.round(p1[:, 1]).astype(int), 0, smask.shape[0] - 1)
                keep = smask[ys, xs] > 0
                p1, p2 = p1[keep] / sd, p2[keep] / st + np.array([x1, y1], np.float32)
                if len(p1) < a.min_inliers:
                    continue
                H, inl = cv2.findHomography(p1, p2, flag, 8.0, maxIters=3000)
                if H is None or inl is None:
                    continue
                n = int(inl.sum())
                if n < a.min_inliers:
                    continue
                poly = cv2.perspectiveTransform(np.array([[[0, 0], [wr, 0], [wr, hr], [0, hr]]], np.float32), H).reshape(-1, 2)
                if not plausible(poly, mw, mh):
                    continue
                c = cv2.perspectiveTransform(np.array([[[wr / 2.0, hr / 2.0]]], np.float32), H).reshape(2)
                if not (0 <= c[0] < mw and 0 <= c[1] < mh):
                    continue
                allc.append((n, float(c[0]), float(c[1]), ang))
                if n > best["inliers"]:
                    if best["inliers"] and np.hypot(*(c - best["c"])) > 60:
                        second = max(second, best["inliers"])
                    best = dict(inliers=n, matches=len(p1), angle=ang, c=c, tile=(x1, y1))
                elif np.hypot(*(c - best["c"])) > 60:
                    second = max(second, n)
        dt = time.perf_counter() - t1
        gx, gy = latlon_to_px(r.gt_lat, r.gt_lon, meta)
        row = dict(query_id=r.query_id, source=r.source, matcher=a.matcher, tile=a.tile, proc=a.proc,
                   **({"qproc": a.qproc} if a.qproc > 0 else {}),
                   inliers=best["inliers"], second_inliers=second, time_s=round(dt, 2))
        if best["inliers"]:
            lat, lon = px_to_latlon(float(best["c"][0]), float(best["c"][1]), meta)   # float64: float32 cost up to ~0.5 m
            err = haversine_m(r.gt_lat, r.gt_lon, lat, lon)
            row.update(angle=best["angle"], est_px=round(float(best["c"][0]), 1), est_py=round(float(best["c"][1]), 1),
                       gt_px=round(gx, 1), gt_py=round(gy, 1), error_m=round(err, 2))
        else:
            row.update(gt_px=round(gx, 1), gt_py=round(gy, 1), error_m=np.nan)
        if a.topk > 0:
            sel = []
            for n_, cx_, cy_, an_ in sorted(allc, key=lambda t: -t[0]):
                if all(math.hypot(cx_ - s_[0], cy_ - s_[1]) > a.topk_distinct_px for s_ in sel):
                    sel.append([round(cx_, 1), round(cy_, 1), n_, an_])
                if len(sel) >= a.topk:
                    break
            row["candidates"] = json.dumps(sel)
        rows.append(row)
        print("Q", json.dumps({k: (v if not isinstance(v, float) or np.isfinite(v) else None) for k, v in row.items()}), flush=True)
        pd.DataFrame(rows).to_csv(os.path.join(a.out, "blind_results.csv"), index=False)
    df = pd.DataFrame(rows)
    summ = []
    for src, g in df.groupby("source"):
        e = g.error_m
        summ.append(dict(source=src, matcher=a.matcher, n=len(g), found=int(e.notna().sum()),
                         within_5m=int((e <= 5).sum()), within_10m=int((e <= 10).sum()), within_15m=int((e <= 15).sum()),
                         median_error_m=round(float(e.median()), 2) if e.notna().any() else None,
                         mean_time_s=round(float(g.time_s.mean()), 2)))
    pd.DataFrame(summ).to_csv(os.path.join(a.out, "blind_summary.csv"), index=False)
    print("SUMMARY", pd.DataFrame(summ).to_string(), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
