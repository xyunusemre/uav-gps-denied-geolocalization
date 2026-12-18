"""Audit measured frame time, stage attribution and accuracy for each paired route."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "results" / "step_n"


def compare():
    rows, stages = [], []
    for route, n in [("esri", 599), ("sapanca", 448)]:
        old = pd.read_csv(ROOT.parent / "step_m" / route / "final_metrics.csv")
        for mode in ("baseline", "cuda", "orb", "split"):
            path = ROOT / mode / route
            d = pd.read_csv(path / "final_metrics.csv")
            ms = pd.read_csv(path / "auto_ms.csv", index_col=0)
            fps = pd.read_csv(path / "final_summary.csv").iloc[0].FPS
            assert list(ms.index) == list(d.frame) == list(range(n))
            pd.testing.assert_frame_equal(d.filter(regex="^gt_"), old.filter(regex="^gt_"))
            assert abs(fps - 1000/ms.total.mean()) < .1
            err = d.auto_kf_err_m
            assert err.notna().equals(d.auto_kf_mode.ne("LOST"))
            rows.append(dict(route=route, mode=mode, fps=fps, frames=n, mae=err.mean(),
                             rmse=err.pow(2).mean()**.5, p95_m=err.quantile(.95),
                             max_m=err.max(), over_5m=err.gt(5).sum(),
                             locked=d.auto_kf_mode.eq("MAP").sum(), lost=err.isna().sum(),
                             heading_mae=d.auto_kf_heading_err_deg.abs().mean(),
                             p95_ms=ms.total.quantile(.95), over_budget=ms.total.gt(1000/15).sum(),
                             identical_to_m=d.equals(old)))
            stages.append(dict(route=route, mode=mode, **ms.mean().to_dict()))
    return pd.DataFrame(rows).round(4), pd.DataFrame(stages).round(3)


if __name__ == "__main__":
    for name, data in zip(("comparison", "stages_ms"), compare()):
        print(data.to_string(index=False))
        data.to_csv(ROOT / (name + ".csv"), index=False)
