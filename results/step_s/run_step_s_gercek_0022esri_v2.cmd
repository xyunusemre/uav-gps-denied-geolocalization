@echo off
rem Step S on real frames: 0022 with Esri again, with the low-bar track check (script updated after the first run).
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set OUT=lg_scratch\step_s\real
%PY% -u tools\step_s_real_blind.py lg_scratch\real\dji0022_ipm --map maps_alt\kampus_esri_utm35n.tif --out %OUT%\dji0022_ipm_esri_v2.csv > %OUT%\dji0022_ipm_esri_v2.log 2>&1
echo bitti > %OUT%\BITTI_v2.txt
