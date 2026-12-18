"""Rebuild the panel's local 0021 dataset from the extracted DJI files."""
import csv
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def prepare(source, target):
    gt = rows(source / "ground_truth.csv")
    telemetry = {r["src_frame"]: r for r in rows(source / "telemetry_all.csv")}
    if len(gt) != 116 or len(list((source / "frames").glob("*.png"))) != len(gt):
        raise ValueError("0021 için 116 kare bekleniyor.")
    meta = json.loads((source / "meta.json").read_text(encoding="utf-8-sig"))
    meta["pipeline"] = dict(mask_bottom_y=None, hfov_deg=meta["hfov_deg_assumed"],
                            sensors="sensors.csv")
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.exists():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as temp:
        dest = Path(temp) / "dataset"
        dest.mkdir()
        with (dest / "sensors.csv").open("w", newline="", encoding="utf8") as f:
            writer = csv.writer(f)
            writer.writerow(["frame", "t_s", "baro_alt_m", "gimbal_pitch_deg"])
            for i, row in enumerate(gt):
                t = telemetry[row["src_frame"]]
                if (int(row["src_frame"]) != 5*i or float(row["height_m"]) != float(t["rel_alt_m"])
                        or float(row["heading_deg"]) != 69.2):
                    raise ValueError(f"0021 telemetrisi uyuşmuyor, kare {i}")
                writer.writerow([i, t["t_s"], t["rel_alt_m"], t["gimbal_pitch_deg"]])
        shutil.copytree(source / "frames", dest / "frames")
        shutil.copy(source / "ground_truth.csv", dest)
        (dest / "meta.json").write_text(json.dumps(meta), encoding="utf8")
        shutil.copytree(dest, target)


if __name__ == "__main__":
    prepare(ROOT.parent / "uni-drone-analiz/datasets/real_basket_0021",
            ROOT / "lg_scratch/dji0021")
