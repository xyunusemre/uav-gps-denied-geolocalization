"""Loopback-only viewer and bounded launcher for saved UAV experiments."""
import csv, json, math, os, secrets, subprocess, sys, threading, time, webbrowser
from datetime import datetime
from pathlib import Path
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from io import BytesIO
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "datasets"
WORK = ROOT / "lg_scratch"
HISTORY = WORK / "panel_runs"
HISTORY.mkdir(parents=True, exist_ok=True)
CAMPUS = DATA/"kampus" if (DATA/"kampus/frames").is_dir() else ROOT.parent/"uav_final/uav_final"
COAST = DATA/"coastal_agri" if (DATA/"coastal_agri/frames").is_dir() else CAMPUS/"datasets/coastal_agri"
DJI = WORK/"dji0021"
ESRI = ROOT/"maps_alt/kampus_esri_utm35n.tif"
GOOGLE = CAMPUS/"sakarya_kampus_ref.tif"
REAL = WORK/"real"
ESRI_T, GOOGLE_T = "Esri", "Google"
# key: (title, dataset, map, extra pipeline options, map crop half-width in map px, view kind)
ROUTES = {
    "dji_esri": ("DJI 0021 · Esri", DJI, ESRI),
    "dji_google": ("DJI 0021 · Google", DJI, GOOGLE),
    "dji21t_esri": ("DJI 0021 · Esri · kalibre FOV 24,8°", DJI, ESRI),
    "dji21t_google": ("DJI 0021 · Google · kalibre FOV 24,8°", DJI, GOOGLE),
    "dji22_esri": ("DJI 0022 · Esri · eğik → yer düzlemi", REAL/"dji0022_ipm", ESRI),
    "dji22_google": ("DJI 0022 · Google · eğik → yer düzlemi", REAL/"dji0022_ipm", GOOGLE),
    "dji18_esri": ("DJI 0018 · Esri · eğik → yer düzlemi", REAL/"dji0018_ipm", ESRI),
    "dji18_google": ("DJI 0018 · Google · eğik → yer düzlemi", REAL/"dji0018_ipm", GOOGLE),
    "esri": ("Kampüs · Esri", CAMPUS, ESRI),
    "google": ("Kampüs · Google", CAMPUS, GOOGLE),
    "sapanca": ("Sapanca · Kıyı", COAST, COAST/"coastal_agri_ref.tif"),
}
EXTRA = {"dji21t_esri": ["--hfov", "24.8"], "dji21t_google": ["--hfov", "24.8"]}
GROUPS = {"Gerçek uçuş · DJI Air 3S": [k for k in ROUTES if k.startswith("dji")],
          "Simülasyon": [k for k in ROUTES if not k.startswith("dji")]}


def view(route):
    """How the panel shows a route: nadir frames or ground-plane (IPM) canvases of oblique video."""
    ipm = (ROUTES[route][1]/"valid_mask.png").is_file()
    return dict(kind="ipm" if ipm else ("nadir" if route.startswith("dji") else "sim"),
                w=520 if ipm else (160 if route.startswith("dji") else 300),
                video=ROUTES[route][1].name)


MODES = {"auto_kf":"Otomatik · ORB + LightGlue", "orb_kf":"ORB + Kalman",
         "orb":"ORB", "sift":"SIFT", "adaptive_kf":"Adaptif LightGlue"}
PROFILES = {"split":"Dinamik CPU / GPU", "orb":"GPU eşleştirme", "both":"GPU eşleştirme ve akış", "off":"OpenCV + LightGlue"}
TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()
JOB = {"state":"idle"}
REGISTRY = {}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def catalog():
    entries = []
    def add(folder, route, tag, name):
        if not (folder/"final_summary.csv").is_file() or not (folder/"final_metrics.csv").is_file():
            return
        key = (str(folder.relative_to(ROOT)) + tag).replace(chr(92),"/")
        import hashlib
        key = hashlib.sha256(key.encode()).hexdigest()[:16]
        REGISTRY[key] = (folder,route,tag)
        entries.append(dict(id=key, route=route, tag=tag, title=name))
    for meta in sorted(HISTORY.glob("*/done.json"), reverse=True):
        info = json.loads(meta.read_text(encoding="utf8"))
        add(meta.parent, info["route"], info["method"], info["title"])
    for src in ["esri","google"]:
        route = "dji_"+src
        add(WORK/("full_auto_"+src),route,"auto_kf","Otomatik · Dinamik GPU")
        for tag in ["orb","sift"]:
            add(WORK/route,route,tag,MODES[tag]+" · Gerçek uçuş")
            add(ROOT/"results/step_g"/("e11_"+src+"_auto"),route,tag,MODES[tag]+" · E11 arşivi")
    O = WORK/"step_o"
    for route, pref, hs in [("dji_esri","0021_esri",["h71"]),("dji_google","0021_google",["h71"]),
                            ("dji21t_esri","0021_esri",["h25"]),("dji21t_google","0021_google",["h24"]),
                            ("dji22_esri","0022_esri",[""]),("dji22_google","0022_google",[""]),
                            ("dji18_esri","0018_esri",[""]),("dji18_google","0018_google",[""])]:
        for tag in ["orb","sift"]:
            for h in hs:
                add(O/(pref+"_"+tag+("_"+h if h else "")),route,tag,MODES[tag]+" · Adım O · CPU")
    for route in ["esri","sapanca"]:
        for mode,title in [("split","Dinamik CPU / GPU"),("baseline","Referans"),("orb","GPU eşleştirme"),("cuda","GPU eşleştirme ve akış")]:
            add(ROOT/"results/step_n"/mode/route,route,"auto_kf","Otomatik · "+title)
        add(ROOT/"results/step_m"/route,route,"auto_kf","Otomatik · İlk sürüm")
    for n in [3,5,7,10]:
        add(ROOT/"results/step_j"/f"n{n}","esri","sparse_kf",f"LightGlue · {n} karede bir")
    for name,tag in [("adaptive","adaptive_kf"),("orb","orb_kf"),("n3","sparse_kf"),("n7","sparse_kf")]:
        add(ROOT/"results/step_l"/name,"sapanca",tag,MODES.get(tag,"LightGlue · "+name[1:]+" karede bir"))
    for t in ("orb","sift"):
        add(ROOT/"results/step_g"/("v3_k_"+t+"_tiles"),"google",t,MODES[t]+" · E7")
    return entries


@lru_cache(maxsize=80)
def report(key):
    folder,route,tag=REGISTRY[key]
    rows=read(folder/"final_metrics.csv")
    summaries=read(folder/"final_summary.csv")
    summary=next((r for r in summaries if r["Yontem"].lower().startswith(tag.split("_")[0])), summaries[0])
    pts=[]
    for r in rows:
        def get(k):
            return r.get(tag+"_"+k)
        pts.append(dict(mode=get("mode"),src=get("source"),inliers=num(get("inliers")),
                        err=num(get("err_m")), lat=num(get("lat")), lon=num(get("lon")),
                        heading=num(get("heading_deg")), glat=num(r["gt_lat"]),glon=num(r["gt_lon"]),
                        gh=num(r.get("gt_heading_deg"))))
    gtp=ROUTES[route][1]/"ground_truth.csv"
    if gtp.is_file():
        src=[num(r.get("src_frame")) for r in read(gtp)]
        for p,v in zip(pts,src):
            p["vf"]=v
    profile=folder/"auto_ms.csv"
    stages={}
    if profile.exists():
        ms=read(profile)
        stages={k:round(sum(float(r[k]) for r in ms)/len(ms),2) for k in ms[0] if k not in ("frame","total")}
    return dict(frames=pts, fps=num(summary["FPS"]), stages=stages)


@lru_cache(maxsize=12)
def photos(route, sub="frames"):
    path=ROUTES[route][1]/sub
    return sorted([*path.glob("*.png"),*path.glob("*.jpg")])


@lru_cache(maxsize=4)
def valid_box(route):
    m=Image.open(ROUTES[route][1]/"valid_mask.png")
    x0,y0,x1,y1=m.getbbox()
    pad=40
    return max(0,x0-pad),max(0,y0-pad),min(m.width,x1+pad),min(m.height,y1+pad)


@lru_cache(maxsize=3)
def mapdata(path):
    with Image.open(path) as im:
        return im.convert("RGB"),im.tag_v2[33550],im.tag_v2[33922]


def jpeg(im):
    stream=BytesIO()
    im.save(stream,"JPEG",quality=88)
    return stream.getvalue()


# Same WGS84 projection as the evaluation harness.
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


def satellite(key,i):
    _,route,_=REGISTRY[key]
    im,sc,tp=mapdata(ROUTES[route][2])
    point=report(key)["frames"][i]
    x,y=_ll_to_utm_wgs84(point["glat"],point["glon"])
    x=round(tp[0]+(x-tp[3])/sc[0])
    y=round(tp[1]+(tp[4]-y)/sc[1])
    w=view(route)["w"]
    h=round(w*9/16)
    return jpeg(im.crop((x-w,y-h,x+w,y+h)).resize((800,450)))


@lru_cache(maxsize=1)
def environment():
    info=dict(python=sys.version.split()[0])
    try:
        import cv2
        info["opencv"]=cv2.__version__
    except Exception as e:
        info["opencv"]="yok ("+type(e).__name__+")"
    try:
        import torch
        info["torch"]=torch.__version__
        info["cuda"]=bool(torch.cuda.is_available())
        if info["cuda"]:
            info["gpu"]=torch.cuda.get_device_name(0)
            x=torch.ones(1024,device="cuda")
            info["cuda_test"]=float((x*2).sum().item())==2048.0
    except Exception as e:
        info["torch"]="yok ("+type(e).__name__+")"
    return info


DIAG = ROOT/"results/step_o"
VIS = WORK/"step_o"/"vis"


def diagnostics(route):
    """Step O findings for a real route: diagnostic table rows and match images."""
    rows=[]
    path=DIAG/"tani_ozet.csv"
    if path.is_file():
        rows=[r for r in read(path) if r.get("panel_rota")==route]
    images=sorted(p.name for p in VIS.glob(route.split("_")[0]+"_*.jpg")) if VIS.is_dir() else []
    return dict(rows=rows, images=images)


def run(folder,cmd,meta):
    try:
        env=dict(os.environ,TORCH_HOME=str(ROOT/".torch"),MPLBACKEND="Agg",OMP_NUM_THREADS="4",PYTHONIOENCODING="utf-8")
        with (folder/"run.log").open("w",encoding="utf8") as log:
            proc=subprocess.Popen(cmd, cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,encoding="utf8",errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            with LOCK:
                JOB["proc"]=proc
            for line in proc.stdout:
                log.write(line)
                log.flush()
                if "frame " in line and "comparisons" in line:
                    JOB["message"]="İşlenen kare · "+line.split("frame ")[1].split(":")[0]
            if proc.wait():
                raise RuntimeError("Deneme tamamlanamadı. Ayrıntılar yerel run.log dosyasında.")
        (folder/"done.json").write_text(json.dumps(meta),encoding="utf8")
        state,msg="done","Deneme tamamlandı"
    except Exception as e:
        state,msg="error",str(e)
    with LOCK:
        JOB.update(state=state,message=msg,proc=None)


def launch(options):
    route,tag,profile=options["route"],options["method"],options["profile"]
    limit=int(options["limit"])
    if route not in ROUTES or tag not in MODES or profile not in PROFILES or limit not in (0,3,30,100):
        raise ValueError("Geçersiz test seçimi")
    _,ds,mp=ROUTES[route]
    if not mp.exists() or not photos(route):
        raise ValueError("Yerel görüntü veya harita eksik.")
    with LOCK:
        if JOB["state"]=="running":
            raise ValueError("Başka bir deneme sürüyor.")
        folder=HISTORY/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder.mkdir()
        cmd=[sys.executable,"-u","uav_final_pipeline_v2.py","--dataset",str(ds),"--map",str(mp),
             "--runs",tag,"--search","tiles","--out",str(folder),"--blind","none","--limit",str(limit)]
        if route.startswith("dji"):
            cmd+=["--alt-source","sensors","--sift-scale","auto"]
        cmd+=EXTRA.get(route,[])
        if tag=="auto_kf":
            cmd+=["--profile","--cuda-vision",profile]
            if profile!="off":
                cmd+=["--reuse-color"]
        title=datetime.now().strftime("%d.%m %H.%M")+" · "+MODES[tag]
        if tag=="auto_kf":
            title+=" · "+PROFILES[profile]
        title+=f" · {min(limit or len(photos(route)),len(photos(route)))} kare"
        meta=dict(route=route,method=tag,profile=profile,limit=limit,title=title)
        JOB.update(state="running",message="Veri ve harita hazırlanıyor",route=route,title=title,proc=None)
        threading.Thread(target=run,args=(folder,cmd,meta),daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self, data, mime="application/json", code=200):
        if not isinstance(data,bytes):
            data=json.dumps(data,allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host")!=HOST:
            return self.send({},code=403)
        u=urlsplit(self.path)
        try:
            if u.path=="/":
                html=Path(__file__).with_name("index.html").read_text(encoding="utf8")
                return self.send(html.replace("__TOKEN__",TOKEN).encode(),"text/html; charset=utf-8")
            if u.path=="/catalog":
                return self.send(dict(items=catalog(),routes={k:v[0] for k,v in ROUTES.items()},groups=GROUPS,
                                      views={k:view(k) for k in ROUTES},methods=MODES,profiles=PROFILES))
            if u.path=="/env":
                return self.send(environment())
            if u.path=="/diag":
                route=parse_qs(u.query)["route"][0]
                if route not in ROUTES:
                    raise KeyError(route)
                return self.send(diagnostics(route))
            if u.path=="/diagimg":
                q0=parse_qs(u.query); name=q0["name"][0]
                if "/" in name or "\\" in name or not name.endswith(".jpg"):
                    raise KeyError(name)
                return self.send((VIS/name).read_bytes(),"image/jpeg")
            if u.path=="/job":
                with LOCK:
                    return self.send({k:v for k,v in JOB.items() if k!="proc"})
            q=parse_qs(u.query)
            key=q["id"][0]
            folder,route,_=REGISTRY[key]
            if u.path=="/report":
                return self.send(report(key))
            if u.path=="/csv":
                return self.send((folder/"final_metrics.csv").read_bytes(),"text/csv; charset=utf-8")
            i=int(q["i"][0])
            if not 0<=i<len(report(key)["frames"]):
                raise IndexError()
            if u.path=="/sat":
                return self.send(satellite(key,i),"image/jpeg")
            if u.path=="/photo":
                kind=q.get("kind",["frames"])[0]
                if kind=="orig" and photos(route,"orig"):
                    src=photos(route,"orig")[i]
                else:
                    src=photos(route)[i]
                with Image.open(src) as im:
                    if kind!="orig" and view(route)["kind"]=="ipm":
                        im=im.crop(valid_box(route))
                    im.thumbnail((960,540))
                    return self.send(jpeg(im.convert("RGB")),"image/jpeg")
        except (BrokenPipeError,ConnectionResetError):
            return
        except (KeyError,IndexError,OSError,ValueError):
            pass
        self.send({"error":"Kayıt bulunamadı"},code=404)

    def do_POST(self):
        if (self.headers.get("Host")!=HOST or self.headers.get("Origin")!="http://"+HOST
                or self.headers.get("X-Panel")!=TOKEN):
            return self.send({},code=403)
        try:
            if self.path=="/stop":
                with LOCK:
                    proc=JOB.get("proc")
                    if proc and proc.poll() is None:
                        proc.terminate()
            elif self.path=="/run":
                size=int(self.headers["Content-Length"])
                if not 0<size<1500:
                    raise ValueError("İstek boyutu geçersiz")
                launch(json.loads(self.rfile.read(size)))
            else:
                return self.send({},code=404)
            self.send({"ok":True})
        except (ValueError,KeyError,TypeError,OSError) as e:
            self.send({"error":str(e)},code=400)


if __name__=="__main__":
    server=ThreadingHTTPServer(("127.0.0.1",8765), Handler)
    HOST="127.0.0.1:8765"
    print("http://"+HOST,flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open("http://"+HOST)
    server.serve_forever()
