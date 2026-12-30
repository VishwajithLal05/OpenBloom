# Publishing checklist

For whoever owns the repository.

- [ ] Check that the name Berg is free to use where you plan to publish. Berg Money, a payments company in the UK, uses it for business accounts.
- [ ] In **Settings > Code security**, turn on **Private vulnerability reporting**. `SECURITY.md` relies on it.
- [ ] In **Settings > Branches**, protect `main` and require the **Checks** workflow.
- [ ] Add topics: `personal-finance`, `accounting`, `stock-market`, `local-first`, `python`.

## Releasing

1. Update `berg/__init__.py`, `CHANGELOG.md` and, if needed, `packaging/release-notes.md`.
2. On the **Actions** tab, choose **Release**, then **Run workflow**. It tests the code, builds the app for each system, opens each one, and makes a draft release.
3. Look at the `window-*.png` pictures in the draft, try the file for your own system, then delete the pictures and publish. Publishing creates the version tag.

The Apple-silicon file can arrive later, because GitHub is often short of those machines. If its job gave up, run it again from the **Actions** tab. If it finished on `main` after the release, run **Add the Apple silicon app** there.

To build a download yourself: `pip install ".[window,package]"`, then `python packaging/build.py` and `python packaging/check.py`.

### Signing

The downloads are unsigned, so Windows and macOS warn people the first time. Removing the warnings needs a code-signing certificate for Windows and a paid Apple Developer membership for signing and notarising on macOS.
