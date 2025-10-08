# wrf_runs - Reflexion-driven WRF namelist parameter optimization (typhoon-focused)

This module integrates the Reflexion-style workflow into WRF experiments for typhoon research.
It keeps memory as textual reflections (consistent with the original repo's approach).

Files:
- memory.py: SimpleMemory storing list of string reflections with save/load.
- executor.py: Generate namelist.input and optionally run real WRF (real.exe + wrf.exe).
  - To run real WRF, set `wrf_bin_dir` to the directory containing `real.exe` and `wrf.exe` and
    call Manager.run_optimization(..., dry_run=False).
  - Ensure your run directory contains required initial and boundary files (met_em*, input files).
- evaluator.py: Evaluate wrfout against an observation CSV of typhoon track/intensity.
  - Observation CSV must have columns: time (ISO8601), lat, lon, wind (optional)
  - Evaluation returns metrics: track_mean_km, track_rmse_km, intensity_rmse_m_s, matches
- reflexion_agent.py: Generates textual reflections and heuristic parameter proposals based on metrics.
- manager.py: Orchestrator that runs experiments, evaluates, reflects, updates memory, and logs to runs.jsonl

Important notes to run real WRF:
1. This code **does not** prepare all WPS/WRF input files automatically. You must prepare the run directory
   with necessary files (geogrid/met_em/wps outputs, initial/bdy files) before invoking real.exe/wrf.exe.
2. Set `wrf_bin_dir` in `run_experiments.py` to your WRF binary location.
3. The evaluator expects typical WRF output variables (U10, V10, XLAT, XLONG, Times). If your WRF build
   uses different variable names, adapt `evaluator._read_model_track` accordingly.

Example usage (simulation mode):
```bash
cd reflexion-main/wrf_runs
python run_experiments.py
```

To run with real WRF (example):
```python
mgr = Manager(wrf_base_dir='.', base_namelist='namelist.input', wrf_bin_dir='/opt/wrf/bin')
mgr.run_optimization(start_params, workdir, obs_csv='obs.csv', iterations=5, dry_run=False, nproc=16)
```

Observation CSV format:
time,lat,lon,wind
2020-09-01T00:00:00,22.3,125.1,40.0
2020-09-01T06:00:00,23.0,124.5,42.1
...

