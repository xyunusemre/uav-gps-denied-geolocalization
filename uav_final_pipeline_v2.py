import os
import glob
import time
import argparse
import cv2
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

try:
    import rasterio
    from rasterio.warp import transform as crs_transform
    HAS_RASTERIO = True
except ImportError:
    from PIL import Image
    HAS_RASTERIO = False

# --- ARGUMANLAR & MODULER VERI SETI SECIMI ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
parser = argparse.ArgumentParser(description="IHA Gorsel Konumlandirma ve 4-DoF VO + Kalman Fuzyon Pipeline (v2)")
parser.add_argument("--dataset", type=str, default=".",
                    help="Veri seti klasoru (orn. '.' veya 'kampus' veya 'datasets/coastal_agri')")
parser.add_argument("--blind", type=str, default="auto",
                    help="Yapay uydu korlugu araligi: 'auto' (kampus: 200-270, digerleri: yok), 'none' veya 'BAS-BIT'")
# --- v2 ekleri ---
parser.add_argument("--map", type=str, default="",
                    help="Referans GeoTIFF (bos: veri seti klasorundeki ilk .tif). Farkli kaynakli harita testi icin.")
parser.add_argument("--out", type=str, default="",
                    help="Cikti klasoru (bos: step_f_<senaryo>_results). Orijinal sonuclarin uzerine yazilmaz.")
parser.add_argument("--alt", type=float, default=None,
                    help="Ucus irtifasi (m) - barometre/altimetre on bilgisi; GT dosyasindan OKUNMAZ "
                         "(bos: meta.json 'alt_m', yoksa 250)")
parser.add_argument("--hfov", type=float, default=None,
                    help="Kameranin yatay gorus acisi (derece) (bos: meta.json 'hfov_deg', yoksa 37.497)")
parser.add_argument("--alt-source", type=str, default="const", choices=["const", "sensors"],
                    help="const: tek irtifa (--alt) | sensors: kare basina barometrik irtifa (sensors.csv, GT degil)")
parser.add_argument("--mask-bottom", type=int, default=None,
                    help="Bu satirdan asagisi maskelenir (filigran bandi). -1: maske yok. "
                         "(bos: meta.json 'mask_bottom_y', yoksa 650)")
parser.add_argument("--sift-scale", type=str, default="1.0",
                    help="SIFT icin kare olcegi: sayi (v2: 1.0) veya 'auto' (irtifa/HFOV'dan, ORB kuraliyla)")
parser.add_argument("--search", type=str, default="roi", choices=["roi", "tiles"],
                    help="roi: v2 sabit pencereler (+-300/+-600 px) + tum harita | "
                         "tiles: belirsizlige gore pencere -> komsu karolar -> karo oylamasiyla yeniden konumlama")
parser.add_argument("--tile-m", type=float, default=256.0, help="Karo kenari (m); adim yarisi (%%50 ortusme)")
parser.add_argument("--vmax", type=float, default=5.0,
                    help="IHA'nin kare basina azami yer degistirmesi (m/kare) - arama yaricapi icin")
parser.add_argument("--reloc-after", type=int, default=5,
                    help="tiles: bu kadar kare ust uste eslesme yoksa dogrudan yeniden konumlama")
parser.add_argument("--topk", type=int, default=5, help="tiles: yeniden konumlamada denenecek karo sayisi")
parser.add_argument("--kidnap", type=int, default=0,
                    help="E10: her N karede konum bilgisi silinir (0: kapali); yeniden kilitlenme suresi olculur")
parser.add_argument("--roi", type=str, default="on", choices=["on", "off"],
                    help="Onceki konuma gore dinamik ROI aramasi (off: her karede tum harita)")
parser.add_argument("--gate", type=str, default="v2", choices=["v2", "legacy"],
                    help="v2: tutarlilik kontrollu yeniden kilitlenme | legacy: v1 kurali (3 retten sonra kosulsuz kabul, >=35 inlier kapisiz)")
parser.add_argument("--runs", type=str, default="sift,orb,sift_kf,orb_kf",
                    help="Calistirilacak yapilandirmalar: sift, orb, sift_kf, orb_kf, lg, lg_kf, hybrid_kf, sparse_kf, adaptive_kf, auto_kf")
parser.add_argument("--hybrid-interval", type=int, default=3,
                    help="Minimum frames between learned retries during reliable VO tracking")
parser.add_argument("--lg-kp", type=int, default=1024, help="ALIKED keypoints per image")
parser.add_argument("--video", action="store_true", help="Demo videosu da uret (yavas)")
parser.add_argument("--limit", type=int, default=0, help="Yalnizca ilk N kareyi kullan (hizli deneme icin)")
parser.add_argument("--profile", action="store_true", help="Record frame stage timings in milliseconds")
parser.add_argument("--cuda-vision", choices=["off", "orb", "flow", "both", "split"], default="off",
                    help="CUDA Hamming matching and/or sparse LK for auto_kf")
parser.add_argument("--reuse-color", action="store_true", help="Reuse preloaded BGR frames in auto_kf")
args, _ = parser.parse_known_args()
RUNS = [r.strip() for r in args.runs.split(",") if r.strip()]

ds_arg = args.dataset.strip()
if ds_arg.lower() in (".", "kampus", "campus", "default"):
    # Depo yapisi: datasets/kampus/ ; eski klasor yapisi (veri betikle ayni klasorde) de desteklenir
    _kampus_dir = os.path.join(BASE_DIR, "datasets", "kampus")
    DATASET_DIR = _kampus_dir if os.path.isdir(_kampus_dir) else BASE_DIR
    SCENARIO_KEY = "kampus"
    SCENARIO_TITLE = "Sakarya Kampusu (Kentsel / Virajli Rota)"
else:
    cand = ds_arg if os.path.isabs(ds_arg) else os.path.join(BASE_DIR, ds_arg)
    if not os.path.isdir(cand) and os.path.isdir(os.path.join(BASE_DIR, "datasets", ds_arg)):
        cand = os.path.join(BASE_DIR, "datasets", ds_arg)
    DATASET_DIR = os.path.abspath(cand)
    SCENARIO_KEY = os.path.basename(os.path.normpath(DATASET_DIR)).lower()
    if "coastal" in SCENARIO_KEY:
        SCENARIO_TITLE = "Sapanca Kiyi + Sig Su + Tarim/Agaclik + Yol Gecisi (Dogal Korluk)"
    else:
        SCENARIO_TITLE = f"Senaryo: {SCENARIO_KEY}"

# --- AYARLAR ---
# Veri setine ozel ayarlar (istege bagli): <dataset>/meta.json -> "pipeline": {...}
# Ornek (gercek DJI verisi): {"pipeline": {"hfov_deg": 71.5, "alt_m": 70, "mask_bottom_y": null}}
META = {}
_meta_path = os.path.join(DATASET_DIR, "meta.json")
if os.path.exists(_meta_path):
    import json
    with open(_meta_path, encoding="utf-8") as _fh:
        META = json.load(_fh).get("pipeline", {}) or {}
if args.alt is None:
    args.alt = float(META.get("alt_m") or 250.0)
if args.hfov is None:
    args.hfov = float(META.get("hfov_deg") or 37.497)
if args.mask_bottom is None:
    args.mask_bottom = META["mask_bottom_y"] if "mask_bottom_y" in META else 650
if args.mask_bottom is not None and args.mask_bottom < 0:
    args.mask_bottom = None

tif_files = sorted(glob.glob(os.path.join(DATASET_DIR, "*.tif")))
if not tif_files and not args.map:
    raise FileNotFoundError(f"GeoTIFF (.tif) bulunamadi: {DATASET_DIR} (veri kurulumu icin data/README.md)")
GEOTIFF_PATH = os.path.abspath(args.map) if args.map else tif_files[0]
FRAMES_DIR   = os.path.join(DATASET_DIR, "frames") if os.path.isdir(os.path.join(DATASET_DIR, "frames")) else DATASET_DIR
GT_CSV       = os.path.join(DATASET_DIR, "ground_truth.csv")
OUT_DIR      = (os.path.join(BASE_DIR, args.out) if args.out and not os.path.isabs(args.out)
                else (args.out or os.path.join(BASE_DIR, f"step_f_{SCENARIO_KEY}_results")))
os.makedirs(OUT_DIR, exist_ok=True)
OUT_IMG      = os.path.join(OUT_DIR, "final_benchmark.png")
OUT_CSV      = os.path.join(OUT_DIR, "final_metrics.csv")
OUT_SUMMARY  = os.path.join(OUT_DIR, "final_summary.csv")
OUT_VIDEO    = os.path.join(OUT_DIR, "final_demo.mp4")
OUT_COMPARE  = os.path.join(OUT_DIR, "scenario_comparison_summary.csv")

MIN_INLIERS  = 15
if args.blind.lower() == "auto":
    if SCENARIO_KEY == "kampus":
        BLIND_RANGE = (200, 270)
    else:
        BLIND_RANGE = None  # coastal_agri vb. senaryolarda yapay korluk YOK (dogal gecisler test edilir)
elif args.blind.lower() in ("none", "off", "false", "0"):
    BLIND_RANGE = None
else:
    b0, b1 = [int(x) for x in args.blind.split("-")]
    BLIND_RANGE = (b0, b1)

VIDEO_FPS    = 30.0
HEADING_PROBE_PX = 200.0           # Heading kestirimi icin kare merkezinden yukari dogru prob mesafesi
LOGO_MASK_Y  = args.mask_bottom    # y >= 650 (Cesium/Google Maps filigran bandi) maskelenir; None: maske yok
GATE_GAMMA   = 25.0                # Mahalanobis gating esigi (d^2 <= 25 -> ~5-sigma)
MAX_CONSEC_GATES = 3               # legacy: ust uste 3 red -> 4. olcum kosulsuz kabul
# v2 yeniden kilitlenme (re-lock): kapidan gecemeyen olcumler ancak birbirleriyle TUTARLIYSA kabul edilir.
# Gercek kayma (VO drift) -> olcum ile tahmin arasindaki fark (offset) kareden kareye neredeyse sabit kalir;
# tekrarli binalara yapilan yanlis eslesmeler ise her seferinde farkli yere duser.
RELOCK_N         = 3               # son 3 reddedilen olcumun offset'i birbirine yakin olmali
RELOCK_TOL_PX    = 10.0            # offset tutarlilik toleransi (piksel; 0.5 m/px haritada 5 m)
RELOCK_MIN_INL   = 20              # yeniden kilitlenme icin en az inlier

# --- ADIM E AYARLARI (Olcek uyumu, ROI pencere aramasi, CLAHE, Grid-ORB, USAC_MAGSAC) ---
SIFT_UAV_SCALE = 1.00              # SIFT tam cozunurluk + ROI aramasi -> kor bolgede < 0.90 m maksimum hata
ORB_UAV_SCALE  = 0.40              # v2: asagida irtifa + HFOV + harita GSD'sinden yeniden hesaplanir
ORB_TARGET_RATIO = 1.5             # ORB icin hedef olcek farki: harita GSD / IHA GSD ~ 1.5 (piramit menzili icinde)
DET_LO_FACTOR, DET_HI_FACTOR = 0.071, 7.1   # beklenen det = (IHA GSD / harita GSD)^2; 250 m'de v1 sinirlari (0.005, 0.50)
VO_SCALE       = 1.00              # VO optik akis tam cozunurlukte (ihtiyac aninda / lazy) -> < 0.90 m kor bolge hatasi
ROI_RADII_PX   = (300, 600) if args.roi == "on" else ()   # (--roi off: dogrudan global arama)
ORB_GRID_R, ORB_GRID_C = 4, 6      # Uydu haritasinda homojen 4x6 izgara tabanli ORB oznitelik dagilimi
ORB_PER_CELL   = 1000              # Her izgara hucresinde maks. 1000 ORB anahtar noktasi

# =====================================================================
# 1. GeoTIFF (referans uydu haritasi) + CLAHE On-isleme
# =====================================================================
if HAS_RASTERIO:
    with rasterio.open(GEOTIFF_PATH) as src:
        sat_crs = src.crs
        T = src.transform
        Ta, Tb, Tc, Td, Te, Tf = T.a, T.b, T.c, T.d, T.e, T.f
        sat_rgb = np.transpose(src.read([1, 2, 3]), (1, 2, 0)).astype(np.uint8)
else:
    with Image.open(GEOTIFF_PATH) as im:
        tags = im.tag_v2
        tp = tags[33922]  # ModelTiepointTag: (i, j, k, x, y, z)
        sc = tags[33550]  # ModelPixelScaleTag: (sx, sy, sz)
        Ta, Tb, Tc = float(sc[0]), 0.0, float(tp[3] - sc[0] * tp[0])
        Td, Te, Tf = 0.0, -float(sc[1]), float(tp[4] + sc[1] * tp[1])
        gk = tags.get(34735, ())
        epsg_code = 32635
        for i in range(len(gk) - 3):
            if gk[i] == 3072 and gk[i + 1] == 0 and gk[i + 2] == 1:
                epsg_code = int(gk[i + 3])
                break
        sat_crs = f"EPSG:{epsg_code}"
        sat_rgb = np.array(im)[:, :, :3].astype(np.uint8)

sat_bgr = cv2.cvtColor(sat_rgb, cv2.COLOR_RGB2BGR)
sat_gray = cv2.cvtColor(sat_bgr, cv2.COLOR_BGR2GRAY)
sat_h, sat_w = sat_gray.shape
clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
sat_clahe = clahe.apply(sat_gray)


# WGS84 <-> UTM (EPSG:32635) analitik donusum (rasterio yoksa fallback)
_WGS84_A = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_UTM_K0  = 0.9996
_E2      = _WGS84_F * (2.0 - _WGS84_F)
_EP2     = _E2 / (1.0 - _E2)
_E1      = (1.0 - np.sqrt(1.0 - _E2)) / (1.0 + np.sqrt(1.0 - _E2))


def _ll_to_utm_wgs84(lat, lon, zone=35):
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    lat_r = np.radians(np.asarray(lat, dtype=np.float64))
    lon_r = np.radians(np.asarray(lon, dtype=np.float64))
    N = _WGS84_A / np.sqrt(1.0 - _E2 * np.sin(lat_r) ** 2)
    T_v = np.tan(lat_r) ** 2
    C_v = _EP2 * np.cos(lat_r) ** 2
    A_v = np.cos(lat_r) * (lon_r - lon0)
    M = _WGS84_A * (
        (1.0 - _E2 / 4.0 - 3.0 * _E2 ** 2 / 64.0 - 5.0 * _E2 ** 3 / 256.0) * lat_r
        - (3.0 * _E2 / 8.0 + 3.0 * _E2 ** 2 / 32.0 + 45.0 * _E2 ** 3 / 1024.0) * np.sin(2.0 * lat_r)
        + (15.0 * _E2 ** 2 / 256.0 + 45.0 * _E2 ** 3 / 1024.0) * np.sin(4.0 * lat_r)
        - (35.0 * _E2 ** 3 / 3072.0) * np.sin(6.0 * lat_r)
    )
    ux = _UTM_K0 * N * (
        A_v + (1.0 - T_v + C_v) * A_v ** 3 / 6.0
        + (5.0 - 18.0 * T_v + T_v ** 2 + 72.0 * C_v - 58.0 * _EP2) * A_v ** 5 / 120.0
    ) + 500000.0
    uy = _UTM_K0 * (
        M + N * np.tan(lat_r) * (
            A_v ** 2 / 2.0 + (5.0 - T_v + 9.0 * C_v + 4.0 * C_v ** 2) * A_v ** 4 / 24.0
            + (61.0 - 58.0 * T_v + T_v ** 2 + 600.0 * C_v - 330.0 * _EP2) * A_v ** 6 / 720.0
        )
    )
    return ux, uy


def _utm_to_ll_wgs84(ux, uy, zone=35):
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    x = np.asarray(ux, dtype=np.float64) - 500000.0
    y = np.asarray(uy, dtype=np.float64)
    M = y / _UTM_K0
    mu = M / (_WGS84_A * (1.0 - _E2 / 4.0 - 3.0 * _E2 ** 2 / 64.0 - 5.0 * _E2 ** 3 / 256.0))
    phi1 = (
        mu + (3.0 * _E1 / 2.0 - 27.0 * _E1 ** 3 / 32.0) * np.sin(2.0 * mu)
        + (21.0 * _E1 ** 2 / 16.0 - 55.0 * _E1 ** 4 / 32.0) * np.sin(4.0 * mu)
        + (151.0 * _E1 ** 3 / 96.0) * np.sin(6.0 * mu)
        + (1097.0 * _E1 ** 4 / 512.0) * np.sin(8.0 * mu)
    )
    N1 = _WGS84_A / np.sqrt(1.0 - _E2 * np.sin(phi1) ** 2)
    T1 = np.tan(phi1) ** 2
    C1 = _EP2 * np.cos(phi1) ** 2
    R1 = _WGS84_A * (1.0 - _E2) / (1.0 - _E2 * np.sin(phi1) ** 2) ** 1.5
    D = x / (N1 * _UTM_K0)
    lat = phi1 - (N1 * np.tan(phi1) / R1) * (
        D ** 2 / 2.0 - (5.0 + 3.0 * T1 + 10.0 * C1 - 4.0 * C1 ** 2 - 9.0 * _EP2) * D ** 4 / 24.0
        + (61.0 + 90.0 * T1 + 298.0 * C1 + 45.0 * T1 ** 2 - 252.0 * _EP2 - 3.0 * C1 ** 2) * D ** 6 / 720.0
    )
    lon = lon0 + (
        D - (1.0 + 2.0 * T1 + C1) * D ** 3 / 6.0
        + (5.0 - 2.0 * C1 + 28.0 * T1 - 3.0 * C1 ** 2 + 8.0 * _EP2 + 24.0 * T1 ** 2) * D ** 5 / 120.0
    ) / np.cos(phi1)
    return np.degrees(lat), np.degrees(lon)


def px_to_utm(xs, ys):
    """OpenCV piksel koordinati (piksel merkezi = tamsayi) -> harita CRS (UTM) metre."""
    xs = np.asarray(xs, dtype=np.float64) + 0.5
    ys = np.asarray(ys, dtype=np.float64) + 0.5
    return Ta * xs + Tb * ys + Tc, Td * xs + Te * ys + Tf


def utm_to_px(ux, uy):
    ux = np.asarray(ux, dtype=np.float64)
    uy = np.asarray(uy, dtype=np.float64)
    det = Ta * Te - Tb * Td
    px = (Te * (ux - Tc) - Tb * (uy - Tf)) / det - 0.5
    py = (-Td * (ux - Tc) + Ta * (uy - Tf)) / det - 0.5
    return px, py


def utm_to_latlon(ux, uy):
    if HAS_RASTERIO:
        lon, lat = crs_transform(sat_crs, "EPSG:4326", list(np.ravel(ux)), list(np.ravel(uy)))
        return np.array(lat), np.array(lon)
    return _utm_to_ll_wgs84(ux, uy, zone=35)


def latlon_to_utm(lat, lon):
    if HAS_RASTERIO:
        gx, gy = crs_transform("EPSG:4326", sat_crs, list(np.ravel(lon)), list(np.ravel(lat)))
        return np.array(gx), np.array(gy)
    return _ll_to_utm_wgs84(lat, lon, zone=35)


def wrap_deg(a):
    return (np.asarray(a) + 180.0) % 360.0 - 180.0


def is_valid_homography(H, det_lo=None, det_hi=None):
    """Homografi matrisinin fiziksel/geometrik gecerliligini kontrol eder."""
    if H is None or not np.all(np.isfinite(H)):
        return False
    det_lo = DET_LO if det_lo is None else det_lo
    det_hi = DET_HI if det_hi is None else det_hi
    H_n = H / H[2, 2] if abs(H[2, 2]) > 1e-9 else H
    det = np.linalg.det(H_n[:2, :2])
    # IHA GSD (~0.133 m/px) -> Uydu GSD (~0.50 m/px) beklenen olcek ~0.265 -> det ~ 0.07 (yansima/ters donmeyi onler)
    if det <= det_lo or det > det_hi:
        return False
    # Nadir kamera icin perspektif carpikligi asiri olmamali
    if np.hypot(H_n[2, 0], H_n[2, 1]) > 3e-3:
        return False
    return True


def detect_grid_orb(img_gray, grid_r=ORB_GRID_R, grid_c=ORB_GRID_C, per_cell=ORB_PER_CELL):
    """Buyuk uydu haritasinda ozniteliklerin dokulu bolgelere yigilmasini onleyen izgara tabanli ORB."""
    det_cell = cv2.ORB_create(nfeatures=per_cell, scaleFactor=1.2, nlevels=8, fastThreshold=10)
    h, w = img_gray.shape
    kps_all, des_list = [], []
    for r in range(grid_r):
        for c in range(grid_c):
            y0, y1 = r * h // grid_r, (r + 1) * h // grid_r
            x0, x1 = c * w // grid_c, (c + 1) * w // grid_c
            kp, des = det_cell.detectAndCompute(img_gray[y0:y1, x0:x1], None)
            if kp and des is not None:
                for k in kp:
                    k.pt = (k.pt[0] + x0, k.pt[1] + y0)
                kps_all.extend(kp)
                des_list.append(des)
    return kps_all, np.vstack(des_list)


# =====================================================================
# 2. Kareler + Ground Truth (UE5 / CesiumGeoreference)
# =====================================================================
frame_paths = sorted(
    glob.glob(os.path.join(FRAMES_DIR, "*.png")) +
    glob.glob(os.path.join(FRAMES_DIR, "*.jpg"))
)
if not frame_paths:
    raise FileNotFoundError(f"Kare bulunamadi: {FRAMES_DIR} (veri kurulumu icin data/README.md)")
if not os.path.exists(GT_CSV):
    raise FileNotFoundError(f"Ground truth bulunamadi: {GT_CSV}")

gt_df = pd.read_csv(GT_CSV).sort_values("frame").reset_index(drop=True)
N = min(len(frame_paths), len(gt_df))
if len(frame_paths) != len(gt_df):
    print(f"UYARI: {len(frame_paths)} kare, {len(gt_df)} GT satiri var. Ilk {N} kare kullanilacak.")
if args.limit > 0:
    N = min(N, args.limit)
frame_paths = frame_paths[:N]
gt_df = gt_df.iloc[:N]

if (args.cuda_vision != "off" or args.reuse_color) and RUNS != ["auto_kf"]:
    parser.error("Accelerated runs require --runs auto_kf")
frames = [cv2.imread(p) if args.reuse_color else cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2GRAY)
          for p in frame_paths]
fh0, fw0 = frames[0].shape[:2]

# --- v2: olcek on bilgisi irtifa + gorus acisindan (GT kullanilmaz) ---
MAP_GSD = float(np.hypot(Ta, Td))                                   # m/px (harita)
UAV_GSD = 2.0 * args.alt * np.tan(np.radians(args.hfov) / 2.0) / fw0   # m/px (IHA karesi, nadir)
S_EXPECT = UAV_GSD / MAP_GSD                                         # beklenen homografi olcegi
DET_EXPECT = S_EXPECT ** 2
DET_LO, DET_HI = DET_EXPECT * DET_LO_FACTOR, DET_EXPECT * DET_HI_FACTOR
ORB_UAV_SCALE = round(min(1.0, UAV_GSD * ORB_TARGET_RATIO / MAP_GSD), 2)
print(f"[v2] Harita GSD {MAP_GSD:.3f} m/px | IHA GSD {UAV_GSD:.3f} m/px (irtifa {args.alt:.0f} m) | "
      f"beklenen olcek {S_EXPECT:.3f} | det sinirlari ({DET_LO:.4f}, {DET_HI:.3f}) | ORB olcegi {ORB_UAV_SCALE:.2f} | "
      f"ROI {args.roi} | kapi {args.gate} | harita: {os.path.basename(GEOTIFF_PATH)}")


# --- v3: kare basina olcek on bilgisi (barometrik irtifa; GT degil) ---
def _scale_prior(alt_m):
    uav_gsd = 2.0 * alt_m * np.tan(np.radians(args.hfov) / 2.0) / fw0
    det_e = (uav_gsd / MAP_GSD) ** 2
    orb_sc = round(min(1.0, uav_gsd * ORB_TARGET_RATIO / MAP_GSD), 2)
    return det_e * DET_LO_FACTOR, det_e * DET_HI_FACTOR, orb_sc


if args.alt_source == "sensors":
    _sens_path = os.path.join(DATASET_DIR, META.get("sensors", "sensors.csv"))
    if not os.path.exists(_sens_path):
        raise FileNotFoundError(f"--alt-source sensors icin {_sens_path} gerekli (tools/dji_to_dataset.py yazar)")
    _sens = pd.read_csv(_sens_path).sort_values("frame").reset_index(drop=True)
    ALT_F = _sens["baro_alt_m"].to_numpy(dtype=np.float64)[:N]
    if len(ALT_F) < N:
        raise ValueError(f"sensors.csv {len(ALT_F)} satir, {N} kare var")
else:
    ALT_F = np.full(N, float(args.alt))
_pri = [_scale_prior(a) for a in ALT_F]
DET_LO_F = np.array([p[0] for p in _pri]); DET_HI_F = np.array([p[1] for p in _pri])
ORB_SCALE_F = np.array([p[2] for p in _pri])
if args.sift_scale.strip().lower() == "auto":
    SIFT_SCALE_F = ORB_SCALE_F.copy()
else:
    SIFT_SCALE_F = np.full(N, float(args.sift_scale))
if args.alt_source == "sensors":
    print(f"[v3] Kare basina irtifa: {ALT_F.min():.1f}-{ALT_F.max():.1f} m | ORB olcegi {ORB_SCALE_F.min():.2f}-{ORB_SCALE_F.max():.2f}")

# --- v3: karo indeksi parametreleri (harita pikseli) ---
TILE_PX = int(round(args.tile_m / MAP_GSD))
TILE_STRIDE_PX = max(1, TILE_PX // 2)
VMAX_PX = args.vmax / MAP_GSD
SIGMA0_PX = 5.0                                   # KF yokken taban belirsizlik (px)
HALF_DIAG_F = 0.5 * np.hypot(fw0, fh0) * (2.0 * ALT_F * np.tan(np.radians(args.hfov) / 2.0) / fw0) / MAP_GSD


def build_tiles(pts, w, h, tile_px, stride_px):
    """Haritayi %50 ortusen karolara boler; her karo kendi oznitelik indekslerini tutar."""
    def starts(size):
        s = list(range(0, max(1, size - tile_px) + 1, stride_px))
        if s[-1] + tile_px < size:
            s.append(max(0, size - tile_px))
        return s
    xs, ys = starts(w), starts(h)
    tiles = []
    for iy, y0 in enumerate(ys):
        for ix, x0 in enumerate(xs):
            inside = ((pts[:, 0] >= x0) & (pts[:, 0] < x0 + tile_px) &
                      (pts[:, 1] >= y0) & (pts[:, 1] < y0 + tile_px))
            tiles.append(dict(ix=ix, iy=iy, x0=x0, y0=y0, cx=x0 + tile_px / 2.0, cy=y0 + tile_px / 2.0,
                              idx=np.where(inside)[0]))
    return tiles, len(xs), len(ys)


def ring_indices(tiles, center_xy, ring):
    """Merkeze en yakin karonun izgarada 'ring' uzakligindaki (Chebyshev) komsularinin oznitelik indeksleri."""
    c = np.array([[t["cx"], t["cy"]] for t in tiles])
    k = int(np.argmin(np.hypot(c[:, 0] - center_xy[0], c[:, 1] - center_xy[1])))
    ix0, iy0 = tiles[k]["ix"], tiles[k]["iy"]
    sel = [t["idx"] for t in tiles if max(abs(t["ix"] - ix0), abs(t["iy"] - iy0)) <= ring]
    return np.unique(np.concatenate(sel)) if sel else np.array([], dtype=int)

gt_lat = gt_df["lat"].to_numpy()
gt_lon = gt_df["lon"].to_numpy()
gt_heading = gt_df["heading_deg"].to_numpy()
gx, gy = latlon_to_utm(gt_lat, gt_lon)
gt_utm = np.column_stack([gx, gy])
gt_px = np.column_stack(utm_to_px(gx, gy))
if (gt_px[:, 0].min() < 0 or gt_px[:, 1].min() < 0 or
        gt_px[:, 0].max() >= sat_w or gt_px[:, 1].max() >= sat_h):
    print("UYARI: GT rotasinin bir kismi uydu haritasi disinda kaliyor!")


# =====================================================================
# 3. Konumlandirma dongusu (Adim C + D + E)
# =====================================================================
def run_pipeline(method="SIFT", blind_range=None, use_kalman=False):
    if args.profile and method != "AUTO":
        raise ValueError("--profile is for auto_kf")
    t_sat = time.perf_counter()
    vo_scale = 0.5 if method == 'ADAPTIVE' else VO_SCALE
    learned = None
    hybrid = method == "HYBRID"
    auto = method == "AUTO"
    if auto:
        from tools.matcher_router import MatcherRouter
        router = MatcherRouter()
        selected = np.full(N, "", dtype="<U3")
    adaptive = method == "ADAPTIVE" or auto
    scheduled = hybrid or method == "SPARSE" or adaptive
    local_features = method not in ("LG", "SPARSE", "ADAPTIVE")
    if scheduled and args.hybrid_interval < 1:
        raise ValueError("--hybrid-interval must be positive")
    if method == "LG" or scheduled:
        from tools.learned_map import LearnedMap
        if args.reloc_after < 1 or args.search != "tiles" or args.topk < 1 or args.lg_kp < MIN_INLIERS or TILE_PX < 16:
            raise ValueError("LG requires --search tiles, positive topk and sufficient features/tile size")
        tiles, _, _ = build_tiles(np.empty((0, 2)), sat_w, sat_h, TILE_PX, TILE_STRIDE_PX)
        learned = LearnedMap(sat_bgr, tiles, TILE_PX, args.lg_kp, MIN_INLIERS)
    if adaptive:
        from tools.adaptive_schedule import AdaptiveSchedule
        schedule = AdaptiveSchedule(6 * args.reloc_after)
        learned.prepare_index()
        searches = np.full(N, "skip", dtype="<U6")
    if method == "SIFT":
        uav_scale = SIFT_UAV_SCALE
        ratio_thresh = 0.75
        det_sat = cv2.SIFT_create(nfeatures=10000)
        det_uav = cv2.SIFT_create(nfeatures=1500)
        kp_sat, des_sat = det_sat.detectAndCompute(sat_gray, None)
        matcher_global = cv2.FlannBasedMatcher(dict(algorithm=1, trees=5), dict(checks=50))
        matcher_roi = cv2.BFMatcher(cv2.NORM_L2, crossCheck=False)
    elif local_features:
        uav_scale = ORB_UAV_SCALE
        ratio_thresh = 0.80
        kp_sat, des_sat = detect_grid_orb(sat_clahe)
        det_uav = cv2.ORB_create(nfeatures=1500, scaleFactor=1.2, nlevels=8, fastThreshold=10)
        matcher_global = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        matcher_roi = matcher_global
    if local_features:
        sat_pts_all = np.float32([k.pt for k in kp_sat])
        tiles = None
        if args.search == "tiles":
            tiles, n_tx, n_ty = build_tiles(sat_pts_all, sat_w, sat_h, TILE_PX, TILE_STRIDE_PX)
    cuda_orb = args.cuda_vision in ("orb", "both", "split")
    cuda_flow = args.cuda_vision in ("flow", "both", "split")
    if cuda_orb or cuda_flow:
        from tools.vision_cuda import VisionCUDA
        vision = VisionCUDA(des_sat)
    t_sat = time.perf_counter() - t_sat   # cevrimdisi on-isleme (FPS'e dahil degil)

    # Olceklenmis kare maskeleri (Cesium / Google Maps filigranini maskele); olcek kare basina degisebilir
    scale_f = SIFT_SCALE_F if method == "SIFT" else ORB_SCALE_F
    _mask_cache = {}

    def uav_mask_for(sc):
        if sc not in _mask_cache:
            hh, ww = int(round(fh0 * sc)), int(round(fw0 * sc))
            m = np.ones((hh, ww), dtype=np.uint8) * 255
            if LOGO_MASK_Y is not None:
                m[int(LOGO_MASK_Y * sc):, :] = 0
            _mask_cache[sc] = (hh, ww, m)
        return _mask_cache[sc]

    def motion_config(scale):
        h, w, mask = uav_mask_for(scale)
        bottom = int(LOGO_MASK_Y * scale) if LOGO_MASK_Y is not None else h
        return (h, w, mask, bottom, np.diag([1/scale, 1/scale, 1.]), np.diag([scale, scale, 1.]))

    vo_h_s, vo_w_s, vo_mask_s, vo_logo_y, S_vo_to_full, S_full_to_vo = motion_config(vo_scale)

    # Gercek Kalman Fuzyonu: Durum x = [px_x, px_y]^T, Kontrol girdisi u = [du_x, du_y]^T (VO yer degistirmesi)
    x_kf = np.zeros(2, dtype=np.float64)
    P_kf = np.eye(2, dtype=np.float64) * 4.0
    Q_kf = np.eye(2, dtype=np.float64) * 0.15
    kf_init = False
    consec_gates = 0
    gated_count = 0
    roi_hits = 0
    relock_count = 0
    rej_offsets = []                       # v2: reddedilen olcumlerin (olcum - tahmin) farklari

    out_px  = np.full((N, 2), np.nan)
    dir_px  = np.full((N, 2), np.nan)
    modes   = np.empty(N, dtype=object)
    inliers_arr = np.zeros(N, dtype=int)
    source = np.full(N, "", dtype="<U3")
    lg_calls = np.zeros(N, dtype=int)
    orb_calls = np.zeros(N, dtype=int)
    last_lg = -args.hybrid_interval
    inlier_pts_all = [[] for _ in range(N)]

    prev_vo_gray, last_px, last_H, last_dir = None, None, None, None
    # v3 sayaclari: eslestirme maliyeti, yeniden konumlama, kacirilma testi
    n_match_calls, n_cand_kp, n_reloc, n_expand = 0, 0, 0, 0
    fail_streak = 0                       # ust uste basarisiz harita eslesmesi (kor bolge sayilmaz)
    kidnaps = []
    stages = ("prepare", "corners", "flow", "motion", "orb_extract", "orb_match", "orb_verify", "routing", "decode", "lg", "fusion")
    times = {name: np.zeros(N) for name in stages}

    def measured(stage, func, *pos, **kw):
        if not args.profile:
            return func(*pos, **kw)
        start = time.perf_counter()
        result = func(*pos, **kw)
        times[stage][idx] += (time.perf_counter()-start)*1000
        return result

    t0 = time.perf_counter()

    for idx, frame in enumerate(frames):
        frame_start = time.perf_counter()
        frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if args.reuse_color else frame
        fh, fw = frame_gray.shape
        center = np.array([[[fw / 2.0, fh / 2.0]]], dtype=np.float32)
        probe = np.array([[[fw / 2.0, fh / 2.0 - HEADING_PROBE_PX]]], dtype=np.float32)
        is_blind = blind_range is not None and (blind_range[0] <= idx <= blind_range[1])
        if args.kidnap > 0 and idx > 0 and idx % args.kidnap == 0:
            # E10: konum bilgisi silinir (IHA "kacirildi"); VO ve KF sifirdan baslar
            prev_vo_gray, last_px, last_H, last_dir = None, None, None, None
            kf_init, consec_gates, rej_offsets = False, 0, []
            x_kf = np.zeros(2, dtype=np.float64); P_kf = np.eye(2, dtype=np.float64) * 4.0
            fail_streak = 0
            if adaptive:
                schedule.reset()
                if auto:
                    router = MatcherRouter()
            kidnaps.append(idx)
        det_lo_i, det_hi_i, sc_i = DET_LO_F[idx], DET_HI_F[idx], float(scale_f[idx])

        # --- ADIM C + E: Tam Cozunurluklu 4-DoF Zincirleme Gorsel Odometri (Ihtiyac Aninda / Lazy) ---
        if auto:
            selected[idx] = router.active
            target_scale = 0.5 if router.active == "LG" else VO_SCALE
            if target_scale != vo_scale:
                vo_scale = target_scale
                vo_h_s, vo_w_s, vo_mask_s, vo_logo_y, S_vo_to_full, S_full_to_vo = motion_config(vo_scale)
                if prev_vo_gray is not None:
                    old_frame = cv2.cvtColor(frames[idx-1], cv2.COLOR_BGR2GRAY) if args.reuse_color else frames[idx-1]
                    prev_vo_gray = cv2.resize(old_frame, (vo_w_s, vo_h_s), interpolation=cv2.INTER_AREA)
        vo_gray = frame_gray if abs(vo_scale - 1.0) < 1e-6 else cv2.resize(frame_gray, (vo_w_s, vo_h_s), interpolation=cv2.INTER_AREA)

        motion_start = time.perf_counter()
        track_count = 0
        def compute_vo_step():
            nonlocal track_count
            if prev_vo_gray is None or last_H is None:
                return False, np.zeros(2, dtype=np.float64), last_H, last_px, last_dir
            p0 = measured("corners", cv2.goodFeaturesToTrack, prev_vo_gray, maxCorners=350, qualityLevel=0.01, minDistance=20, mask=vo_mask_s)
            if p0 is None or len(p0) < 8:
                return False, np.zeros(2, dtype=np.float64), last_H, last_px, last_dir
            if cuda_flow and (args.cuda_vision != "split" or vo_scale == 1.0):
                p1, st, pb, stb = measured("flow", vision.flow, prev_vo_gray, vo_gray, p0)
            else:
                p1, st, _ = measured("flow", cv2.calcOpticalFlowPyrLK, prev_vo_gray, vo_gray, p0, None, winSize=(21, 21), maxLevel=3)
                pb, stb, _ = measured("flow", cv2.calcOpticalFlowPyrLK, vo_gray, prev_vo_gray, p1, None, winSize=(21, 21), maxLevel=3)
            fb_err = np.linalg.norm(p0 - pb, axis=2).ravel()
            good_tr = (st.ravel() == 1) & (stb.ravel() == 1) & (fb_err < 1.0) & (p1[:, :, 1].ravel() < vo_logo_y)
            track_count = int(good_tr.sum())
            if track_count < 6:
                return False, np.zeros(2, dtype=np.float64), last_H, last_px, last_dir
            vp, vc = p0[good_tr], p1[good_tr]
            M_2x3, _ = cv2.estimateAffinePartial2D(vc, vp, method=cv2.RANSAC, ransacReprojThreshold=2.0)
            if M_2x3 is None or not np.all(np.isfinite(M_2x3)):
                return False, np.zeros(2, dtype=np.float64), last_H, last_px, last_dir
            sc = np.hypot(M_2x3[0, 0], M_2x3[1, 0])
            if not (0.90 <= sc <= 1.10):
                return False, np.zeros(2, dtype=np.float64), last_H, last_px, last_dir
            if adaptive and (not auto or router.active == "LG"):
                # Use the altitude ratio to prevent scale drift on long VO spans.
                M_2x3[:, :2] *= (ALT_F[idx] / ALT_F[idx-1]) / sc
                offset = vp.reshape(-1, 2) - vc.reshape(-1, 2) @ M_2x3[:, :2].T
                M_2x3[:, 2] = np.median(offset, axis=0)
            M_vo = np.vstack([M_2x3, [0.0, 0.0, 1.0]])
            M_full = S_vo_to_full @ M_vo @ S_full_to_vo
            prev_center = cv2.perspectiveTransform(center, last_H)[0][0]
            new_H = last_H @ M_full
            new_center = cv2.perspectiveTransform(center, new_H)[0][0]
            new_probe = cv2.perspectiveTransform(probe, new_H)[0][0]
            du = np.array([float(new_center[0] - prev_center[0]),
                           float(new_center[1] - prev_center[1])], dtype=np.float64)
            new_px = (last_px[0] + du[0], last_px[1] + du[1])
            new_dir = (float(new_probe[0] - new_center[0]), float(new_probe[1] - new_center[1]))
            return True, du, new_H, new_px, new_dir

        vo_computed = False
        vo_step_ok = False
        du_vo = np.zeros(2, dtype=np.float64)
        # Kalman aktifse (Predict adimi icin) veya kor bolgedeysek VO'yu simdi hesapla;
        # aksi halde sadece uydu eslesmesi (MAP) basarisiz olursa hesapla (2-3x FPS kazanci)
        if (use_kalman and kf_init) or is_blind:
            vo_step_ok, du_vo, last_H, last_px, last_dir = compute_vo_step()
            vo_computed = True

        if use_kalman and kf_init and vo_step_ok:
            x_kf = x_kf + du_vo
            P_kf = P_kf + Q_kf

        # --- ADIM E: Olcek Uyumlu + CLAHE + ROI Pencere Tabanli Uydu Eslesmesi + USAC_MAGSAC ---
        sat_px, H_meas, dir_meas, inliers, inlier_pts = None, None, None, 0, []
        H = None
        orb_start = time.perf_counter()
        calls_before = n_match_calls
        orb_attempt = local_features and not is_blind and (not auto or router.try_orb(idx))
        if orb_attempt:
            uav_h_s, uav_w_s, uav_mask_s = uav_mask_for(sc_i)
            if abs(sc_i - vo_scale) < 1e-6:
                uav_small = vo_gray
            else:
                uav_small = cv2.resize(frame_gray, (uav_w_s, uav_h_s), interpolation=cv2.INTER_AREA)
            uav_in = uav_small if method == "SIFT" else clahe.apply(uav_small)
            kp_uav, des_uav = det_uav.detectAndCompute(uav_in, uav_mask_s)
            times["orb_extract"][idx] = (time.perf_counter()-orb_start)*1000

            if des_uav is not None and len(kp_uav) >= 10:
                uav_pts_full = np.float32([k.pt for k in kp_uav]) / sc_i
                pred_center = (x_kf if (use_kalman and kf_init) else last_px)

                def match_good(sub_idx):
                    """Oran testinden gecen eslesmeler; sub_idx None ise tum harita."""
                    nonlocal n_match_calls, n_cand_kp
                    if cuda_orb:
                        size = len(des_sat) if sub_idx is None else len(sub_idx)
                        if size < MIN_INLIERS:
                            return []
                        n_match_calls += 1
                        n_cand_kp += size
                        return measured("orb_match", vision.match, des_uav, sub_idx, ratio_thresh)
                    if sub_idx is None:
                        n_match_calls += 1; n_cand_kp += len(des_sat)
                        matches = measured("orb_match", matcher_global.knnMatch, des_uav, des_sat, k=2)
                    else:
                        if len(sub_idx) < MIN_INLIERS:
                            return []
                        n_match_calls += 1; n_cand_kp += len(sub_idx)
                        matches = measured("orb_match", matcher_roi.knnMatch, des_uav, des_sat[sub_idx], k=2)
                    good = [m[0] for m in matches if len(m) == 2 and m[0].distance < ratio_thresh * m[1].distance]
                    if sub_idx is not None:
                        good = [(m.queryIdx, int(sub_idx[m.trainIdx])) for m in good]
                    else:
                        good = [(m.queryIdx, m.trainIdx) for m in good]
                    return good

                def verify(good):
                    """(kare noktasi, harita noktasi) eslesmelerinden MAGSAC++ homografisi + gecerlilik kontrolu."""
                    if len(good) < MIN_INLIERS:
                        return None, 0, []
                    q_idx = [g[0] for g in good]
                    t_idx = [g[1] for g in good]
                    pu = uav_pts_full[q_idx].reshape(-1, 1, 2)
                    ps = sat_pts_all[t_idx].reshape(-1, 1, 2)
                    H, mask = measured("orb_verify", cv2.findHomography, pu, ps, cv2.USAC_MAGSAC, 5.0)
                    if not is_valid_homography(H, det_lo_i, det_hi_i) or mask is None:
                        return None, 0, []
                    inl = int(mask.sum())
                    if inl < MIN_INLIERS:
                        return None, 0, []
                    # ORB'da dusuk inlier sayisinda (15..35) tek tarafli yigilmalarin (ornegin virajda agaclik kenar)
                    # perspektif bukmesiyle merkezi ve heading'i saptirmasini onlemek icin inlier'lar uzerinde
                    # 4-DoF benzerlik (olcek+donme+oteleme) rafinmani uygula
                    if method in ("ORB", "HYBRID", "AUTO") and inl < 35:
                        inl_m = mask.ravel().astype(bool)
                        M4, _ = cv2.estimateAffinePartial2D(pu[inl_m], ps[inl_m], method=cv2.RANSAC, ransacReprojThreshold=4.0)
                        if M4 is not None and np.all(np.isfinite(M4)):
                            H4 = np.vstack([M4, [0.0, 0.0, 1.0]])
                            if is_valid_homography(H4, det_lo_i, det_hi_i):
                                H = H4
                    inl_pts = [tuple(uav_pts_full[q_idx[i]]) for i in range(len(good)) if mask[i]]
                    return H, inl, inl_pts

                def try_match(sub_idx):
                    if sub_idx is not None and len(sub_idx) < MIN_INLIERS:
                        return None, 0, []
                    return verify(match_good(sub_idx))

                H, inl, inl_pts = None, 0, []
                if args.search == "roi":
                    # 1) Tahmini konum varsa dinamik genisleyen ROI pencerelerinde (+-300 px -> +-600 px) ara
                    if pred_center is not None:
                        cx, cy = float(pred_center[0]), float(pred_center[1])
                        for rad in ROI_RADII_PX:
                            roi_mask = (np.abs(sat_pts_all[:, 0] - cx) <= rad) & (np.abs(sat_pts_all[:, 1] - cy) <= rad)
                            H, inl, inl_pts = try_match(np.where(roi_mask)[0])
                            if H is not None:
                                roi_hits += 1
                                break
                    # 2) Ilk karede veya dinamik ROI basarisiz olursa tum haritada (global) ara
                    if H is None:
                        H, inl, inl_pts = try_match(None)
                else:
                    # v3 karo aramasi: (1) belirsizlige gore dairesel pencere, (2) komsu karolar 3x3 -> 5x5,
                    # (3) yeniden konumlama: tum haritada tek oylama, en cok oy alan k karoda ayri ayri dogrulama
                    tracking = pred_center is not None and (hybrid or fail_streak < args.reloc_after)
                    if tracking:
                        cx, cy = float(pred_center[0]), float(pred_center[1])
                        sig = (float(np.sqrt(max(np.linalg.eigvalsh(P_kf).max(), 0.0)))
                               if (use_kalman and kf_init) else SIGMA0_PX)
                        r_px = 3.0 * sig + VMAX_PX * (1 + fail_streak) + HALF_DIAG_F[idx]
                        circ = np.hypot(sat_pts_all[:, 0] - cx, sat_pts_all[:, 1] - cy) <= r_px
                        H, inl, inl_pts = try_match(np.where(circ)[0])
                        if H is not None:
                            roi_hits += 1
                        elif not hybrid:
                            for ring in (1, 2):
                                n_expand += 1
                                H, inl, inl_pts = try_match(ring_indices(tiles, (cx, cy), ring))
                                if H is not None:
                                    break
                    if not tracking and not hybrid:
                        # tahmin yok (ilk kare / kacirilma) ya da reloc_after kare ust uste kayip: yeniden konumlan;
                        # takipteyken bulunamazsa VO/KF koprulemesi devam eder (tum haritaya her karede bakilmaz)
                        n_reloc += 1
                        good_all = match_good(None)
                        if len(good_all) >= MIN_INLIERS:
                            t_arr = np.array([g[1] for g in good_all])
                            votes = np.array([np.isin(t["idx"], t_arr).sum() for t in tiles])
                            best = (None, 0, [])
                            for ti in np.argsort(-votes)[:args.topk]:
                                if votes[ti] < MIN_INLIERS:
                                    break
                                in_t = set(tiles[ti]["idx"].tolist())
                                cand = verify([g for g in good_all if g[1] in in_t])
                                if cand[0] is not None and cand[1] > best[1]:
                                    best = cand
                            H, inl, inl_pts = best

        if hybrid or auto:
            orb_calls[idx] = n_match_calls - calls_before
            if H is not None:
                xy = cv2.perspectiveTransform(center, H)[0, 0]
                if not (0 <= xy[0] < sat_w and 0 <= xy[1] < sat_h):
                    H = None
                else:
                    source[idx] = "ORB"

        # A valid local ORB transform takes precedence. Never wait for a
        # scheduled refresh if initialization or visual motion has failed.
        if (learned is not None and not is_blind and H is None
                and (not auto or router.try_lg(idx, kf_init, vo_step_ok))):
            prior = x_kf if use_kalman and kf_init else last_px
            guided = False
            if adaptive:
                if auto and router.active == "ORB":
                    search = "local" if prior is not None else "full"
                else:
                    search = schedule.plan(idx, prior is not None, vo_step_ok, track_count)
                searches[idx] = search
                guided = search == "guided"
                global_retry = search in ("guided", "full")
                due = search != "skip"
            elif scheduled:
                global_retry = fail_streak >= 6 * args.reloc_after and fail_streak % (6 * args.reloc_after) == 0
                due = prior is None or not vo_step_ok or global_retry or idx - last_lg >= args.hybrid_interval
            else:
                global_retry = fail_streak >= args.reloc_after and (fail_streak - args.reloc_after) % 10 == 0
                due = True
            if due:
                if prior is None or global_retry:
                    prior = None
                    n_reloc += 1
                old_calls, old_kp = learned.calls, learned.compared
                image = frame if args.reuse_color else measured("decode", cv2.imread, frame_paths[idx])
                H, inl, inl_pts = measured("lg", learned.locate,
                    image, HALF_DIAG_F[idx] * 2 / np.hypot(fw, fh),
                    prior, last_dir, args.topk, LOGO_MASK_Y, guided=guided)
                lg_calls[idx] = learned.calls - old_calls
                n_match_calls += lg_calls[idx]
                n_cand_kp += learned.compared - old_kp
                last_lg = idx
                if H is not None:
                    source[idx] = "LG"
        fusion_start = time.perf_counter()
        if learned is not None and idx % 50 == 0:
            print(f"{method} frame {idx}: {learned.calls} LG comparisons", flush=True)

        if H is not None:
            m_pt = cv2.perspectiveTransform(center, H)[0][0]
            if 0 <= m_pt[0] < sat_w and 0 <= m_pt[1] < sat_h:
                sat_px = (float(m_pt[0]), float(m_pt[1]))
                H_meas = H.astype(np.float64)
                p_pt = cv2.perspectiveTransform(probe, H)[0][0]
                dir_meas = (float(p_pt[0] - m_pt[0]), float(p_pt[1] - m_pt[1]))
                inliers = inl
                inlier_pts = inl_pts
        # --- ADIM D: Gercek Kalman Fuzyonu ve Mahalanobis Gating ---
        if use_kalman:
            if sat_px is not None:
                z = np.array(sat_px, dtype=np.float64)
                sigma_r = max(0.35, 3.0 / np.sqrt(max(inliers, MIN_INLIERS) / 15.0))
                R_k = np.eye(2, dtype=np.float64) * (sigma_r ** 2)
                if not kf_init:
                    x_kf = z.copy()
                    P_kf = R_k.copy()
                    kf_init = True
                    last_px, last_H, last_dir = sat_px, H_meas, dir_meas
                    inlier_pts_all[idx] = inlier_pts
                    mode = "MAP"
                else:
                    y_innov = z - x_kf
                    S_cov = P_kf + R_k
                    S_inv = np.linalg.inv(S_cov)
                    d2 = float(y_innov.T @ S_inv @ y_innov)
                    if args.gate == "legacy":
                        accept = d2 <= GATE_GAMMA or consec_gates >= MAX_CONSEC_GATES or inliers >= 35
                    elif d2 <= GATE_GAMMA:
                        accept = True
                    else:
                        # v2: kapidan gecemedi -> offset'i kaydet; son RELOCK_N offset tutarliysa yeniden kilitlen
                        rej_offsets.append(y_innov.copy())
                        rej_offsets = rej_offsets[-RELOCK_N:]
                        accept = (len(rej_offsets) >= RELOCK_N and inliers >= RELOCK_MIN_INL and
                                  max(np.linalg.norm(o - y_innov) for o in rej_offsets) <= RELOCK_TOL_PX)
                        if accept:
                            relock_count += 1
                    if accept:
                        rej_offsets = []
                        K_gain = P_kf @ S_inv
                        x_kf = x_kf + K_gain @ y_innov
                        P_kf = (np.eye(2) - K_gain) @ P_kf
                        consec_gates = 0
                        dx_corr = x_kf[0] - sat_px[0]
                        dy_corr = x_kf[1] - sat_px[1]
                        T_corr = np.array([[1.0, 0.0, dx_corr], [0.0, 1.0, dy_corr], [0.0, 0.0, 1.0]], dtype=np.float64)
                        last_H = T_corr @ H_meas
                        last_px = (float(x_kf[0]), float(x_kf[1]))
                        last_dir = dir_meas
                        inlier_pts_all[idx] = inlier_pts
                        mode = "MAP"
                    else:
                        consec_gates += 1
                        gated_count += 1
                        inliers = 0
                        last_px = (float(x_kf[0]), float(x_kf[1]))
                        mode = "VO"
            elif kf_init:
                last_px = (float(x_kf[0]), float(x_kf[1]))
                mode = "VO"
            else:
                mode = "LOST"
        else:
            if sat_px is not None:
                last_px, last_H, last_dir = sat_px, H_meas, dir_meas
                inlier_pts_all[idx] = inlier_pts
                mode = "MAP"
            elif last_px is not None and last_H is not None:
                if not vo_computed:
                    vo_step_ok, du_vo, last_H, last_px, last_dir = compute_vo_step()
                mode = "VO"
            else:
                mode = "LOST"
        prev_vo_gray = vo_gray

        if mode == "MAP":
            fail_streak = 0
        elif not is_blind:
            fail_streak += 1
        if last_px is not None:
            out_px[idx] = last_px
            dir_px[idx] = last_dir
        if mode != "MAP":
            source[idx] = ""
        if adaptive:
            schedule.observe(idx, searches[idx], mode == "MAP", inliers)
        if auto:
            router.observe(idx, source[idx], orb_attempt, searches[idx] != "skip")
        modes[idx] = mode
        inliers_arr[idx] = inliers
        if args.profile:
            times["prepare"][idx] = (motion_start-frame_start)*1000
            times["motion"][idx] = (orb_start-motion_start)*1000 - times["corners"][idx] - times["flow"][idx]
            times["routing"][idx] = (fusion_start-orb_start)*1000 - sum(times[k][idx] for k in stages[4:10])
            times["fusion"][idx] = (time.perf_counter()-fusion_start)*1000

    loop_time = time.perf_counter() - t0
    if args.profile:
        profile = pd.DataFrame(times)
        profile["total"] = profile.sum(axis=1)
        profile.to_csv(os.path.join(OUT_DIR, method.lower()+"_ms.csv"), index_label="frame")
        print("Mean ms/frame", profile.mean().round(3).to_dict(), flush=True)

    # --- Son-isleme (FPS disi): piksel -> UTM -> Enlem/Boylam, hata ve heading ---
    ux, uy = px_to_utm(out_px[:, 0], out_px[:, 1])
    valid = ~np.isnan(ux)
    lat = np.full(N, np.nan); lon = np.full(N, np.nan); heading = np.full(N, np.nan)
    if valid.any():
        lat[valid], lon[valid] = utm_to_latlon(ux[valid], uy[valid])
        px2, py2 = px_to_utm(out_px[valid, 0] + dir_px[valid, 0], out_px[valid, 1] + dir_px[valid, 1])
        lat2, lon2 = utm_to_latlon(px2, py2)
        de = np.radians(lon2 - lon[valid]) * np.cos(np.radians(lat[valid]))
        dn = np.radians(lat2 - lat[valid])
        heading[valid] = np.degrees(np.arctan2(de, dn)) % 360.0
    err_m = np.hypot(ux - gt_utm[:, 0], uy - gt_utm[:, 1])
    head_err = wrap_deg(heading - gt_heading)

    return dict(method=method, kalman=use_kalman, blind=blind_range,
                px=out_px, lat=lat, lon=lon, heading=heading,
                err=err_m, head_err=head_err, modes=modes, inliers=inliers_arr,
                inlier_pts=inlier_pts_all, fps=N / loop_time, t_sat=t_sat,
                selected=selected if auto else None, source=source, lg_calls=lg_calls, orb_calls=orb_calls, searches=searches if adaptive else None,
                n_sat_kp=(learned.count if learned else 0) + (len(kp_sat) if local_features else 0), gated=gated_count, roi_hits=roi_hits, relocks=relock_count,
                match_calls=n_match_calls, cand_kp=n_cand_kp, reloc_calls=n_reloc, expand_calls=n_expand,
                kidnaps=kidnaps, n_tiles=(len(tiles) if tiles else 0))


# =====================================================================
# 4. Metrikler
# =====================================================================
def _err_stats(e):
    e = e[~np.isnan(e)]
    if len(e) == 0:
        return np.nan, np.nan, np.nan
    return round(float(np.mean(e)), 2), round(float(np.sqrt(np.mean(e ** 2))), 2), round(float(np.max(e)), 2)


def summarize(name, r, subset=None, subset_name="Tum kareler"):
    sel = np.ones(N, bool) if subset is None else subset
    m = r["modes"][sel]
    err, herr, inl = r["err"][sel], r["head_err"][sel], r["inliers"][sel]
    is_map, is_vo = (m == "MAP"), (m == "VO")
    mae, rmse, mx = _err_stats(err)
    mae_map = _err_stats(err[is_map])[0]
    mae_vo = _err_stats(err[is_vo])[0]
    n = int(sel.sum())
    return {
        "Kume": subset_name, "Yontem": name, "Kare": n,
        "FPS": round(r["fps"], 2),
        "MAP (%)": round(100.0 * is_map.sum() / n, 1),
        "VO (%)": round(100.0 * is_vo.sum() / n, 1),
        "LOST (%)": round(100.0 * (m == "LOST").sum() / n, 1),
        "Ort. Inlier (MAP)": round(float(inl[is_map].mean()), 1) if is_map.any() else np.nan,
        "MAE (m)": mae, "RMSE (m)": rmse, "Maks. Hata (m)": mx,
        "MAE-MAP (m)": mae_map, "MAE-VO (m)": mae_vo,
        "Heading MAE (deg)": round(float(np.nanmean(np.abs(herr)) if np.isfinite(herr).any() else np.nan), 2),
        **(_run_level(r) if subset is None else {}),
    }


def _run_level(r):
    """v3: kosu duzeyi maliyet ve kacirilma (E10) olcutleri."""
    out = {"Arama": args.search,
           "Eslestirme/kare": round(r["match_calls"] / N, 2),
           "Aday nokta/kare": int(round(r["cand_kp"] / N)),
           "Yeniden konumlama": r["reloc_calls"]}
    if r["kidnaps"]:
        lat_frames, false_locks, never = [], 0, 0
        bounds = r["kidnaps"] + [N]
        for k, k_next in zip(bounds[:-1], bounds[1:]):
            hits = np.where(r["modes"][k:k_next] == "MAP")[0]
            if len(hits) == 0:
                never += 1
                continue
            j = k + int(hits[0])
            lat_frames.append(j - k)
            if r["err"][j] > 5.0:
                false_locks += 1
        out.update({"Kacirilma (n)": len(r["kidnaps"]),
                    "Ort. yeniden kilit (kare)": round(float(np.mean(lat_frames)), 2) if lat_frames else np.nan,
                    "Maks. yeniden kilit (kare)": int(max(lat_frames)) if lat_frames else np.nan,
                    "Yanlis kilit (>5 m)": false_locks, "Kilitlenemedi": never})
    return out


def _find_contiguous_spans(mask_bool):
    spans = []
    in_span = False
    s0 = 0
    for i, val in enumerate(mask_bool):
        if val and not in_span:
            in_span = True
            s0 = i
        elif not val and in_span:
            in_span = False
            spans.append((s0, i - 1))
    if in_span:
        spans.append((s0, len(mask_bool) - 1))
    return spans


print(f"[{SCENARIO_TITLE}] Toplam {N} kare | {RUNS} | arama: {args.search}")
if BLIND_RANGE is not None:
    print(f"Not: Yapay uydu korlugu aktif -> Kare {BLIND_RANGE[0]}..{BLIND_RANGE[1]}")
else:
    print("Not: Yapay uydu korlugu KAPALI -> Dogal su/agaclik/tarim gecisleri test ediliyor.")

RUN_DEFS = {
    "auto_kf": ("Auto ORB/LG + VO + KF", dict(method="AUTO", blind_range=BLIND_RANGE, use_kalman=True)),
    "adaptive_kf": ("Adaptive LG + VO + KF", dict(method="ADAPTIVE", blind_range=BLIND_RANGE, use_kalman=True)),
    "sparse_kf": ("Periodic LG + VO + KF", dict(method="SPARSE", blind_range=BLIND_RANGE, use_kalman=True)),
    "hybrid_kf": ("ORB + LG + VO + KF", dict(method="HYBRID", blind_range=BLIND_RANGE, use_kalman=True)),
    "lg": ("ALIKED + LightGlue + VO", dict(method="LG")),
    "lg_kf": ("ALIKED + LightGlue + VO + KF", dict(method="LG", blind_range=BLIND_RANGE, use_kalman=True)),
    "sift":    ("SIFT (+VO yedek)",    dict(method="SIFT")),
    "orb":     ("ORB (+VO yedek)",     dict(method="ORB")),
    "sift_kf": ("SIFT + VO + KF",      dict(method="SIFT", blind_range=BLIND_RANGE, use_kalman=True)),
    "orb_kf":  ("ORB + VO + KF",       dict(method="ORB", blind_range=BLIND_RANGE, use_kalman=True)),
}
results = {}
for key in RUNS:
    name, kw = RUN_DEFS[key]
    print(f"  -> {name} calisiyor...", flush=True)
    results[key] = run_pipeline(**kw)

rows = [summarize(RUN_DEFS[k][0], results[k]) for k in RUNS]
if "sift" in results and "orb" in results:
    common = (results["sift"]["modes"] == "MAP") & (results["orb"]["modes"] == "MAP")
    cname = f"Ortak MAP kareleri (n={int(common.sum())})"
    rows += [summarize(RUN_DEFS["sift"][0], results["sift"], common, cname),
             summarize(RUN_DEFS["orb"][0], results["orb"], common, cname)]
for k in ("sift_kf", "orb_kf"):
    if k not in results:
        continue
    r = results[k]
    if BLIND_RANGE is not None:
        blind_m = np.zeros(N, bool)
        blind_m[BLIND_RANGE[0]:BLIND_RANGE[1] + 1] = True
        rows += [summarize(RUN_DEFS[k][0], r, blind_m, f"Kor bolge {BLIND_RANGE[0]}-{BLIND_RANGE[1]}")]
    else:
        nat_vo_m = (r["modes"] == "VO")
        if nat_vo_m.any():
            vo_spans = _find_contiguous_spans(nat_vo_m)
            span_str = ", ".join(f"{a}-{b}" if a != b else f"{a}" for a, b in vo_spans[:4])
            if len(vo_spans) > 4:
                span_str += ", ..."
            rows += [summarize(RUN_DEFS[k][0], r, nat_vo_m, f"Dogal VO kopruleme ({int(nat_vo_m.sum())} kare: {span_str})")]

summary = pd.DataFrame(rows)

pd.set_option("display.width", 250)
print(f"\n=== FINAL PERFORMANS OZETI ({SCENARIO_KEY.upper()}) ===")
print(summary.to_string(index=False))
for k in RUNS:
    r = results[k]
    print(f"{RUN_DEFS[k][0]:>18}: uydu on-isleme {r['t_sat']:.2f} s ({r['n_sat_kp']} kp) | ROI isabeti {r['roi_hits']} | "
          f"kapidan donen {r['gated']} | yeniden kilitlenme {r['relocks']} | "
          f"eslestirme/kare {r['match_calls'] / N:.2f} | aday nokta/kare {r['cand_kp'] / N:.0f} | "
          f"karo {r['n_tiles']} | genisletme {r['expand_calls']} | yeniden konumlama {r['reloc_calls']}")
summary.to_csv(OUT_SUMMARY, index=False)

per_frame = {"frame": np.arange(N), "gt_lat": gt_lat, "gt_lon": gt_lon, "gt_heading_deg": gt_heading}
for tag in RUNS:
    r = results[tag]
    if tag == "auto_kf":
        per_frame["auto_kf_primary"] = r["selected"]
    if tag in ("adaptive_kf", "auto_kf"):
        per_frame[f"{tag}_search"] = r["searches"]
    if tag in ("hybrid_kf", "sparse_kf", "adaptive_kf", "auto_kf"):
        per_frame[f"{tag}_source"] = r["source"]
        per_frame[f"{tag}_lg_calls"] = r["lg_calls"]
        per_frame[f"{tag}_orb_calls"] = r["orb_calls"]
    per_frame.update({
        f"{tag}_mode": r["modes"], f"{tag}_inliers": r["inliers"],
        f"{tag}_lat": r["lat"], f"{tag}_lon": r["lon"], f"{tag}_err_m": r["err"],
        f"{tag}_heading_deg": r["heading"], f"{tag}_heading_err_deg": r["head_err"],
    })
pd.DataFrame(per_frame).to_csv(OUT_CSV, index=False, float_format="%.7f")

# =====================================================================
# 5. Grafik
# =====================================================================
fig = plt.figure(figsize=(18, 9))
gs = fig.add_gridspec(2, 2, width_ratios=[1.1, 1])
ax1 = fig.add_subplot(gs[:, 0]); ax2 = fig.add_subplot(gs[0, 1]); ax3 = fig.add_subplot(gs[1, 1], sharex=ax2)

ax1.imshow(sat_rgb)
ax1.plot(gt_px[:, 0], gt_px[:, 1], color="white", linewidth=2.5, linestyle="--", label="Gercek Rota (UE5 GT)")
COLORS = {"auto_kf": "darkcyan", "adaptive_kf": "darkred", "sparse_kf": "brown", "hybrid_kf": "navy", "lg": "teal", "lg_kf": "purple", "sift": "green", "orb": "orange", "sift_kf": "blue", "orb_kf": "magenta"}
for k in RUNS:
    p = results[k]["px"]
    ax1.plot(p[:, 0], p[:, 1], color=COLORS[k], linewidth=1.4, label=RUN_DEFS[k][0])
pad = 150
ax1.set_xlim(max(0, np.nanmin(gt_px[:, 0]) - pad), min(sat_w, np.nanmax(gt_px[:, 0]) + pad))
ax1.set_ylim(min(sat_h, np.nanmax(gt_px[:, 1]) + pad), max(0, np.nanmin(gt_px[:, 1]) - pad))
ax1.set_title(f"{SCENARIO_TITLE} ({N} Kare) | harita: {os.path.basename(GEOTIFF_PATH)}")
ax1.legend(loc="upper right"); ax1.axis("off")

fidx = np.arange(N)
for ax in (ax2, ax3):
    if BLIND_RANGE is not None:
        ax.axvspan(BLIND_RANGE[0], BLIND_RANGE[1], color="cyan", alpha=0.15, label="Yapay Uydu Korlugu (VO Testi)")
    ax.grid(True, alpha=0.3)
for i, k in enumerate(RUNS):
    srow = rows[i]
    ax2.plot(fidx, results[k]["err"], color=COLORS[k], linewidth=1.2,
             label=f"{RUN_DEFS[k][0]} ({srow['FPS']} FPS | MAE {srow['MAE (m)']} m)")
    ax3.plot(fidx, np.abs(results[k]["head_err"]), color=COLORS[k], linewidth=1.0,
             label=f"{RUN_DEFS[k][0]} ({srow['Heading MAE (deg)']} deg)")
ax2.set_ylabel("Konum Hatasi (m)"); ax2.set_title("Kare Bazli Konum Hatasi (UE5 GT'ye gore)"); ax2.legend(fontsize=8)
ax3.set_xlabel("Kare Numarasi"); ax3.set_ylabel("|Heading Hatasi| (deg)"); ax3.set_title("Yonelim (Heading) Hatasi"); ax3.legend(fontsize=8)
plt.tight_layout()
plt.savefig(OUT_IMG, dpi=200)
plt.close(fig)


# =====================================================================
# 6. Demo videosu (ayri gecis -> FPS olcumunu etkilemez)
# =====================================================================
VID_KEY = next((k for k in ("sift_kf", "orb_kf", "lg_kf", "hybrid_kf", "sparse_kf", "adaptive_kf", "auto_kf") if k in results), None)
if not args.video or VID_KEY is None:
    print(f"\nTamamlandi!\n- Grafik : {OUT_IMG}\n- Kare CSV: {OUT_CSV}\n- Ozet   : {OUT_SUMMARY}")
    raise SystemExit(0)
vokf = results[VID_KEY]
PW, PH = 800, 600
writer = cv2.VideoWriter(OUT_VIDEO, cv2.VideoWriter_fourcc(*"mp4v"), VIDEO_FPS, (PW * 2, PH))
sx, sy = PW / sat_w, PH / sat_h
r_base = cv2.resize(sat_bgr, (PW, PH))
gt_pts = np.int32(np.column_stack([gt_px[:, 0] * sx, gt_px[:, 1] * sy])).reshape(-1, 1, 2)
cv2.polylines(r_base, [gt_pts], False, (255, 255, 255), 2)
trail_canvas = r_base.copy()   # iz artimli cizilir (O(n))
prev_pt = None
for idx in range(N):
    mode = vokf["modes"][idx]
    err = vokf["err"][idx]; lat = vokf["lat"][idx]; lon = vokf["lon"][idx]
    herr = vokf["head_err"][idx]
    l_vis = cv2.imread(frame_paths[idx])
    for pt in vokf["inlier_pts"][idx]:
        cv2.circle(l_vis, (int(pt[0]), int(pt[1])), 5, (0, 255, 0), 2)
    l_pan = cv2.resize(l_vis, (PW, PH))
    cv2.rectangle(l_pan, (0, 0), (PW, 120), (20, 20, 20), -1)
    col = (0, 255, 0) if mode == "MAP" else (255, 255, 0)
    cv2.putText(l_pan, f"FRAME: {idx:03d}/{N-1} | MODE: {mode} | Inliers: {vokf['inliers'][idx]}", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.68, col, 2)
    if np.isfinite(lat):
        cv2.putText(l_pan, f"Tahmin: {lat:.6f}, {lon:.6f} | Err: {err:.2f} m | dPsi: {herr:+.1f} deg", (15, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2)
    cv2.putText(l_pan, f"Gercek: {gt_lat[idx]:.6f}, {gt_lon[idx]:.6f} | Heading: {gt_heading[idx]:.1f} deg", (15, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (200, 200, 200), 2)

    if not np.isnan(vokf["px"][idx, 0]):
        p_pt = (int(vokf["px"][idx, 0] * sx), int(vokf["px"][idx, 1] * sy))
        if prev_pt is not None:
            c = (0, 255, 0) if mode == "MAP" else (255, 255, 0)
            cv2.line(trail_canvas, prev_pt, p_pt, c, 3)
        prev_pt = p_pt
    r_pan = trail_canvas.copy()
    if prev_pt is not None:
        cv2.circle(r_pan, prev_pt, 7, (0, 0, 255), -1)
    cv2.rectangle(r_pan, (0, 0), (PW, 40), (20, 20, 20), -1)
    cv2.putText(r_pan, "Beyaz: Gercek | Yesil: Uydu | Mavi: VO | Kirmizi: IHA", (15, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2)
    writer.write(np.hstack([l_pan, r_pan]))
writer.release()

print(f"\nTamamlandi!\n- Grafik : {OUT_IMG}\n- Video  : {OUT_VIDEO}\n- Kare CSV: {OUT_CSV}\n- Ozet   : {OUT_SUMMARY}")
