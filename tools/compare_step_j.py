"""Validate matched frames and summarize the four Step J Esri runs."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "results" / "step_j"


def compare():
    rows = []
    labels = None
    for interval in (3, 5, 7, 10):
        path = ROOT / f"n{interval}"
        summary = pd.read_csv(path / "final_summary.csv").iloc[0]
        df = pd.read_csv(path / "final_metrics.csv")
        assert df.frame.tolist() == list(range(599))
        gt = df[["frame", "gt_lat", "gt_lon", "gt_heading_deg"]]
        if labels is None:
            labels = gt
        pd.testing.assert_frame_equal(gt, labels)
        mode = df.sparse_kf_mode
        error = df.sparse_kf_err_m
        assert mode.isin(["MAP", "VO", "LOST"]).all()
        assert error.notna().equals(mode != "LOST")
        vo = mode.eq("VO")
        rows.append(dict(interval=interval, fps=summary.FPS, gap_to_15=15-summary.FPS,
                         map_frames=mode.eq("MAP").sum(), vo_frames=vo.sum(),
                         lost_frames=mode.eq("LOST").sum(),
                         longest_vo=vo.groupby(vo.ne(vo.shift()).cumsum()).sum().max(),
                         lg_frames=df.sparse_kf_lg_calls.gt(0).sum(),
                         comparisons=df.sparse_kf_lg_calls.sum(), mae_m=error.mean(),
                         rmse_m=error.pow(2).mean()**.5, p95_m=error.quantile(.95),
                         max_m=error.max(), max_frame=error.idxmax(), over_5m=error.gt(5).sum(),
                         heading_mae_deg=df.sparse_kf_heading_err_deg.abs().mean()))
    return pd.DataFrame(rows).round(4)


if __name__ == "__main__":
    table = compare()
    print(table.to_string(index=False))
    table.to_csv(ROOT / "comparison.csv", index=False)
