"""Step Q positive control: rebuild a ground-plane dataset with canvases rendered from a map.

Each frame of an existing dataset (dji_oblique_to_dataset.py output) is replaced by the map imagery that a
perfect camera would see: same canvas size and GSD, centred on the GNSS position, heading-up with the
gimbal yaw, and cut to the same valid-area mask. Running step_q_outage.py on the result tells whether the
relock code itself can lock on (same map) and whether the matcher survives a change of imagery source
(other map). GNSS is used here on purpose: this is a test of the method, not a localisation result.

    python tools/step_q_map_canvas.py lg_scratch/real/dji0022_ipm maps_alt/kampus_esri_utm35n.tif \
        lg_scratch/step_q/pozitif/dji0022_ipm_harita
"""
import argparse, json, os, shutil, sys
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.real_inventory import ll_to_utm


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset"); ap.add_argument("map"); ap.add_argument("out")
    a = ap.parse_args()
    im = Image.open(a.map); G = im.tag_v2[33550][0]; tp = im.tag_v2[33922]
    M = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    os.makedirs(os.path.join(a.out, "frames"), exist_ok=True)
    for f in ["meta.json", "ground_truth.csv", "sensors.csv", "valid_mask.png"]:
        shutil.copy(os.path.join(a.dataset, f), a.out)
    meta = json.load(open(os.path.join(a.dataset, "meta.json")))
    g, side = meta["canvas"]["gsd_m"], meta["canvas"]["side_px"]; cc = (side - 1) / 2.0
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    yaw = np.radians(pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["gimbal_yaw_deg"].to_numpy())
    ux, uy = ll_to_utm(gt.lat.to_numpy(), gt.lon.to_numpy())
    gx, gy = (ux - tp[3]) / G, (tp[4] - uy) / G
    vm = cv2.imread(os.path.join(a.dataset, "valid_mask.png"), cv2.IMREAD_GRAYSCALE)
    u, v = np.meshgrid(np.arange(side, dtype=np.float32), np.arange(side, dtype=np.float32))
    right, fwd = (u - cc) * g, -(v - cc) * g          # canvas: x right, y down, up = camera heading
    for k in range(len(gt)):
        E = right * np.cos(yaw[k]) + fwd * np.sin(yaw[k])
        N = -right * np.sin(yaw[k]) + fwd * np.cos(yaw[k])
        c = cv2.remap(M, (gx[k] + E / G).astype(np.float32), (gy[k] - N / G).astype(np.float32), cv2.INTER_LINEAR)
        c[vm == 0] = 0
        cv2.imwrite(os.path.join(a.out, "frames", f"{k:05d}.png"), c, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    print(a.out, len(gt), "frames")


if __name__ == "__main__":
    main()
