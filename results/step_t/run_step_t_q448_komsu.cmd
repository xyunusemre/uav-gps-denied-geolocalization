@echo off
rem Step T: neighbours of the labelled frames with --qproc 448, for voting at that query size.
set TORCH_HOME=%CD%\.torch
set PYTHONIOENCODING=utf-8
set OMP_NUM_THREADS=4
set PY=".venv-lg\Scripts\python.exe"
set UAV=%USERPROFILE%\Downloads\UAV\UAV
%PY% -u tools\step_p_blind_search.py --queries lg_scratch\step_t\queries_t_komsu.csv --map "%UAV%\maps\campus.png" --meta "%UAV%\maps\campus_meta.json" --qproc 448 --topk 5 --out lg_scratch\step_t\aliked_t1200_q448_komsu > lg_scratch\step_t\run_q448_komsu.log 2>&1
echo bitti > lg_scratch\step_t\BITTI_q448_komsu.txt
