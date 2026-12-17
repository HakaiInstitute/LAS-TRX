<div align="center">
    <img src="src/las_trx/resources/las-trx.png" alt="LAS-TRX">
</div>

___

<div align="center">
    <h4><i>Convert lidar <code>.las</code>/<code>.laz</code> file coordinates between various ITRF realizations and NAD83 CSRS</i></h4>
</div>

### About

This tools duplicates and extends the functionality of the [TRX](https://webapp.geod.nrcan.gc.ca/geod/tools-outils/trx.php) and
[GPS-H](https://webapp.geod.nrcan.gc.ca/geod/tools-outils/gpsh.php) tools distributed by Natural Resources Canada to read and
write from lidar las files. This allows for easy and accurate transformation of these files to NAD83 CSRS, conversion from
ellipsoidal to orthometric height models, as well as epoch transformations.

If you're looking for a Python library to convert coordinate values directly, check out [csrsrs](https://github.com/HakaiInstitute/csrsrs).

### Installation

The desktop app is available on the [releases page](https://github.com/HakaiInstitute/LAS-TRX/releases):

- **Windows:** `LAS-TRX-<version>-windows-x64-setup.exe` installs for the current user, without administrator rights.
- **macOS (Apple silicon):** open `LAS-TRX-<version>-macos-arm64.dmg` and drag LAS-TRX to Applications.
- **Linux:** extract `LAS-TRX-<version>-linux-x64.tar.gz` and run `las-trx/LAS-TRX`. It needs the system EGL, OpenGL
  and fontconfig libraries (`libegl1 libgl1 libfontconfig1` on Debian and Ubuntu), which desktop installs normally have.

The installers aren't code signed, so Windows SmartScreen and macOS Gatekeeper warn about them the first time they run.

#### [Download the Tool Here](https://github.com/HakaiInstitute/LAS-TRX/releases)

### Command line

Installing the Python package provides `las-trx transform`, which transforms one file:

```shell
uv tool install git+https://github.com/HakaiInstitute/LAS-TRX                        # command line only
uv tool install 'las-trx[gui] @ git+https://github.com/HakaiInstitute/LAS-TRX'       # plus the desktop app (PyQt6)
```

With the `gui` extra, running `las-trx` with no command opens the desktop app.

```shell
las-trx transform in.laz out.laz \
  --from-frame ITRF2014 --from-epoch 2023-06-01 --from-coords geographic \
  --to-frame "NAD83(CSRS)" --to-epoch 2010-01-01 --to-coords utm10 --to-vd cgg2013a
```

`--to-epoch` defaults to `--from-epoch`, and vertical datums default to the frame's ellipsoid. Instead of the
`--from-*`/`--to-*` options you can pass `--config trx.json` with a config saved from the desktop app; any options you
also give override it. Existing outputs are only replaced with `--overwrite`. Run `las-trx transform --help` for every
option and accepted value.

To transform many files, loop in your shell:

```shell
for f in tiles/*.laz; do las-trx transform "$f" "nad83/$(basename "$f")" --config trx.json || echo "failed: $f"; done
```

The exit code is 0 on success, 1 if the transformation failed, 2 for invalid arguments, and 130 if interrupted. A failed
or interrupted run removes its partial output.
