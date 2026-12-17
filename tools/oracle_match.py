"""E9 oracle test: can a matcher register a frame to the map when the position is already known?

For each case (see cases.csv) the frame is scaled to the map resolution, rotated north-up with the
compass heading (a sensor that works without GNSS) and matched against a map crop centred on the
true position. The result says whether the matcher *can* register the pair at all, independent of
the search policy. Matchers: SIFT (OpenCV) and ALIKED + LightGlue (kornia, optional).

    python tools/oracle_match.py e9_test --matchers sift,aliked_lg --up 2

Input folder: cases.csv (tag, gt_px_in_crop_x/y, alt_m, hfov_deg, heading_deg, frame_w, map_gsd),
<tag>_frame.jpg, <tag>_map_<source>.png. Synthetic frames (tag starting with "syn") lose their
bottom logo band.
"""
import argparse
import glob
import os
import time

import cv2
import numpy as np
import pandas as pd


def rotate_keep(img, angle_deg):
    """Rotate counter-clockwise by angle_deg on an enlarged canvas; returns image and 2x3 matrix."""
    h, w = img.shape[:2]
    c = (w / 2.0, h / 2.0)
    R = cv2.getRotationMatrix2D(c, angle_deg, 1.0)
    cos, sin = abs(R[0, 0]), abs(R[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    R[0, 2] += nw / 2.0 - c[0]
    R[1, 2] += nh / 2.0 - c[1]
    return cv2.warpAffine(img, R, (nw, nh)), R


class SiftMatcher:
    name = 'sift'

    def __init__(self):
        self.det = cv2.SIFT_create(nfeatures=4000)
        self.bf = cv2.BFMatcher(cv2.NORM_L2)

    def match(self, a_bgr, b_bgr):
        ga, gb = cv2.cvtColor(a_bgr, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b_bgr, cv2.COLOR_BGR2GRAY)
        ka, da = self.det.detectAndCompute(ga, (ga > 0).astype(np.uint8) * 255)
        kb, db = self.det.detectAndCompute(gb, None)
        if da is None or db is None:
            return np.zeros((0, 2)), np.zeros((0, 2))
        good = [m for m, n in self.bf.knnMatch(da, db, k=2) if m.distance < 0.8 * n.distance]
        return (np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 2),
                np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 2))


class AlikedLightGlue:
    name = 'aliked_lg'

    def __init__(self, max_kp=2048):
        import torch
        import kornia.feature as KF
        self.torch = torch
        self.dev = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.ext = KF.ALIKED.from_pretrained('aliked-n16', max_num_keypoints=max_kp).eval().to(self.dev)
        self.lg = KF.LightGlue('aliked').eval().to(self.dev)

    def _feats(self, bgr):
        t = self.torch.from_numpy(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float()[None] / 255.0
        with self.torch.inference_mode():
            f = self.ext(t.to(self.dev))[0]
        return {'keypoints': f.keypoints[None], 'descriptors': f.descriptors[None],
                'image_size': self.torch.tensor([[bgr.shape[1], bgr.shape[0]]], device=self.dev)}

    def match(self, a_bgr, b_bgr):
        fa, fb = self._feats(a_bgr), self._feats(b_bgr)
        with self.torch.inference_mode():
            out = self.lg({'image0': fa, 'image1': fb})
        m = out['matches'][0].cpu().numpy()
        if len(m) == 0:
            return np.zeros((0, 2)), np.zeros((0, 2))
        ka = fa['keypoints'][0].cpu().numpy()
        kb = fb['keypoints'][0].cpu().numpy()
        # drop keypoints on the black border created by the rotation
        pa, pb = ka[m[:, 0]], kb[m[:, 1]]
        return pa, pb


def run(folder, matchers, up, sign, logo_y=650):
    cases = pd.read_csv(os.path.join(folder, 'cases.csv'))
    rows = []
    for _, c in cases.iterrows():
        frame = cv2.imread(os.path.join(folder, f'{c.tag}_frame.jpg'))
        full_h = frame.shape[0]
        if c.tag.startswith('syn'):
            frame = frame[:logo_y]
        gsd = 2.0 * c.alt_m * np.tan(np.radians(c.hfov_deg) / 2.0) / c.frame_w
        s = gsd / (c.map_gsd / up)
        small = cv2.resize(frame, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        rot, R = rotate_keep(small, sign * c.heading_deg)
        centre = R @ np.array([small.shape[1] / 2.0, full_h * s / 2.0, 1.0])   # optical centre of the full frame
        for mp in sorted(glob.glob(os.path.join(folder, f'{c.tag}_map_*.png'))):
            src = mp.rsplit('_map_', 1)[1][:-4]
            crop = cv2.imread(mp)
            crop_u = cv2.resize(crop, None, fx=up, fy=up, interpolation=cv2.INTER_CUBIC) if up != 1 else crop
            for M in matchers:
                t0 = time.perf_counter()
                pa, pb = M.match(rot, crop_u)
                dt = time.perf_counter() - t0
                inl, err, rot_deg = 0, np.nan, np.nan
                if len(pa) >= 8:
                    H, mask = cv2.findHomography(pa, pb, cv2.USAC_MAGSAC, 3.0 * up)
                    if H is not None and mask is not None:
                        inl = int(mask.sum())
                        rot_deg = round(float(np.degrees(np.arctan2(H[1, 0], H[0, 0]))), 1)
                        p = cv2.perspectiveTransform(centre[None, None, :].astype(np.float32), H)[0, 0] / up
                        err = float(np.hypot(p[0] - c.gt_px_in_crop_x, p[1] - c.gt_px_in_crop_y) * c.map_gsd)
                rows.append(dict(case=c.tag, map=src, matcher=M.name, matches=len(pa), inliers=inl,
                                 err_m=round(err, 1) if np.isfinite(err) else np.nan,
                                 rot_deg=rot_deg,
                                 registered=bool(inl >= 15 and np.isfinite(err) and err < 10.0),
                                 seconds=round(dt, 2)))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--matchers', default='sift,aliked_lg')
    ap.add_argument('--up', type=float, default=2.0, help='map upsampling (frame is scaled to the same GSD)')
    ap.add_argument('--sign', type=float, default=-1.0, help='rotation sign that makes the frame north-up')
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    ms = []
    for n in a.matchers.split(','):
        ms.append(SiftMatcher() if n == 'sift' else AlikedLightGlue())
    df = run(a.folder, ms, a.up, a.sign)
    pd.set_option('display.width', 200)
    print(df.to_string(index=False))
    if a.out:
        df.to_csv(a.out, index=False)
