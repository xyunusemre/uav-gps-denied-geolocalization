"""Step O: time offset between the barometric height and the video of DJI 0021 (no GNSS).

The image scale of frame k relative to frame 0 (SIFT + MAGSAC homography, as in step_o_scale.py)
is compared with (h(t_k + tau) + d) / (h(t_0 + tau) + d), where h is the 25 Hz barometric height
of the telemetry track and tau a time shift. tau and d are fitted by grid search / least squares.
"""
import argparse, glob, json, os
import cv2, numpy as np, pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("--telemetry", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=2)
    a = ap.parse_args()
    frames = sorted(glob.glob(os.path.join(a.dataset, "frames", "*.png")))
    gt = pd.read_csv(os.path.join(a.dataset, "ground_truth.csv"))
    tel = pd.read_csv(a.telemetry)
    t_all, h_all = tel.t_s.to_numpy(), tel.rel_alt_m.to_numpy()
    sift = cv2.SIFT_create(3000); bf = cv2.BFMatcher(cv2.NORM_L2)
    g0 = cv2.resize(cv2.imread(frames[0], cv2.IMREAD_GRAYSCALE), None, fx=0.5, fy=0.5)
    k0, d0 = sift.detectAndCompute(g0, None)
    ks, ss = [], []
    for k in range(a.step, len(frames), a.step):
        g = cv2.resize(cv2.imread(frames[k], cv2.IMREAD_GRAYSCALE), None, fx=0.5, fy=0.5)
        kk, dk = sift.detectAndCompute(g, None)
        m = [p for p, q in bf.knnMatch(dk, d0, k=2) if p.distance < 0.75 * q.distance]
        if len(m) < 30:
            continue
        H, inl = cv2.findHomography(np.float32([kk[p.queryIdx].pt for p in m]), np.float32([k0[p.trainIdx].pt for p in m]),
                                    cv2.USAC_MAGSAC, 3.0)
        if H is None or inl.sum() < 50:
            continue
        ks.append(k); ss.append(float(np.sqrt(abs(np.linalg.det(H[:2, :2])))))
    ks, ss = np.array(ks), np.array(ss)
    tk = gt.t_s.to_numpy()[ks]; t0 = gt.t_s[0]
    best = None
    for tau in np.arange(-1.0, 1.0001, 0.04):
        hk = np.interp(tk + tau, t_all, h_all); h0 = np.interp(t0 + tau, t_all, h_all)
        A = ss - 1; b = hk - ss * h0
        d = float(A @ b / (A @ A))
        res = float(np.sqrt(np.mean(((hk + d) / (h0 + d) - ss) ** 2)))
        if best is None or res < best[2]:
            best = (round(float(tau), 2), round(d, 2), res)
    zero = None
    hk = np.interp(tk, t_all, h_all); h0 = np.interp(t0, t_all, h_all); A = ss - 1; b = hk - ss * h0
    d0_ = float(A @ b / (A @ A)); zero = float(np.sqrt(np.mean(((hk + d0_) / (h0 + d0_) - ss) ** 2)))
    out = dict(frames_used=int(len(ks)), best_shift_s=best[0], takeoff_above_ground_m=best[1],
               rms_at_best=round(best[2], 5), rms_at_zero_shift=round(zero, 5),
               note="positive shift: the barometer value for a frame is read tau seconds later")
    json.dump(out, open(a.out, "w"), indent=1); print(out)


if __name__ == "__main__":
    main()
