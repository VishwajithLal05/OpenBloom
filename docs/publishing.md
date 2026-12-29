# Publishing checklist

For whoever owns the repository.

- [ ] Check that the name OpenBloom is free to use where you plan to publish. It is close to Bloomberg's, in the same field.
- [ ] In **Settings > Code security**, turn on **Private vulnerability reporting**. `SECURITY.md` relies on it.
- [ ] In **Settings > Branches**, protect `main` and require the **Checks** workflow.
- [ ] Add topics: `personal-finance`, `accounting`, `stock-market`, `local-first`, `python`.
- [ ] Make the repository public.

## Releasing

1. Update `openbloom/__init__.py` and `CHANGELOG.md`.
2. Push a tag such as `v0.1.0`. The **Release** workflow tests, builds and attaches the package to a GitHub release.

To publish on PyPI as well, add a trusted publisher there and a job that uses `pypa/gh-action-pypi-publish`.
