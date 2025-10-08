import os, json
from wrf_runs.manager import Manager

def main():
    basedir = os.path.abspath(os.path.dirname(__file__))
    workdir = os.path.join(basedir, "experiments")
    os.makedirs(workdir, exist_ok=True)

    # CONFIGURE: path to your real WRF executables directory (where real.exe and wrf.exe live)
    wrf_bin_dir = "/path/to/your/wrf/bin"  # <-- UPDATE this to your environment
    base_namelist = None  # or path to a prepared namelist.input you want to use as template
    mgr = Manager(wrf_base_dir=basedir, base_namelist=base_namelist, wrf_bin_dir=wrf_bin_dir)

    # obs_csv: path to observation CSV for the typhoon (columns: time, lat, lon, wind (optional))
    obs_csv = os.path.join(basedir, "observations_example.csv")  # replace with your obs

    # Starting namelist parameters (section:key -> value)
    start = {
        "physics:mp_physics": 3,
        "physics:cu_physics": 1,
        "dynamics:time_step": 90
    }

    # iterations: number of sequential runs where each run's proposal overrides parameters for next run
    history = mgr.run_optimization(start, workdir, obs_csv=obs_csv, iterations=4, dry_run=True, nproc=4)
    print("=== Run History ===")
    for h in history:
        print(json.dumps(h, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
