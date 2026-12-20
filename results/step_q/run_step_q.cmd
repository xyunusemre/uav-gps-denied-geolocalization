@echo off
rem Step Q: GPS outage test on DJI 0022/0018 ground-plane datasets (VO only, ORB relock, ALIKED+LightGlue relock).
rem Started from Explorer; writes logs and CSVs next to this file.
cd /d "%~dp0..\.."
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set OUT=lg_scratch\step_q\win
if not exist %OUT% mkdir %OUT%
%PY% -u -c "import torch;print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-')" > %OUT%\env.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_none_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_none_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_none_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_none_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_orb_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_orb_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_orb_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_orb_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_esri_aliked_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_esri_aliked_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_orb_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_orb_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_orb_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_orb_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 0 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 0 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 3 --start-offset-m 0 --out %OUT%\dji0022_ipm_google_aliked_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0022_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 3 --start-offset-m 20 --out %OUT%\dji0022_ipm_google_aliked_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_none_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_none_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_none_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock none --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_none_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_orb_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_orb_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_orb_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock orb --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_orb_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_esri_aliked_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "maps_alt\kampus_esri_utm35n.tif" --relock aliked --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_esri_aliked_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_orb_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_orb_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_orb_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock orb --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_orb_c3_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 0 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_aliked_c0_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 0 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_aliked_c0_o20.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 3 --start-offset-m 0 --out %OUT%\dji0018_ipm_google_aliked_c3_o0.csv >> %OUT%\run.log 2>&1
%PY% -u tools\step_q_outage.py lg_scratch\real\dji0018_ipm --map "..\uav_final\uav_final\sakarya_kampus_ref.tif" --relock aliked --calib-s 3 --start-offset-m 20 --out %OUT%\dji0018_ipm_google_aliked_c3_o20.csv >> %OUT%\run.log 2>&1
echo bitti > %OUT%\BITTI.txt
