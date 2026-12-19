"""Step O: horizontal FOV of DJI 0021 from the basketball-court markings (no GNSS).

The red centre-circle fill and the red key (paint) are segmented in HSV. With FIBA dimensions
(circle 3.6 m to the outside of a 5 cm line -> red fill 3.5 m; key 4.9 m x 5.8 m to the outside
of the lines -> red fill about 4.8 m x 5.75 m) their size in pixels gives the ground sample
distance; with the camera height above the court (barometric height + take-off offset from
step_o_scale.py) it gives the horizontal FOV. The court being FIBA-sized is an assumption.
"""
import argparse, glob, json, math, os
import cv2, numpy as np, pandas as pd


def red_blobs(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (0, 70, 80), (12, 255, 255)) | cv2.inRange(hsv, (165, 70, 80), (180, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        A = cv2.contourArea(c)
        if A < 3000:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if x <= 2 or y <= 2 or x + w >= bgr.shape[1] - 2 or y + h >= bgr.shape[0] - 2:
            continue                        # cut by the frame border
        hull = cv2.convexHull(c); circ = 4 * math.pi * A / cv2.arcLength(hull, True) ** 2
        out.append((circ, c, A))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("--offset-m", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    frames = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    baro = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["baro_alt_m"].to_numpy()
    rows = []
    for i in range(0, len(frames), 5):
        im = cv2.imread(frames[i]); W = im.shape[1]
        agl = baro[i] + a.offset_m
        for circ, c, A in red_blobs(im):
            if circ > 0.85:                                   # centre circle
                (_, _), (d1, d2), _ = cv2.fitEllipse(c)
                gsd = 3.5 / (0.5 * (d1 + d2)); kind = "daire"
                px = 0.5 * (d1 + d2)
            else:                                             # key: rectangle
                (_, _), (w, h), _ = cv2.minAreaRect(c)
                s, l = sorted((w, h))
                if not 1.05 < l / s < 1.35:
                    continue
                gsd = 0.5 * (4.8 / s + 5.75 / l); kind = "boyali_alan"; px = s
            hfov = math.degrees(2 * math.atan(gsd * W / (2 * agl)))
            rows.append(dict(frame=i, isaret=kind, piksel=round(px, 1), baro_m=baro[i], agl_m=round(agl, 2),
                             gsd_m_px=round(gsd, 5), hfov_deg=round(hfov, 2)))
    df = pd.DataFrame(rows); df.to_csv(a.out + "_frames.csv", index=False)
    res = {k: dict(n=int(len(g)), hfov_median=round(float(g.hfov_deg.median()), 2),
                   hfov_iqr=[round(float(g.hfov_deg.quantile(.25)), 2), round(float(g.hfov_deg.quantile(.75)), 2)])
           for k, g in df.groupby("isaret")}
    res["tumu_medyan"] = round(float(df.hfov_deg.median()), 2)
    json.dump(res, open(a.out + ".json", "w"), indent=1)
    print(df.to_string()); print(res)


if __name__ == "__main__":
    main()
