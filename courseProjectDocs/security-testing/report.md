# Security Testing: HTTPie CLI

## Test scope and coverage

HTTPie is a Python command-line HTTP client. It has no web front end and no database, so web scanners and SQL injection tests do not apply. We tested the third-party packages HTTPie depends on, using `pip-audit` against the PyPA and OSV advisory databases.

Vulnerability types we targeted: known vulnerable components and TLS misconfiguration.

## Vulnerability summary

| Title | Type | Severity | Recommended fix | Found by |
|---|---|---|---|---|
| Bundled CA store trusts a root with compromised intermediates (`certifi` 2026.7.22, GHSA-6q48-6c7w-9gw2) | Vulnerable component / TLS misconfiguration | High | Require `certifi>=2026.10.18` | Leon |

`requests` uses the `certifi` CA store for every HTTPS request HTTPie makes. An attacker with one of the leaked keys can make a valid certificate for any host and intercept HTTPS traffic.

## Execution and results

1. Ran `pip-audit` on the project venv. It reported 43 vulnerabilities in 7 packages. `certifi` is the only affected package that HTTPie uses at runtime.
2. Fixed it: added `certifi>=2026.10.18` to `install_requires` in `setup.cfg` and upgraded `certifi` in the venv.
3. Re-ran `pip-audit`. `certifi` is no longer reported.

No scan failed.

## Group contributions

**Leon**

- Ran pip-audit, found and fixed the `certifi` vulnerability
- README and report

**Tenzin**

- TODO
