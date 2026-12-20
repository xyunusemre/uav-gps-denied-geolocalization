@echo off
rem Step S on real DJI ground-plane canvases: blind initial fix over the whole map (GPU).
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set EM=maps_alt\kampus_esri_utm35n.tif
set GM=..\uav_final\uav_final\sakarya_kampus_ref.tif
set OUT=lg_scratch\step_s\real
if not exist %OUT% mkdir %OUT%
%PY% -u tools\step_s_real_blind.py lg_scratch\real\dji0022_ipm --map %EM% --out %OUT%\dji0022_ipm_esri.csv > %OUT%\dji0022_ipm_esri.log 2>&1
%PY% -u tools\step_s_real_blind.py lg_scratch\real\dji0022_ipm --map %GM% --out %OUT%\dji0022_ipm_google.csv > %OUT%\dji0022_ipm_google.log 2>&1
%PY% -u tools\step_s_real_blind.py lg_scratch\real\dji0018_ipm --map %EM% --out %OUT%\dji0018_ipm_esri.csv > %OUT%\dji0018_ipm_esri.log 2>&1
%PY% -u tools\step_s_real_blind.py lg_scratch\real\dji0018_ipm --map %GM% --out %OUT%\dji0018_ipm_google.csv > %OUT%\dji0018_ipm_google.log 2>&1
%PY% -u tools\step_s_real_blind.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map %GM% --out %OUT%\dji0022_ipm_harita_google.csv > %OUT%\dji0022_ipm_harita_google.log 2>&1
echo bitti > %OUT%\BITTI.txt
