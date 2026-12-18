"""Open the local panel or reuse its existing loopback server."""
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
from urllib.error import URLError
import subprocess
import sys
import webbrowser

root = Path(__file__).resolve().parents[1]
url = "http://127.0.0.1:8765/"
try:
    with build_opener(ProxyHandler({})).open(url, timeout=2) as res:
        if "Görsel konum laboratuvarı" not in res.read().decode("utf8"):
            raise SystemExit("8765 numaralı bağlantı noktası başka bir uygulamada.")
except URLError:
    print("Panel açıkken bu pencereyi kapatmayın. Kapatmak için Ctrl+C.")
    raise SystemExit(subprocess.call([sys.executable, "panel/server.py"], cwd=root))
else:
    webbrowser.open(url)
