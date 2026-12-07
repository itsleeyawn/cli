# Security Testing

Tool: `pip-audit`. Findings are in [report.md](report.md).

## Run

From the repo root:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -e '.[dev]'
pip install pip-audit
pip-audit
```

## Reproduce the certifi finding

1. Run `pip install certifi==2026.7.22`.
2. Run `pip-audit`. It reports `certifi` (GHSA-6q48-6c7w-9gw2).
3. Run `pip install -e .` to apply the fixed pin from `setup.cfg`.
4. Run `pip-audit` again. `certifi` is no longer reported.


## Session file permissions (Tenzin)

From the repo root (macOS or Linux; the tests are skipped on Windows):

```bash
pip install -e '.[test]' bandit
bandit -r httpie -q
python -m pytest tests/test_security_session_permissions.py -v
```

Expected: bandit reports 0 Medium and 0 High issues, and all 4 tests pass.