import os
import shutil
import subprocess
from pathlib import Path
import datetime
import re

class Executor:
    """
    Generates namelist.input from a template or a provided real namelist file.
    Can invoke real WRF if dry_run is False. For real WRF runs, you must configure
    wrf_bin_dir (where real.exe / wrf.exe live) and optional mpirun command.
    """
    def __init__(self, wrf_base_dir: str, base_namelist_path: str = None,
                 wrf_bin_dir: str = None, mpirun_cmd: str = "mpirun -np {n}"):
        self.wrf_base_dir = Path(wrf_base_dir)
        self.base_namelist_path = Path(base_namelist_path) if base_namelist_path else None
        self.wrf_bin_dir = Path(wrf_bin_dir) if wrf_bin_dir else None
        self.mpirun_cmd = mpirun_cmd

    def generate_namelist(self, params: dict, out_dir: str) -> str:
        os.makedirs(out_dir, exist_ok=True)
        if self.base_namelist_path and self.base_namelist_path.exists():
            with open(self.base_namelist_path, "r", encoding="utf-8") as f:
                content = f.read()
        else:
            # Minimal template; users typically provide a real namelist.input
            content = """&physics
 mp_physics = 3,
 ra_lw_physics = 1,
 ra_sw_physics = 1,
/
&dynamics
 time_step = 90,
/
"""
        # naive replacement: for keys like "physics:mp_physics" -> replace mp_physics
        for composite_key, val in params.items():
            if ":" in composite_key:
                section, key = composite_key.split(":", 1)
                pattern = rf"({key}\s*=\s*)([^,\\n]+)"
                content, nsub = re.subn(pattern, rf"\\1{val}", content)
                if nsub == 0:
                    # If not found, try to insert into the section
                    sec_pat = rf"(&{section}.*?/)"  # non-greedy would be better but ok for template
                    m = re.search(sec_pat, content, flags=re.S)
                    if m:
                        sec = m.group(1)
                        new_sec = sec.rstrip("/") + f" {key} = {val},\n/"
                        content = content.replace(sec, new_sec)
            else:
                content = content.replace(composite_key, str(val))
        out_path = Path(out_dir) / "namelist.input"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(content)
        return str(out_path)

    def run_wrf(self, run_dir: str, dry_run: bool = True, nproc: int = 4, timeout: int = 3600):
        run_dir = Path(run_dir)
        if dry_run:
            # Simulate by creating a small text file that evaluator can detect.
            sim_path = run_dir / "wrfout_simulated.txt"
            with open(sim_path, "w", encoding='utf-8') as f:
                f.write(f\"SIMULATED WRF OUTPUT - run at {datetime.datetime.utcnow().isoformat()}\\n\")
            return str(sim_path)

        # For real runs, ensure namelist exists in run_dir and call real.exe then wrf.exe
        namelist = run_dir / "namelist.input"
        if not namelist.exists():
            raise FileNotFoundError(f\"namelist.input not found in {run_dir}\")

        # Copy necessary input files (this is left to user to prepare: initial conditions, met_em*, etc)
        # Here we assume the run_dir is already prepared with all required WRF inputs.
        # Construct commands: call real.exe to produce wrfinput/wrfbdy, then wrf.exe
        if not self.wrf_bin_dir or not self.wrf_bin_dir.exists():
            raise ValueError(\"wrf_bin_dir not set or does not exist; cannot run real WRF.\")
        real_exe = self.wrf_bin_dir / "real.exe"
        wrf_exe = self.wrf_bin_dir / "wrf.exe"
        if not real_exe.exists() or not wrf_exe.exists():
            raise FileNotFoundError(\"real.exe or wrf.exe not found in wrf_bin_dir.\")

        env = os.environ.copy()
        # run real.exe
        cmd_real = f\"{self.mpirun_cmd.format(n=nproc)} {str(real_exe)}\"
        cmd_wrf = f\"{self.mpirun_cmd.format(n=nproc)} {str(wrf_exe)}\"

        # Use subprocess to run; capture output to log files
        with open(run_dir / 'real.log', 'w', encoding='utf-8') as rlog, open(run_dir / 'wrf.log', 'w', encoding='utf-8') as wlog:
            p1 = subprocess.Popen(cmd_real.split(), cwd=run_dir, stdout=rlog, stderr=rlog, env=env)
            try:
                p1.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                p1.kill()
                raise RuntimeError('real.exe timed out')
            p2 = subprocess.Popen(cmd_wrf.split(), cwd=run_dir, stdout=wlog, stderr=wlog, env=env)
            try:
                p2.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                p2.kill()
                raise RuntimeError('wrf.exe timed out')

        # Find resulting wrfout file(s) in run_dir (pattern wrfout*)
        for fn in run_dir.iterdir():
            if fn.name.startswith('wrfout'):
                return str(fn)
        # If not found, raise
        raise FileNotFoundError('No wrfout file produced in run_dir (check real/wrf logs)')
