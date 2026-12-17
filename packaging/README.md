# Desktop builds

The desktop app is frozen with PyInstaller into a folder that runs without Python installed.

CI builds it on every pull request that touches the code, and attaches the installers to the GitHub release for each
version tag (`.github/workflows/gui-release.yml`). To build locally:

```bash
uv sync --group freeze
uv run --no-sync pyinstaller packaging/las-trx.spec --noconfirm
uv run --no-sync python packaging/smoke_test.py dist/las-trx/LAS-TRX
```

This makes `dist/las-trx/`, and `dist/LAS-TRX.app` on macOS. The smoke test starts the frozen app with
`LAS_TRX_SMOKE_TEST` set, which makes it transform a small file through its process pool and quit.

To make the installers:

- Windows: `iscc /DAppVersion=<version> packaging\windows\las-trx.iss`, using [Inno Setup](https://jrsoftware.org/isinfo.php).
- macOS: put `LAS-TRX.app` and a link to `/Applications` in a folder, then
  `hdiutil create -volname LAS-TRX -srcfolder <folder> -format UDZO LAS-TRX.dmg`.
- Linux: `tar -czf LAS-TRX-linux-x64.tar.gz -C dist las-trx`.

The installers aren't code signed, so Windows SmartScreen and macOS Gatekeeper warn about them the first time they run.
