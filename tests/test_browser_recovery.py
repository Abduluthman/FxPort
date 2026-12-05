"""Execute real shared client code with explicit no-network fetch doubles."""
from pathlib import Path
import subprocess


def test_client_deadlines_csrf_reauthentication_and_duplicate_guard():
    result=subprocess.run(['node','--test',str(Path(__file__).with_name('browser_request_recovery.test.cjs'))],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
