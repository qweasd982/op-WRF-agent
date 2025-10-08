import os, json, time
from .memory import SimpleMemory
from .executor import Executor
from .evaluator import Evaluator
from .reflexion_agent import ReflexionAgent

def write_jsonl(path, records, append=True):
    mode = 'a' if append else 'w'
    with open(path, mode, encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\\n")

class Manager:
    """
    Manager orchestrates runs in the reflexion style used by the original repo:
    - run -> evaluate -> reflect -> update memory -> propose -> next run
    Memory is a list of textual reflections consistent with the original repository.
    """
    def __init__(self, wrf_base_dir: str, base_namelist: str = None, wrf_bin_dir: str = None):
        self.memory = SimpleMemory()
        self.executor = Executor(wrf_base_dir, base_namelist, wrf_bin_dir)
        self.evaluator = None  # created per-evaluation with obs CSV
        self.reflexion = ReflexionAgent()
        self.run_history = []

    def single_trial(self, params: dict, workdir: str, obs_csv: str = None, dry_run: bool = True, nproc: int = 4):
        run_id = len(self.run_history) + 1
        rd = os.path.join(workdir, f"run_{run_id}")
        os.makedirs(rd, exist_ok=True)
        namelist_path = self.executor.generate_namelist(params, rd)
        wrf_output = self.executor.run_wrf(rd, dry_run=dry_run, nproc=nproc)
        # Evaluate using real observations if provided
        self.evaluator = Evaluator(obs_csv) if obs_csv else Evaluator(None)
        eval_info = self.evaluator.evaluate(wrf_output)
        reflection = self.reflexion.analyze(eval_info)
        proposal = self.reflexion.propose(reflection)
        # Append reflection to memory (as in original repo)
        self.memory.append(reflection)
        record = {
            'id': run_id,
            'params': params,
            'namelist': namelist_path,
            'wrf_output': wrf_output,
            'eval': eval_info,
            'reflection': reflection,
            'proposal': proposal,
            'memory': self.memory.all(),
            'timestamp': time.time()
        }
        self.run_history.append(record)
        # Persist one-line JSONL log similar to original repo
        logpath = os.path.join(workdir, 'runs.jsonl')
        write_jsonl(logpath, [record], append=True)
        return record

    def run_optimization(self, start_params: dict, workdir: str, obs_csv: str = None, iterations: int = 5, dry_run: bool = True, nproc: int = 4):
        current = start_params.copy()
        for i in range(iterations):
            rec = self.single_trial(current, workdir, obs_csv=obs_csv, dry_run=dry_run, nproc=nproc)
            # update current params with proposals (override)
            for k, v in rec['proposal'].items():
                current[k] = v
        return self.run_history
