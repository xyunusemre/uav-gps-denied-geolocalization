"""Step S, post-analysis: step back from the footprint to the aircraft with the median rotation/scale of the
selected frames instead of each frame's own match (GNSS-free; GNSS only scores).

Reads the local position file written by step_s_real_blind.py (<out>_konum.csv, kept out of Git) next to its
per-frame table, recomputes the canvas offset footprint centre -> aircraft for each frame, and prints the error
with per-frame and with median geometry, for the accepted frames and for the track-consistent frames.

    python tools/step_s_median_geometry.py lg_scratch/real/dji0022_ipm ../uav_final/uav_final/sakarya_kampus_ref.tif \
        lg_scratch/step_s/real/dji0022_ipm_google_konum.csv
"""
import json, math, os, sys
import cv2, numpy as np, pandas as pd
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.real_inventory import ll_to_utm


def main(ds, mapf, konum):
    tp = Image.open(mapf).tag_v2[33922]
    g = json.load(open(os.path.join(ds, "meta.json")))["canvas"]["gsd_m"]
    gt = pd.read_csv(os.path.join(ds, "ground_truth.csv"))
    yaw = pd.read_csv(os.path.join(ds, "sensors.csv"))["gimbal_yaw_deg"].to_numpy()
    vm = cv2.imread(os.path.join(ds, "valid_mask.png"), cv2.IMREAD_GRAYSCALE); side = vm.shape[0]; cc = ((side - 1) / 2.0,) * 2
    ux, uy = ll_to_utm(gt.lat.to_numpy(), gt.lon.to_numpy()); ge, gn = ux - tp[3], uy - tp[4]
    d = pd.read_csv(konum).merge(pd.read_csv(konum.replace("_konum.csv", ".csv"))[["frame", "scale", "rot_deg", "accepted", "iz_uyumlu"]], on="frame")
    off = {}
    for f in d.frame:
        R = cv2.getRotationMatrix2D(cc, -yaw[f], 1.0)
        mk = cv2.erode((cv2.warpAffine(vm, R, (side, side), flags=cv2.INTER_NEAREST) > 0).astype(np.uint8) * 255, np.ones((9, 9), np.uint8))
        ys, xs = np.where(mk > 0); off[f] = complex((xs.mean() - cc[0]) * g, (ys.mean() - cc[1]) * g)
    for sel, name in [(d.accepted, "kabul (>=15 inlier)"), (d.iz_uyumlu, "iz uyumlu (>=8 inlier)")]:
        s = d[sel.astype(bool)]
        if not len(s):
            print(name, ": kare yok"); continue
        o = np.array([off[f] for f in s.frame]); rk = s.scale.to_numpy() * np.exp(1j * np.radians(s.rot_deg.to_numpy()))
        fe = s.est_e.to_numpy() + (rk * o).real; fs = -s.est_n.to_numpy() + (rk * o).imag          # footprint centre
        rb = math.exp(np.median(np.log(s.scale))) * np.exp(1j * np.radians(np.median(s.rot_deg)))
        e_new = np.hypot(fe - (rb * o).real - ge[s.frame], -(fs - (rb * o).imag) - gn[s.frame])
        print(f"{name}: n={len(s)}, kare basina geometri ortanca {s.err_m.median():.1f} m (en fazla {s.err_m.max():.1f}); "
              f"ortanca geometri ({math.degrees(np.angle(rb)):.1f} deg, {abs(rb):.3f}) ortanca {np.median(e_new):.1f} m "
              f"(en fazla {e_new.max():.1f}); kaldirac ort. {np.mean(np.abs(o)):.0f} m")


if __name__ == "__main__":
    main(*sys.argv[1:4])
