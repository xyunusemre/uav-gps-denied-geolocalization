@echo off
rem Step T: the 29 labelled frames with finer tiles and frames (proc 960), top-5 candidates.
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set UAV=%USERPROFILE%\Downloads\UAV\UAV
%PY% -u tools\step_p_blind_search.py --queries lg_scratch\step_t\queries_t0.csv --map "%UAV%\maps\campus.png" --meta "%UAV%\maps\campus_meta.json" --proc 960 --topk 5 --out lg_scratch\step_t\aliked_t1200_p960_topk > lg_scratch\step_t\run_p960.log 2>&1
echo bitti > lg_scratch\step_t\BITTI_p960.txt
