# Pinned dependencies of the installers

The .deb, the Windows installer and the macOS package download these exact versions
(with a uv-managed Python 3.12) while installing, so every machine gets the set that CI tested.

Regenerate after changing the dependencies in `pyproject.toml`:

```bash
packaging/requirements/compile.sh
```
