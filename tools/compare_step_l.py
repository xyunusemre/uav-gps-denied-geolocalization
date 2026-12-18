"""Validate the Sapanca sequences and summarize per-frame errors."""
from pathlib import Path
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
ROOT = BASE / "results" / "step_l"


def compare():
    labels = pd.read_csv(BASE / "datasets/coastal_agri/ground_truth.csv").iloc[:448]
    rows = []
    for name in ["adaptive", "n3", "n7", "orb"]:
        path = ROOT / name
        data = pd.read_csv(path / "final_metrics.csv")
        fps = pd.read_csv(path / "final_summary.csv").iloc[0].FPS
        prefix = {"adaptive": "adaptive_kf_", "orb": "orb_kf_"}.get(name, "sparse_kf_")
        d = data.rename(columns=lambda c: c.removeprefix(prefix))
        assert d.frame.tolist() == labels.frame.tolist() == list(range(448))
        for key in ["lat", "lon", "heading_deg"]:
            assert (d["gt_" + key] - labels[key]).abs().max() < 1e-6
        assert d.err_m.notna().equals(d["mode"].ne("LOST"))
        vo = d["mode"].eq("VO")
        runs = vo.groupby(vo.ne(vo.shift()).cumsum()).sum()
        rows.append(dict(run=name, fps=fps, frames=len(d), map_frames=d["mode"].eq("MAP").sum(),
                         vo_frames=vo.sum(), lost_frames=d.err_m.isna().sum(),
                         longest_vo=runs.max(), lg_calls=d.lg_calls.sum() if "lg_calls" in d else 0,
                         mae_m=d.err_m.mean(), rmse_m=d.err_m.pow(2).mean()**.5,
                         p95_m=d.err_m.quantile(.95), max_m=d.err_m.max(),
                         worst_frame=d.err_m.idxmax(), over_5m=d.err_m.gt(5).sum(),
                         heading_deg=d.heading_err_deg.abs().mean()))
    return pd.DataFrame(rows).round(4)


if __name__ == "__main__":
    results = compare()
    print(results.to_string(index=False))
    results.to_csv(ROOT / "comparison.csv", index=False)
