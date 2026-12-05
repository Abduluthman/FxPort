"""Measure verification-host startup without opening an app, database or provider."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


def measure(root, parallel, mode):
    code = "import time,json; t=time.monotonic(); "
    if mode == 'import_app':
        code += "import app; "
    code += "print(json.dumps({'import_ms':round((time.monotonic()-t)*1000,2)}))"
    started = time.monotonic()
    workers = []
    results = []
    try:
        for _ in range(parallel):
            workers.append(subprocess.Popen([sys.executable, '-c', code], cwd=root,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        for worker in workers:
            try:
                stdout, _ = worker.communicate(timeout=max(.01, 20-(time.monotonic()-started)))
                parsed = json.loads(stdout) if worker.returncode == 0 else {}
                results.append({'exit_code': worker.returncode, 'import_ms': parsed.get('import_ms'), 'timeout': False})
            except subprocess.TimeoutExpired:
                results.append({'exit_code': None, 'import_ms': None, 'timeout': True})
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
            worker.communicate()
    return {'mode': mode, 'parallel': parallel, 'elapsed_ms': round((time.monotonic()-started)*1000,2), 'workers': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    samples = [measure(root, 1, mode) for mode in ('interpreter', 'import_app') for _ in range(3)]
    samples.append(measure(root, 4, 'import_app'))
    supported = sys.platform == 'win32' and sys.version_info[:2] == (3, 12) and platform.machine().lower() in ('amd64', 'x86_64')
    ready = supported and all(s['elapsed_ms'] < 20000 and all(w['exit_code'] == 0 and not w['timeout'] for w in s['workers']) for s in samples)
    report = {'status': 'ready' if ready else ('investigate' if supported else 'unsupported'), 'python': platform.python_version(),
              'platform': platform.system(), 'machine': platform.machine(), 'logical_cpus': os.cpu_count(), 'samples': samples,
              'scope': 'Import-only diagnostic. Does not replace actual worker/factory/race/crash tests or prove production capacity.',
              'conditions': 'Single verification workload; no concurrent browser/performance/load probe. Original test deadlines unchanged.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'status': report['status'], 'samples': len(samples), 'output': str(args.output)}))
    return 0 if ready else 1


if __name__ == '__main__':
    raise SystemExit(main())
