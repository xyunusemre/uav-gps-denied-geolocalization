@echo off
rem Step R, part 2: frame-shaped footprints (16:9 video, 4:3 photo) with a +-10 deg heading error.
cd /d "%~dp0..\.."
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set EM=maps_alt\kampus_esri_utm35n.tif
set GM=..\uav_final\uav_final\sakarya_kampus_ref.tif
set OUT=lg_scratch\step_r\win
if not exist %OUT% mkdir %OUT%
%PY% -u tools\step_r_footprint_sweep.py --map-a %EM% --map-b %GM% --matcher aliked --aspect 0.5625 --heading-err-deg 10 --out %OUT%\aliked_esri_google_169_yon10.csv >> %OUT%\run2.log 2>&1
%PY% -u tools\step_r_footprint_sweep.py --map-a %EM% --map-b %GM% --matcher aliked --aspect 0.75 --heading-err-deg 10 --out %OUT%\aliked_esri_google_43_yon10.csv >> %OUT%\run2.log 2>&1
%PY% -u tools\step_r_footprint_sweep.py --map-a %GM% --map-b %EM% --matcher aliked --aspect 0.5625 --heading-err-deg 10 --out %OUT%\aliked_google_esri_169_yon10.csv >> %OUT%\run2.log 2>&1
echo bitti > %OUT%\BITTI2.txt
