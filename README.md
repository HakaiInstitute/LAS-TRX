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
