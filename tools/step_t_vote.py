"""Step T: temporal voting over blind-search candidates (no GNSS, no labels used in the decision).

Input: blind_results.csv from step_p_blind_search.py --topk K, run on each labelled frame and its neighbours
(queries_t.csv: column `ana` = labelled frame, `dt_s` = time offset). For each labelled frame, a candidate
place is supported by a neighbour if one of the neighbour's candidates lies within R0 + V*|dt| metres
(the drone moves between the frames). Rules, fixed before looking at the results:

  P  : the labelled frame's own best candidate (Step P protocol, >= 15 inliers)
  V1 : P, kept only if at least --min-support neighbours support it, otherwise rejected
  V2 : among the labelled frame's own K candidates, the one with most support (ties: more inliers),
       kept only if at least --min-support neighbours support it

The label (frame centre on the map) is read only to score.
"""
import argparse, json, math, os
import numpy as np, pandas as pd


def px_to_latlon(px, py, meta):
    n = 2.0 ** meta["zoom"]
    xt = meta["x_min"] + px / meta["tile_size"]; yt = meta["y_min"] + py / meta["tile_size"]
    return math.degrees(math.atan(math.sinh(math.pi * (1.0 - 2.0 * yt / n)))), xt / n * 360.0 - 180.0


def hav(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(h))


def klass(e):
    if e is None or not np.isfinite(e):
        return "ret"
    return "dogru" if e < 5 else ("yakin" if e < 15 else ("bolge" if e < 100 else "yanlis"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True); ap.add_argument("--queries", required=True)
    ap.add_argument("--meta", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--r0-m", type=float, default=25.0); ap.add_argument("--v-mps", type=float, default=15.0)
    ap.add_argument("--min-support", type=int, default=2)
    a = ap.parse_args()
    meta = json.load(open(a.meta, encoding="utf-8")); gsd = meta["gsd_m_per_px"]
    res = pd.read_csv(a.results).set_index("query_id"); q = pd.read_csv(a.queries)
    cand = {k: json.loads(v) if isinstance(v, str) else [] for k, v in res["candidates"].items()}
    rows = []
    for ana, g in q.groupby("ana", sort=False):
        own = cand.get(ana, []); r = res.loc[ana]
        lab = g[g.dt_s == 0].iloc[0]; glat, glon = float(lab.gt_lat), float(lab.gt_lon)
        neigh = [(row.query_id, row.dt_s) for row in g.itertuples() if row.dt_s != 0]

        def err(c):
            lat, lon = px_to_latlon(c[0], c[1], meta)
            return hav(glat, glon, lat, lon)

        def support(c):
            s = 0
            for nid, dt in neigh:
                R = (a.r0_m + a.v_mps * abs(dt)) / gsd
                if any(math.hypot(c[0] - d[0], c[1] - d[1]) <= R for d in cand.get(nid, [])):
                    s += 1
            return s
        sup = [support(c) for c in own]
        p_err = err(own[0]) if own else np.nan
        v1 = p_err if own and sup[0] >= a.min_support else np.nan
        if own:
            j = max(range(len(own)), key=lambda i: (sup[i], own[i][2]))
            v2 = err(own[j]) if sup[j] >= a.min_support else np.nan
            v2_inl, v2_sup = own[j][2], sup[j]
        else:
            v2, v2_inl, v2_sup = np.nan, 0, 0
        rows.append(dict(query_id=ana, source=r.source, komsu=len(neigh),
                         komsu_bulunan=sum(1 for nid, _ in neigh if cand.get(nid)),
                         aday=len(own), p_inlier=own[0][2] if own else 0, p_destek=sup[0] if own else 0,
                         p_hata_m=round(p_err, 2), p_sinif=klass(p_err),
                         v1_hata_m=round(v1, 2), v1_sinif=klass(v1),
                         v2_inlier=v2_inl, v2_destek=v2_sup, v2_hata_m=round(v2, 2), v2_sinif=klass(v2)))
    df = pd.DataFrame(rows); df.to_csv(a.out, index=False)
    ks = ["dogru", "yakin", "bolge", "yanlis", "ret"]
    summ = pd.DataFrame([dict(kural=k, **{c: int((df[f"{k.lower()}_sinif"] == c).sum()) for c in ks}) for k in ["P", "V1", "V2"]])
    summ.to_csv(a.out.replace(".csv", "_ozet.csv"), index=False)
    print(summ.to_string(index=False))


if __name__ == "__main__":
    main()
