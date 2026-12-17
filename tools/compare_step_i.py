"""Compare sequential Step I runs, including missing estimates and source counts."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1] / "results" / "step_i"


def compare():
    rows = []
    reference = None
    for run in ("lg", "hybrid", "sparse"):
        path = ROOT / (run + "_esri")
        prefix = run + "_kf_"
        df = pd.read_csv(path / "final_metrics.csv")
        labels = df[["frame", "gt_lat", "gt_lon", "gt_heading_deg"]]
        if reference is None:
            reference = labels
        pd.testing.assert_frame_equal(reference, labels)
        assert df.frame.tolist() == list(range(599))
        summary = pd.read_csv(path / "final_summary.csv").iloc[0]
        mode = df[prefix + "mode"]
        err = df[prefix + "err_m"]
        assert mode.isin(["MAP", "VO", "LOST"]).all()
        assert err.notna().equals(mode != "LOST")
        vo = mode.eq("VO")
        spans = vo.groupby(vo.ne(vo.shift()).cumsum()).sum()
        row = dict(run=run, frames=len(df), fps=summary.FPS, map_frames=mode.eq("MAP").sum(),
                   vo_frames=vo.sum(), lost_frames=mode.eq("LOST").sum(),
                   mae_m=err.mean(), rmse_m=(err.pow(2).mean())**.5, p95_m=err.quantile(.95),
                   max_m=err.max(), over_5m=err.gt(5).sum(), longest_vo=spans.max(),
                   heading_mae=df[prefix+"heading_err_deg"].abs().mean())
        if run != "lg":
            source = df[prefix+"source"]
            assert source.notna().equals(mode.eq("MAP"))
            row.update(orb_locks=source.eq("ORB").sum(), lg_locks=source.eq("LG").sum(),
                       orb_calls=df[prefix+"orb_calls"].sum(), lg_calls=df[prefix+"lg_calls"].sum(),
                       lg_frames=df[prefix+"lg_calls"].gt(0).sum())
        rows.append(row)
    return pd.DataFrame(rows).round(4)


if __name__ == "__main__":
    results = compare()
    print(results.to_string(index=False))
    results.to_csv(ROOT / "comparison.csv", index=False)
