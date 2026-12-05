"""Synthetic subprocess probe: no HTTP/provider code or original storage."""
import json
import os
from pathlib import Path
import socket
import sys
import time
from tests.worker_diagnostics import phase
phase('python_ready')
from app import create_app
from money import atomic,credit
phase('imports_ready')


def denied(*args,**kwargs):
    raise RuntimeError('Network forbidden in financial worker')


if __name__=='__main__':
    socket.socket.connect=denied
    socket.create_connection=denied
    socket.getaddrinfo=denied
    config=json.loads(Path(sys.argv[1]).read_text())
    assert config['TESTING'] is True
    assert config['SQLALCHEMY_DATABASE_URI'].endswith('/synthetic.db')
    app=create_app(config)
    phase('app_ready')
    if len(sys.argv) > 4:
        gate=Path(sys.argv[4])
        (gate/('ready-'+str(os.getpid()))).touch()
        phase('race_ready')
        deadline=time.monotonic()+15
        while not (gate/'go').exists():
            if time.monotonic()>deadline:
                raise RuntimeError('Process race gate timed out')
            time.sleep(0.01)
    with app.app_context(),atomic() as session:
        credit(session,int(sys.argv[3]),1000,'NGN','process-operation')
        session.flush()
        phase('transaction_flushed')
        if sys.argv[2]=='crash':
            os._exit(73)
