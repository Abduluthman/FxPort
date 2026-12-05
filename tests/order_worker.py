"""Explicit synthetic process-crash probe; no external network or original data."""
from pathlib import Path
import json,sys,os,socket
from dataclasses import asdict
from tests.worker_diagnostics import phase
phase('python_ready')
from app import create_app
import orders
phase('imports_ready')


def denied(*args,**kwargs):raise RuntimeError('Network forbidden in order crash worker')


if __name__=='__main__':
    socket.socket.connect=denied;socket.socket.connect_ex=denied;socket.create_connection=denied;socket.getaddrinfo=denied
    config=json.loads(Path(sys.argv[1]).read_text())
    assert config['TESTING'] is True and config['ESIM_PROVIDER_MODE']=='fixture'
    assert config['SQLALCHEMY_DATABASE_URI'].endswith('/synthetic.db')
    app=create_app(config)
    phase('app_ready')
    with app.app_context():
        work=orders.claim()
        result=app.extensions['esim_provider'].create(work['reference'],work['snapshot'])
        phase('provider_accepted')
        Path(sys.argv[2]).write_text(json.dumps(asdict(result)))
        os._exit(73)
