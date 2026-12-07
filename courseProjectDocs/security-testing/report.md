# Security Testing: HTTPie CLI

## Test scope and coverage

HTTPie is a Python command-line HTTP client. It has no web front end and no database, so web scanners and SQL injection tests do not apply. We tested the third-party packages HTTPie depends on, using `pip-audit` against the PyPA and OSV advisory databases. We also tested how HTTPie stores passwords in session files (`http --session`), using `bandit` and our own `pytest` tests.

Vulnerability types we targeted: known vulnerable components, TLS misconfiguration, and insecure storage of credentials.

## Vulnerability summary

| Title | Type | Severity | Recommended fix | Found by |
|---|---|---|---|---|
| Bundled CA store trusts a root with compromised intermediates (`certifi` 2026.7.22, GHSA-6q48-6c7w-9gw2) | Vulnerable component / TLS misconfiguration | High | Require `certifi>=2026.10.18` | Leon |
| Session files with saved passwords are readable by other users (`httpie/config.py`) | Misconfiguration / sensitive data exposure | Medium | Save session and config files as `0600` (owner only) | Tenzin |

`requests` uses the `certifi` CA store for every HTTPS request HTTPie makes. An attacker with one of the leaked keys can make a valid certificate for any host and intercept HTTPS traffic.

`http --session=s.json --auth=user:pass` saves the password in plain text in the session file. The file was created as `-rw-r--r--`, so any other user on the same machine could read it. It is Medium because the attacker needs access to the machine.

## Execution and results

1. Ran `pip-audit` on the project venv. It reported 43 vulnerabilities in 7 packages. `certifi` is the only affected package that HTTPie uses at runtime.
2. Fixed it: added `certifi>=2026.10.18` to `install_requires` in `setup.cfg` and upgraded `certifi` in the venv.
3. Re-ran `pip-audit`. `certifi` is no longer reported.
4. Ran `bandit -r httpie`: 33 Low, 0 Medium, 0 High. It did not catch the session file issue.
5. Wrote `tests/test_security_session_permissions.py` (4 tests). Before the fix, 3 of them failed because the session file was not `0600`.
6. Fixed `BaseConfigDict.save()` in `httpie/config.py` to save the file as `0600`. All 4 tests pass (skipped on Windows).

No scan failed. Unexpected behavior: HTTPie already makes the session folder private (`0700`), but not the file inside it.

## Group contributions

**Leon**

- Ran pip-audit, found and fixed the `certifi` vulnerability
- README and report

**Tenzin**

- Found and fixed the session file permissions issue in `httpie/config.py`
- Ran bandit and wrote `tests/test_security_session_permissions.py`
- Report and README sections for this finding