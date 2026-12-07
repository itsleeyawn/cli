"""
Security Testing - SWEN-777 - Tenzin

Vulnerability: session files store credentials in plain text with
world-readable permissions (CWE-732 / CWE-312).

`http --session=<file> --auth=user:pass ...` saves the username and password
(`auth.raw_auth`) and any `Authorization` header to a JSON file. Before the fix
the file was written with the process umask, usually 0644, so any other local
user could read the password. The fix in httpie/config.py writes session and
config files as 0600 (owner read/write only).
"""
import json
import os
import stat

import pytest

from httpie.compat import is_windows
from .utils import http, MockEnvironment

pytestmark = pytest.mark.skipif(
    is_windows, reason='POSIX file permissions only'
)

SECRET = 'S3cret-pass!'


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.fixture
def loose_umask():
    # Use the common default umask so the test does not depend on the machine.
    old = os.umask(0o022)
    yield
    os.umask(old)


def test_session_file_contains_plaintext_password(tmp_path):
    """Documents why the file permissions matter: the secret is stored as-is."""
    session = tmp_path / 'session.json'
    http('--offline', f'--session={session}', f'--auth=alice:{SECRET}',
         'example.org')

    data = json.loads(session.read_text())
    assert data['auth']['raw_auth'] == f'alice:{SECRET}'


def test_new_session_file_is_owner_only(tmp_path, loose_umask):
    session = tmp_path / 'session.json'
    http('--offline', f'--session={session}', f'--auth=alice:{SECRET}',
         'example.org')

    assert mode_of(session) == 0o600


def test_existing_world_readable_session_is_tightened(tmp_path, loose_umask):
    session = tmp_path / 'session.json'
    session.write_text('{}')
    os.chmod(session, 0o644)

    http('--offline', f'--session={session}', f'--auth=alice:{SECRET}',
         'example.org')

    assert mode_of(session) == 0o600
    assert SECRET in session.read_text()


def test_named_session_file_is_owner_only(tmp_path, loose_umask):
    # Named sessions live under <config dir>/sessions/<host>/<name>.json.
    env = MockEnvironment(config_dir=tmp_path / 'config',
                        create_temp_config_dir=False)
    http('--offline', '--session=team6', f'--auth=alice:{SECRET}',
         'example.org', env=env)

    session = tmp_path / 'config' / 'sessions' / 'example.org' / 'team6.json'
    assert mode_of(session) == 0o600