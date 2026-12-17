"""Check that a frozen build starts and can transform a LAS file with its process pool.

Usage: python packaging/smoke_test.py dist/las-trx/LAS-TRX
"""

import os
import subprocess  # noqa: S404
import sys
import tempfile
from pathlib import Path

import laspy
import numpy as np

# NRCan TRX reference case: ITRF2014 geographic -> NAD83(CSRS) UTM 10, no grid files needed
TRX_INPUT = (-123.365646, 48.428421, 0.0)
TRX_EXPECTED = (472952.399, 5363983.346, 0.291)


def main() -> None:
    """Write a small LAS file, have the frozen app transform it, and check the result.

    Raises:
        SystemExit: If the app fails or writes an unexpected output.
    """
    app = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        header = laspy.LasHeader(point_format=3, version="1.4")
        header.scales = [1e-8, 1e-8, 0.001]
        header.offsets = [-123, 48, 0]
        las = laspy.LasData(header)
        n = 25_000  # more than one processing chunk
        las.x, las.y, las.z = (np.full(n, v) for v in TRX_INPUT)
        las.write(Path(tmp) / "in.las")

        env = {**os.environ, "LAS_TRX_SMOKE_TEST": tmp, "QT_QPA_PLATFORM": "offscreen"}
        subprocess.run([app], env=env, check=True, timeout=300)  # noqa: S603

        out = laspy.read(Path(tmp) / "in.laz")
        if len(out) != n:
            raise SystemExit(f"Output has {len(out)} points, expected {n}")
        actual = tuple(float(np.asarray(getattr(out, dim))[0]) for dim in "xyz")
        if not np.allclose(actual, TRX_EXPECTED, atol=0.01):
            raise SystemExit(f"Transformed {TRX_INPUT} to {actual}, expected {TRX_EXPECTED}")
    print("Smoke test passed")  # noqa: T201


if __name__ == "__main__":
    main()
