"""Audit Step M outputs against matching reference rows and count accepted fixes."""
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE / "results" / "step_m"


def compare():
    rows = []
    for folder, tag in [("esri", "auto"), ("esri_lg", "adaptive"),
                        ("sapanca", "auto"), ("sapanca_orb", "orb")]:
        route = folder.split("_")[0]
        ds, n = ("kampus", 599) if route == "esri" else ("coastal_agri", 448)
        gt = pd.read_csv(BASE / "datasets" / ds / "ground_truth.csv").iloc[:n]
        path = ROOT / folder
        df = pd.read_csv(path / "final_metrics.csv")
        d = df.rename(columns=lambda k: k.removeprefix(tag + "_kf_"))
        assert d.frame.tolist() == gt.frame.tolist() == list(range(n))
        for key in ["lat", "lon", "heading_deg"]:
            assert (d["gt_" + key] - gt[key]).abs().max() < 1e-6
        fps = pd.read_csv(path / "final_summary.csv").iloc[0].FPS
        locked = d["mode"].eq("MAP")
        assert d.err_m.notna().equals(d["mode"].ne("LOST"))
        if tag == "auto":
            assert locked.equals(d.source.isin(["ORB", "LG"]))
            orb = d.source.eq("ORB").sum()
        else:
            orb = locked.sum() if tag == "orb" else 0
        rows.append(dict(route=route, method=tag, frames=n, fps=fps,
                         orb_locks=orb, lg_locks=locked.sum()-orb, map_pct=100*locked.mean(),
                         vo=d["mode"].eq("VO").sum(), lost=d.err_m.isna().sum(),
                         mae_m=d.err_m.mean(), rmse_m=d.err_m.pow(2).mean()**.5,
                         p95_m=d.err_m.quantile(.95), max_m=d.err_m.max(),
                         over_5m=d.err_m.gt(5).sum(), heading_mae_deg=d.heading_err_deg.abs().mean()))
    return pd.DataFrame(rows).round(4)


if __name__ == "__main__":
    table = compare()
    print(table.to_string(index=False))
    table.to_csv(ROOT / "comparison.csv", index=False)
