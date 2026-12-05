"""Safe phase telemetry for synthetic subprocess fixtures only."""
import json
import os
import sys
import time
from pathlib import Path

_started = time.monotonic()
_phases = {'python_ready', 'imports_ready', 'app_ready', 'race_ready', 'transaction_flushed', 'provider_accepted'}


def phase(name):
    if name not in _phases:
        raise ValueError('Unknown synthetic worker phase')
    line = json.dumps({'event': 'synthetic_worker_phase', 'phase': name,
                       'elapsed_ms': round((time.monotonic() - _started) * 1000, 2),
                       'pid': os.getpid()})
    print(line, file=sys.stderr, flush=True)
    # Keep startup evidence even if a parent test fails before reading its pipes.
    destination = os.environ.get('FXPORT_WORKER_DIAGNOSTICS_ROOT')
    if destination:
        root = Path(destination)
        root.mkdir(parents=True, exist_ok=True)
        with (root / f'worker-{os.getpid()}.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(line + '\n')
