@echo off
rem Step Q re-run: footprint-centred window and the GNSS-free temporal consistency check (--consensus).
cd /d "%~dp0..\.."
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set OUT=lg_scratch\step_q\cons_win
if not exist %OUT% mkdir %OUT%
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --start-offset-m 0 --out %OUT%\dji0022_ipm_harita_esri_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --start-offset-m 20 --out %OUT%\dji0022_ipm_harita_esri_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --start-offset-m 0 --out %OUT%\dji0022_ipm_harita_google_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0022_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --start-offset-m 20 --out %OUT%\dji0022_ipm_harita_google_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --start-offset-m 0 --out %OUT%\dji0018_ipm_harita_esri_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --start-offset-m 20 --out %OUT%\dji0018_ipm_harita_esri_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --start-offset-m 0 --out %OUT%\dji0018_ipm_harita_google_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\step_q\pozitif\dji0018_ipm_harita --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --start-offset-m 20 --out %OUT%\dji0018_ipm_harita_google_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_aliked_cons_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_aliked_cons_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_aliked_cons_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_aliked_cons_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_aliked_cons_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_aliked_cons_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_aliked_cons_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_aliked_cons_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_aliked_cons_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --window foot --consensus --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_aliked_cons_c3_o20.csv >> %OUT%\run.log 2>&1
echo bitti > %OUT%\BITTI.txt
call "%~dp0..\step_r\run_step_r2.cmd"
