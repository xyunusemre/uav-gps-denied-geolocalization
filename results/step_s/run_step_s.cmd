@echo off
rem Step S: blind initial-fix footprint sweep (GPU).
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set EM=maps_alt\kampus_esri_utm35n.tif
set GM=..\uav_final\uav_final\sakarya_kampus_ref.tif
set OUT=lg_scratch\step_s
if not exist %OUT% mkdir %OUT%
%PY% -u tools\step_s_blind_sweep.py --map-a %EM% --map-b %GM% --widths 200 --points 3 --out %OUT%\smoke.csv > %OUT%\smoke.log 2>&1
if errorlevel 1 goto end
%PY% -u tools\step_s_blind_sweep.py --map-a %EM% --map-b %GM% --aspect 0.5625 --heading-err-deg 10 --out %OUT%\aliked_esri_google_169_yon10.csv > %OUT%\run_169.log 2>&1
%PY% -u tools\step_s_blind_sweep.py --map-a %EM% --map-b %GM% --out %OUT%\aliked_esri_google_kare.csv > %OUT%\run_kare.log 2>&1
:end
echo bitti > %OUT%\BITTI.txt
