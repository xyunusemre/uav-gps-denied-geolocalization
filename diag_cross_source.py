"""Tani testi (GT yalnizca pencereyi yerlestirmek icin kullanilir; konum bulma iddiasi YOKTUR):
Ayni UE5 karelerini Google ve Esri haritalarinda, gercek konum cevresindeki +-300 px pencerede eslestirir.
Iyi eslesme ve inlier sayilari, sorunun kodda mi yoksa goruntu farkinda mi oldugunu gosterir."""
import argparse
import glob
import math
import os
import sys

import cv2
import numpy as np
import pandas as pd
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
_kampus_dir = os.path.join(HERE, "datasets", "kampus")
_ap = argparse.ArgumentParser(description="Kaynaklar arasi (Google / Esri) eslesme tani testi")
_ap.add_argument("--data", default=_kampus_dir if os.path.isdir(_kampus_dir) else HERE,
                 help="Kampus veri klasoru (frames/, ground_truth.csv, sakarya_kampus_ref.tif)")
_ap.add_argument("--esri-map", default=os.path.join(HERE, "maps_alt", "kampus_esri_utm35n.tif"),
                 help="make_esri_utm_map.py ile uretilen Esri haritasi")
ARGS, _ = _ap.parse_known_args()
DATA = os.path.abspath(ARGS.data)
A, F, K0 = 6378137.0, 1.0 / 298.257223563, 0.9996
E2 = F * (2.0 - F); EP2 = E2 / (1.0 - E2)


def ll_to_utm(lat, lon, zone=35):
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    la, lo = np.radians(lat), np.radians(lon)
    N = A / np.sqrt(1 - E2 * np.sin(la) ** 2); T = np.tan(la) ** 2; C = EP2 * np.cos(la) ** 2
    Av = np.cos(la) * (lo - lon0)
    M = A * ((1 - E2 / 4 - 3 * E2 ** 2 / 64 - 5 * E2 ** 3 / 256) * la - (3 * E2 / 8 + 3 * E2 ** 2 / 32 + 45 * E2 ** 3 / 1024) * np.sin(2 * la)
             + (15 * E2 ** 2 / 256 + 45 * E2 ** 3 / 1024) * np.sin(4 * la) - (35 * E2 ** 3 / 3072) * np.sin(6 * la))
    ux = K0 * N * (Av + (1 - T + C) * Av ** 3 / 6 + (5 - 18 * T + T ** 2 + 72 * C - 58 * EP2) * Av ** 5 / 120) + 500000
    uy = K0 * (M + N * np.tan(la) * (Av ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * Av ** 4 / 24
                                     + (61 - 58 * T + T ** 2 + 600 * C - 330 * EP2) * Av ** 6 / 720))
    return ux, uy


def load_map(path):
    im = Image.open(path); t = im.tag_v2
    sc, tp = t[33550], t[33922]
    g = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2GRAY)
    return g, (tp[3], sc[0], tp[4], sc[1])


def to_px(lat, lon, tr):
    ux, uy = ll_to_utm(lat, lon)
    return (ux - tr[0]) / tr[1] - 0.5, (tr[2] - uy) / tr[3] - 0.5


gt = pd.read_csv(os.path.join(DATA, "ground_truth.csv")).sort_values("frame").reset_index(drop=True)
frames = sorted(glob.glob(os.path.join(DATA, "frames", "*.png")))
maps = {"Google": load_map(os.path.join(DATA, "sakarya_kampus_ref.tif")),
        "Esri": load_map(os.path.abspath(ARGS.esri_map))}
sift = cv2.SIFT_create(nfeatures=1500); sift_map = cv2.SIFT_create(nfeatures=4000)
bf = cv2.BFMatcher(cv2.NORM_L2)
rows = []
for fi in (0, 100, 300, 450, 550):
    fr = cv2.cvtColor(cv2.imread(frames[fi]), cv2.COLOR_BGR2GRAY)
    mask = np.full(fr.shape, 255, np.uint8); mask[650:, :] = 0
    kf, df = sift.detectAndCompute(fr, mask)
    for name, (mg, tr) in maps.items():
        cx, cy = to_px(gt.lat[fi], gt.lon[fi], tr)
        x0, y0 = int(max(0, cx - 300)), int(max(0, cy - 300))
        win = mg[y0:int(cy + 300), x0:int(cx + 300)]
        km, dm = sift_map.detectAndCompute(win, None)
        good = [m for m, n in bf.knnMatch(df, dm, k=2) if m.distance < 0.75 * n.distance]
        inl, err = 0, float("nan")
        if len(good) >= 8:
            pu = np.float32([kf[m.queryIdx].pt for m in good]); ps = np.float32([km[m.trainIdx].pt for m in good]) + [x0, y0]
            H, msk = cv2.findHomography(pu, ps, cv2.USAC_MAGSAC, 5.0)
            if H is not None:
                inl = int(msk.sum())
                c = cv2.perspectiveTransform(np.float32([[[640, 360]]]), H)[0, 0]
                err = float(np.hypot(c[0] - cx, c[1] - cy) * tr[1])
        rows.append(dict(kare=fi, harita=name, iyi_eslesme=len(good), inlier=inl, merkez_hatasi_m=round(err, 2)))
print(pd.DataFrame(rows).to_string(index=False))
