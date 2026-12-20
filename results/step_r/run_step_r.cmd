@echo off
rem Step R: footprint rule from map-to-map matching with ALIKED + LightGlue on the GPU.
cd /d "%~dp0..\.."
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set EM=maps_alt\kampus_esri_utm35n.tif
set GM=..\uav_final\uav_final\sakarya_kampus_ref.tif
set OUT=lg_scratch\step_r\win
if not exist %OUT% mkdir %OUT%
%PY% -u -c "import torch,cv2;print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-', cv2.__version__)" > %OUT%\env.log 2>&1
%PY% -u tools\step_r_footprint_sweep.py --map-a %EM% --map-b %GM% --matcher aliked --out %OUT%\aliked_esri_google.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_r_footprint_sweep.py --map-a %GM% --map-b %EM% --matcher aliked --out %OUT%\aliked_google_esri.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_r_footprint_sweep.py --map-a %EM% --map-b %GM% --matcher aliked --heading-err-deg 15 --out %OUT%\aliked_esri_google_yon15.csv >> %OUT%\run.log 2>&1
echo bitti > %OUT%\BITTI.txt
