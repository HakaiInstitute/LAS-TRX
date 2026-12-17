import threading
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import laspy
import numpy as np
import pytest
from csrsrs import CSRSTransformer

from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd
from las_trx.transformation import transform_file

# NRCan TRX reference case (no epoch shift or geoid, so no grid files are needed).
TRX_INPUT = (-123.365646, 48.428421, 0.0)
TRX_EXPECTED = (472952.399, 5363983.346, 0.291)

CONFIG = TransformConfig(
    origin=ReferenceConfig(
        ref_frame=TrxReference.ITRF14, epoch=date(2010, 1, 1), vd=TrxVd.GRS80, coord_type=TrxCoordType.GEOG
    ),
    destination=ReferenceConfig(
        ref_frame=TrxReference.NAD83CSRS, epoch=date(2010, 1, 1), vd=TrxVd.GRS80, coord_type=TrxCoordType.UTM10
    ),
    max_workers=1,
)


def test_config_builds_transformer_matching_trx() -> None:
    transformer = CSRSTransformer(**CONFIG.to_csrsrs().model_dump(exclude_none=True))
    out = transformer.transform_array(np.array([TRX_INPUT]))
    np.testing.assert_allclose(out[0], TRX_EXPECTED, atol=1e-3)


def test_transform_file(tmp_path: Path) -> None:
    n = 25_000  # more than one processing chunk
    rng = np.random.default_rng(0)
    header = laspy.LasHeader(point_format=3, version="1.4")
    header.scales = [1e-8, 1e-8, 0.001]
    header.offsets = [-123, 48, 0]
    las = laspy.LasData(header)
    las.x = np.full(n, TRX_INPUT[0])
    las.y = np.full(n, TRX_INPUT[1])
    las.z = np.full(n, TRX_INPUT[2])
    las.intensity = rng.integers(0, 65535, n, dtype=np.uint16)
    las.write(tmp_path / "in.las")

    transform_file(CONFIG, tmp_path / "in.las", tmp_path / "out.las", threading.RLock(), SimpleNamespace(value=0))

    out = laspy.read(tmp_path / "out.las")
    assert len(out) == n
    np.testing.assert_array_equal(out.intensity, las.intensity)
    for dim, expected in zip("xyz", TRX_EXPECTED):
        assert np.asarray(getattr(out, dim)) == pytest.approx(expected, abs=0.01)
    assert out.header.parse_crs().to_epsg() == 3157  # NAD83(CSRS) / UTM zone 10N
