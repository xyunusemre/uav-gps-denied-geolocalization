"""Esri World Imagery kampus haritasini (Web Mercator karolari, UAV/UAV/maps) UE5 senaryosunun
referans haritasiyla AYNI piksel izgarasina (UTM 35N, 0.5 m/px) yeniden ornekler.
Amac: kamera goruntusu (Google 3D Tiles) ile haritanin farkli kaynaktan geldigi 'cross-source' testi."""
import argparse
import json
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
_kampus_dir = os.path.join(HERE, "datasets", "kampus")
_esri_default = os.path.join(HERE, "datasets", "esri_campus")
if not os.path.isdir(_esri_default):
    _esri_default = os.path.join(HERE, "..", "..", "UAV", "UAV", "maps")   # eski klasor yapisi
_ap = argparse.ArgumentParser(description="Esri World Imagery kampus haritasini referans izgaraya yeniden ornekler")
_ap.add_argument("--data", default=_kampus_dir if os.path.isdir(_kampus_dir) else HERE,
                 help="sakarya_kampus_ref.tif dosyasini iceren kampus veri klasoru")
_ap.add_argument("--esri-dir", default=_esri_default,
                 help="campus.png ve campus_meta.json dosyalarini iceren Esri klasoru")
ARGS, _ = _ap.parse_known_args()
REF_TIF = os.path.join(os.path.abspath(ARGS.data), "sakarya_kampus_ref.tif")   # hedef izgara (Google, UTM 35N)
ESRI_DIR = os.path.abspath(ARGS.esri_dir)                                      # Esri haritasi + meta
OUT_DIR = os.path.join(HERE, "maps_alt")
OUT_TIF = os.path.join(OUT_DIR, "kampus_esri_utm35n.tif")

# --- WGS84 / UTM 35N donusumu (pipeline ile ayni formuller) ---
A, F, K0 = 6378137.0, 1.0 / 298.257223563, 0.9996
E2 = F * (2.0 - F)
EP2 = E2 / (1.0 - E2)
E1 = (1.0 - math.sqrt(1.0 - E2)) / (1.0 + math.sqrt(1.0 - E2))


def utm_to_ll(ux, uy, zone=35):
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    x = ux - 500000.0
    M = uy / K0
    mu = M / (A * (1.0 - E2 / 4.0 - 3.0 * E2 ** 2 / 64.0 - 5.0 * E2 ** 3 / 256.0))
    phi1 = (mu + (3.0 * E1 / 2.0 - 27.0 * E1 ** 3 / 32.0) * np.sin(2.0 * mu)
            + (21.0 * E1 ** 2 / 16.0 - 55.0 * E1 ** 4 / 32.0) * np.sin(4.0 * mu)
            + (151.0 * E1 ** 3 / 96.0) * np.sin(6.0 * mu) + (1097.0 * E1 ** 4 / 512.0) * np.sin(8.0 * mu))
    N1 = A / np.sqrt(1.0 - E2 * np.sin(phi1) ** 2)
    T1 = np.tan(phi1) ** 2
    C1 = EP2 * np.cos(phi1) ** 2
    R1 = A * (1.0 - E2) / (1.0 - E2 * np.sin(phi1) ** 2) ** 1.5
    D = x / (N1 * K0)
    lat = phi1 - (N1 * np.tan(phi1) / R1) * (
        D ** 2 / 2.0 - (5.0 + 3.0 * T1 + 10.0 * C1 - 4.0 * C1 ** 2 - 9.0 * EP2) * D ** 4 / 24.0
        + (61.0 + 90.0 * T1 + 298.0 * C1 + 45.0 * T1 ** 2 - 252.0 * EP2 - 3.0 * C1 ** 2) * D ** 6 / 720.0)
    lon = lon0 + (D - (1.0 + 2.0 * T1 + C1) * D ** 3 / 6.0
                  + (5.0 - 2.0 * C1 + 28.0 * T1 - 3.0 * C1 ** 2 + 8.0 * EP2 + 24.0 * T1 ** 2) * D ** 5 / 120.0) / np.cos(phi1)
    return np.degrees(lat), np.degrees(lon)


def main():
    ref = Image.open(REF_TIF)
    tags = dict(ref.tag_v2)
    sc, tp = tags[33550], tags[33922]
    w, h = ref.size
    # hedef piksel merkezlerinin UTM koordinatlari
    xs = tp[3] + (np.arange(w) + 0.5) * sc[0]
    ys = tp[4] - (np.arange(h) + 0.5) * sc[1]
    UX, UY = np.meshgrid(xs, ys)
    lat, lon = utm_to_ll(UX, UY)

    meta = json.load(open(os.path.join(ESRI_DIR, "campus_meta.json")))
    z, ts = meta["zoom"], meta["tile_size"]
    n = 2.0 ** z
    xt = (lon + 180.0) / 360.0 * n
    yt = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2.0 * n
    map_x = ((xt - meta["x_min"]) * ts - 0.5).astype(np.float32)
    map_y = ((yt - meta["y_min"]) * ts - 0.5).astype(np.float32)

    esri = cv2.imread(os.path.join(ESRI_DIR, "campus.png"), cv2.IMREAD_COLOR)
    out = cv2.remap(esri, map_x, map_y, interpolation=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    inside = ((map_x >= 0) & (map_y >= 0) & (map_x < esri.shape[1] - 1) & (map_y < esri.shape[0] - 1))
    print(f"Hedef izgara {w}x{h} px, {sc[0]:.3f} m/px | Esri kapsami: %{100.0 * inside.mean():.1f}")

    os.makedirs(OUT_DIR, exist_ok=True)
    keep = {k: tags[k] for k in (33550, 33922, 34735, 34736, 34737) if k in tags}
    Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB)).save(OUT_TIF, tiffinfo=keep)
    cv2.imwrite(os.path.join(OUT_DIR, "kampus_esri_vs_google.jpg"),
                np.hstack([cv2.resize(cv2.cvtColor(np.array(ref.convert("RGB")), cv2.COLOR_RGB2BGR), (1200, 682)),
                           cv2.resize(out, (1200, 682))]))
    print("Yazildi:", OUT_TIF)


if __name__ == "__main__":
    sys.exit(main())
