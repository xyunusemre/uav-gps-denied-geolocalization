"""Step O: GNSS-free check of camera scale on DJI 0021 (camera intrinsics and altitude reference).

Frame k is registered to frame 0 of the same hover/climb sequence with SIFT + RANSAC. The scale
of that homography equals (h_k + d) / (h_0 + d), where h is the barometric height above the
take-off point and d is the unknown height of the take-off point above the imaged ground.
d is fitted by least squares. Only images and the barometer are used, no GNSS.
"""
import argparse, glob, os, json
import cv2, numpy as np, pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=5)
    a = ap.parse_args()
    frames = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    h = pd.read_csv(os.path.join(a.dataset, "sensors.csv"))["baro_alt_m"].to_numpy()
    sift = cv2.SIFT_create(4000)
    g0 = cv2.imread(frames[0], cv2.IMREAD_GRAYSCALE)
    k0, d0 = sift.detectAndCompute(g0, None)
    bf = cv2.BFMatcher(cv2.NORM_L2)
    rows = []
    for k in range(a.step, len(frames), a.step):
        g = cv2.imread(frames[k], cv2.IMREAD_GRAYSCALE)
        kk, dk = sift.detectAndCompute(g, None)
        m = [p for p, q in bf.knnMatch(dk, d0, k=2) if p.distance < 0.75 * q.distance]
        if len(m) < 20:
            rows.append(dict(frame=k, baro_m=h[k], inliers=0, scale=np.nan)); continue
        src = np.float32([kk[p.queryIdx].pt for p in m]); dst = np.float32([k0[p.trainIdx].pt for p in m])
        H, inl = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 3.0)
        s = float(np.sqrt(abs(np.linalg.det(H[:2, :2])))) if H is not None else np.nan
        rows.append(dict(frame=k, baro_m=h[k], inliers=int(inl.sum()) if inl is not None else 0, scale=s))
    df = pd.DataFrame(rows)
    ok = df[(df.inliers >= 50) & df.scale.notna()]
    # scale_k = (h_k + d)/(h_0 + d)  ->  scale_k*(h_0+d) = h_k + d  ->  d*(scale_k-1) = h_k - scale_k*h_0
    A = (ok.scale - 1).to_numpy(); b = (ok.baro_m - ok.scale * h[0]).to_numpy()
    d = float(np.dot(A, b) / np.dot(A, A))
    pred = (ok.baro_m + d) / (h[0] + d)
    res = dict(frames_used=int(len(ok)), takeoff_above_ground_m=round(d, 2),
               rms_scale_residual=round(float(np.sqrt(np.mean((pred - ok.scale) ** 2))), 4),
               scale_0_to_last=round(float(ok.scale.iloc[-1]), 4) if len(ok) else None,
               baro_ratio_0_to_last=round(float(ok.baro_m.iloc[-1] / h[0]), 4) if len(ok) else None)
    df.to_csv(a.out + "_frames.csv", index=False)
    json.dump(res, open(a.out + ".json", "w"), indent=1)
    print(df.to_string()); print(res)


if __name__ == "__main__":
    main()
