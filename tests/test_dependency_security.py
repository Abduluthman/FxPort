"""Regression for the reviewed Windows serving and legacy-ciphertext boundaries."""
import base64
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import quote

from cryptography.fernet import Fernet
import pytest
from werkzeug.security import safe_join


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows/NTFS device-path boundary')
@pytest.mark.parametrize('name', ['NUL:', 'CON:', 'AUX:', 'PRN:', 'COM1:', 'LPT1:'])
def test_windows_device_ads_is_rejected_before_filesystem_access(app, monkeypatch, name):
    # On affected Werkzeug this assertion fails before any device path is accessed.
    assert safe_join('static', name) is None
    import werkzeug.utils
    original = werkzeug.utils.os.path.isfile
    def guarded(path):
        if str(path).replace('\\', '/').rsplit('/', 1)[-1].upper() == name:
            pytest.fail('A rejected device path reached the filesystem')
        return original(path)
    def no_send(*args, **kwargs):
        pytest.fail('A rejected device path reached the file sender')
    monkeypatch.setattr(werkzeug.utils.os.path, 'isfile', guarded)
    monkeypatch.setattr(werkzeug.utils, 'send_file', no_send)
    assert app.test_client().get('/static/' + quote(name, safe=':')).status_code == 404


def test_ordinary_static_asset_is_still_served(app):
    response = app.test_client().get('/static/design/logos/favicon-32.svg')
    assert response.status_code == 200
    assert response.mimetype == 'image/svg+xml'
    response.close()


def test_existing_fernet_ciphertext_remains_readable_without_key_rotation():
    fixture = json.loads((Path(__file__).parent / 'fixtures/synthetic-fernet-46.json').read_text())
    # Public deterministic fixture key, never an application or retained-data key.
    key = base64.urlsafe_b64encode(hashlib.sha256(b'FxPort synthetic compatibility fixture').digest())
    assert fixture['producer'] == 'cryptography 46.0.5'
    assert Fernet(key).decrypt(fixture['ciphertext'].encode()).decode() == fixture['plaintext']
