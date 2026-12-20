@echo off
rem Step Q positive control: canvases rendered from the Esri map at the GNSS track (not drone images).
rem Esri reference = same imagery; Google reference = different imagery of the same place.
cd /d "%~dp0..\.."
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set OUT=lg_scratch\step_q\pozitif_win
if not exist %OUT% mkdir %OUT%
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --start-offset-m 0 --out %OUT%\dji0022_ipm_harita_esri_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --start-offset-m 20 --out %OUT%\dji0022_ipm_harita_esri_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --start-offset-m 0 --out %OUT%\dji0022_ipm_harita_google_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --start-offset-m 20 --out %OUT%\dji0022_ipm_harita_google_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --start-offset-m 0 --out %OUT%\dji0018_ipm_harita_esri_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --start-offset-m 20 --out %OUT%\dji0018_ipm_harita_esri_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --start-offset-m 0 --out %OUT%\dji0018_ipm_harita_google_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --start-offset-m 20 --out %OUT%\dji0018_ipm_harita_google_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
echo bitti > %OUT%\BITTI.txt
