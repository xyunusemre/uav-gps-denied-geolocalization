"""Step S: footprint rule for a blind initial fix (no position prior), from map-to-map matching.

Same queries as Step R (same seed, points and heading errors): a footprint rendered from map A. Unlike Step R
there is no prediction: map B is covered with overlapping tiles (side = footprint diagonal + 2*margin, stride
2*margin, so every footprint lies wholly inside at least one tile) and the query is matched against every tile.
The best tile (most RANSAC inliers with a plausible scale) gives the estimate; the best tile whose estimate is
more than --distinct-m away gives the runner-up, used to judge ambiguity. Tile features are computed once per
footprint size and reused for all queries.

Outcome: correct (< --ok-m), near (< --far-m), wrong, or rejected (best below --min-inliers). Thresholds can be
re-applied afterwards from the per-query CSV (best and runner-up inliers are stored).

    python tools/step_s_blind_sweep.py --map-a maps_alt/kampus_esri_utm35n.tif \
        --map-b ../uav_final/uav_final/sakarya_kampus_ref.tif --aspect 0.5625 --heading-err-deg 10 --out ...
"""
import argparse, json, math, os, sys, time
import cv2, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.step_r_footprint_sweep import load_map, render, AlikedLG


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map-a", required=True); ap.add_argument("--map-b", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--widths", default="100,150,200,300,400")
    ap.add_argument("--aspect", type=float, default=1.0); ap.add_argument("--heading-err-deg", type=float, default=0.0)
    ap.add_argument("--points", type=int, default=40); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--margin-m", type=float, default=60.0)
    ap.add_argument("--pred-err-m", type=float, default=30.0, help="only to draw the same points as Step R")
    ap.add_argument("--sample-width", type=float, default=400.0, help="largest Step R width, for the same points")
    ap.add_argument("--gsd", type=float, default=0.5); ap.add_argument("--min-inliers", type=int, default=15)
    ap.add_argument("--ok-m", type=float, default=5.0); ap.add_argument("--far-m", type=float, default=15.0)
    ap.add_argument("--distinct-m", type=float, default=50.0); ap.add_argument("--max-kp", type=int, default=2048)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
    MA, G = load_map(a.map_a); MB, GB = load_map(a.map_b)
    assert MA.shape == MB.shape and abs(G - GB) < 1e-6
    # identical draws to step_r_footprint_sweep.py
    big = a.sample_width * max(1.0, a.aspect) * math.sqrt(2) / 2 + a.margin_m + a.pred_err_m
    rng = np.random.default_rng(a.seed)
    lo_x, hi_x = big / G, MA.shape[1] - big / G; lo_y, hi_y = big / G, MA.shape[0] - big / G
    pts = np.c_[rng.uniform(lo_x, hi_x, a.points), rng.uniform(lo_y, hi_y, a.points)]
    thetas = np.radians(rng.uniform(-a.heading_err_deg, a.heading_err_deg, a.points))
    mt = AlikedLG(a.max_kp, 0.0); torch = mt.torch
    Wm, Hm = MB.shape[1] * G, MB.shape[0] * G                      # map size (m)
    rows = []; t0 = time.perf_counter()
    for w in [float(x) for x in a.widths.split(",")]:
        h = w * a.aspect
        ext = max(w, h) * (math.sqrt(2) if a.heading_err_deg > 0 else 1.0)
        side = ext + 2 * a.margin_m; stride = 2 * a.margin_m
        cxs = np.arange(side / 2, Wm - side / 2 + stride, stride); cxs = np.minimum(cxs, Wm - side / 2)
        cys = np.arange(side / 2, Hm - side / 2 + stride, stride); cys = np.minimum(cys, Hm - side / 2)
        tiles = []
        for cy in np.unique(cys):
            for cx in np.unique(cxs):
                tpx, tpy = cx / G, cy / G                              # tile centre, map px
                img = render(MB, G, tpx, tpy, side, side, a.gsd, 0.0)
                tiles.append((tpx, tpy, mt._feats(img), img.shape[0]))
        tt = time.perf_counter()
        for i, (px, py) in enumerate(pts):
            q = render(MA, G, px, py, w, h, a.gsd, thetas[i]); fq = mt._feats(q)
            Hq, Wq = q.shape[:2]; cands = []
            for tpx, tpy, ft, S in tiles:
                with torch.inference_mode():
                    m = mt.lg({"image0": fq, "image1": ft})["matches"][0].cpu().numpy()
                if len(m) < 4:
                    continue
                p1 = fq["keypoints"][0].cpu().numpy()[m[:, 0]]; p2 = ft["keypoints"][0].cpu().numpy()[m[:, 1]]
                A, msk = cv2.estimateAffinePartial2D(np.float32(p1), np.float32(p2), method=cv2.RANSAC, ransacReprojThreshold=4.0)
                if A is None:
                    continue
                s = math.hypot(A[0, 0], A[1, 0]); inl = int(msk.sum())
                if not (0.8 < s < 1.25):
                    continue
                z = A @ np.array([(Wq - 1) / 2.0, (Hq - 1) / 2.0, 1.0])
                ex, ny = (z[0] - (S - 1) / 2.0) * a.gsd, -(z[1] - (S - 1) / 2.0) * a.gsd   # m from tile centre
                cands.append((inl, tpx * G + ex, -tpy * G + ny, len(m), s))
            r = dict(point=i, width_m=w, depth_m=h, heading_err_deg=round(math.degrees(thetas[i]), 2), tiles=len(tiles),
                     best_inliers=0, second_inliers=0, best_matches=0, err_m=np.nan, outcome="ret")
            if cands:
                cands.sort(key=lambda c: -c[0]); b = cands[0]
                sec = [c for c in cands[1:] if math.hypot(c[1] - b[1], c[2] - b[2]) > a.distinct_m]
                err = math.hypot(b[1] - px * G, b[2] + py * G)
                r.update(best_inliers=b[0], second_inliers=sec[0][0] if sec else 0, best_matches=b[3],
                         scale=round(b[4], 3), err_m=round(err, 2))
                if b[0] >= a.min_inliers:
                    r["outcome"] = "dogru" if err < a.ok_m else ("yakin" if err < a.far_m else "yanlis")
            rows.append(r)
        d = pd.DataFrame([x for x in rows if x["width_m"] == w])
        print(f"w={w:.0f} m, {len(tiles)} karo: dogru {(d.outcome == 'dogru').sum()}/{len(d)}, yanlis {(d.outcome == 'yanlis').sum()}, "
              f"sorgu basina {(time.perf_counter() - tt) / len(d):.1f} s, toplam {time.perf_counter() - t0:.0f} s", flush=True)
    df = pd.DataFrame(rows); df.to_csv(a.out, index=False)
    summ = (df.groupby("width_m").agg(sorgu=("point", "size"), karo=("tiles", "first"),
                                      dogru=("outcome", lambda s: int((s == "dogru").sum())),
                                      yakin=("outcome", lambda s: int((s == "yakin").sum())),
                                      yanlis=("outcome", lambda s: int((s == "yanlis").sum())),
                                      ret=("outcome", lambda s: int((s == "ret").sum())),
                                      medyan_en_iyi_inlier=("best_inliers", "median"),
                                      medyan_ikinci_inlier=("second_inliers", "median")).reset_index())
    summ.to_csv(a.out.replace(".csv", "_ozet.csv"), index=False)
    cfg = dict(vars(a)); cfg["map_a"] = os.path.basename(a.map_a); cfg["map_b"] = os.path.basename(a.map_b)
    json.dump(cfg, open(a.out.replace(".csv", "_ayar.json"), "w"), indent=1)
    print(summ.to_string(index=False))


if __name__ == "__main__":
    main()
