@echo off
rem Step T: labelled frames with the query shrunk further than the tiles (scale match), top-5 candidates.
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set UAV=%USERPROFILE%\Downloads\UAV\UAV
%PY% -u tools\step_p_blind_search.py --queries lg_scratch\step_t\queries_t0.csv --map "%UAV%\maps\campus.png" --meta "%UAV%\maps\campus_meta.json" --qproc 320 --topk 5 --out lg_scratch\step_t\aliked_t1200_q320_topk > lg_scratch\step_t\run_q320.log 2>&1
%PY% -u tools\step_p_blind_search.py --queries lg_scratch\step_t\queries_t0.csv --map "%UAV%\maps\campus.png" --meta "%UAV%\maps\campus_meta.json" --qproc 448 --topk 5 --out lg_scratch\step_t\aliked_t1200_q448_topk > lg_scratch\step_t\run_q448.log 2>&1
echo bitti > lg_scratch\step_t\BITTI_qproc.txt
