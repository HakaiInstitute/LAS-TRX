from datetime import date
from pathlib import Path

import laspy
import numpy as np
import pytest

from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd
from las_trx.file_operations import FileOperationError
from las_trx.transformation import FileDone, FileFailed, Progress, plan_batch, run_batch, transform_file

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

N_POINTS = 25_000  # more than one processing chunk


def write_input(path: Path, n: int = N_POINTS) -> laspy.LasData:
    rng = np.random.default_rng(0)
    header = laspy.LasHeader(point_format=3, version="1.4")
    header.scales = [1e-8, 1e-8, 0.001]
    header.offsets = [-123, 48, 0]
    las = laspy.LasData(header)
    las.x = np.full(n, TRX_INPUT[0])
    las.y = np.full(n, TRX_INPUT[1])
    las.z = np.full(n, TRX_INPUT[2])
    las.intensity = rng.integers(0, 65535, n, dtype=np.uint16)
    las.write(path)
    return las


def assert_transformed(path: Path, source: laspy.LasData) -> None:
    out = laspy.read(path)
    assert len(out) == len(source)
    np.testing.assert_array_equal(out.intensity, source.intensity)
    for dim, expected in zip("xyz", TRX_EXPECTED):
        assert np.asarray(getattr(out, dim)) == pytest.approx(expected, abs=0.01)
    assert out.header.parse_crs().to_epsg() == 3157  # NAD83(CSRS) / UTM zone 10N


def test_config_builds_transformer_matching_trx() -> None:
    out = CONFIG.build_transformer().transform_array(np.array([TRX_INPUT]))
    np.testing.assert_allclose(out[0], TRX_EXPECTED, atol=1e-3)


def test_transform_file(tmp_path: Path) -> None:
    source = write_input(tmp_path / "in.las")
    chunks = []

    transform_file(CONFIG, tmp_path / "in.las", tmp_path / "out.las", on_chunk=lambda: chunks.append(1))

    assert_transformed(tmp_path / "out.las", source)
    assert len(chunks) == 3


# plan_batch


def test_plan_batch_formats_output_from_each_input_stem(tmp_path: Path) -> None:
    for name in ("a.las", "b.laz", "notes.txt"):
        (tmp_path / name).touch()

    jobs = plan_batch(str(tmp_path / "*.la?"), str(tmp_path / "out" / "{}_nad83"))

    assert jobs == [
        (tmp_path / "a.las", tmp_path / "out" / "a_nad83.laz"),
        (tmp_path / "b.laz", tmp_path / "out" / "b_nad83.laz"),
    ]


def test_plan_batch_keeps_explicit_output_extension(tmp_path: Path) -> None:
    (tmp_path / "a.laz").touch()

    assert plan_batch(str(tmp_path / "a.laz"), str(tmp_path / "b.las")) == [(tmp_path / "a.laz", tmp_path / "b.las")]


def test_plan_batch_rejects_no_matches(tmp_path: Path) -> None:
    with pytest.raises(FileOperationError, match="No input files"):
        plan_batch(str(tmp_path / "*.laz"), str(tmp_path / "{}.laz"))


def test_plan_batch_rejects_overwriting_an_input(tmp_path: Path) -> None:
    (tmp_path / "a.laz").touch()

    with pytest.raises(FileOperationError, match="overwrite"):
        plan_batch(str(tmp_path / "a.laz"), str(tmp_path / "{}.laz"))


def test_plan_batch_rejects_duplicate_outputs(tmp_path: Path) -> None:
    (tmp_path / "a.laz").touch()
    (tmp_path / "b.laz").touch()

    with pytest.raises(FileOperationError, match="Duplicate"):
        plan_batch(str(tmp_path / "*.laz"), str(tmp_path / "out.laz"))


# run_batch


def test_run_batch_transforms_every_file(tmp_path: Path) -> None:
    sources = {name: write_input(tmp_path / f"{name}.las") for name in ("a", "b")}
    jobs = plan_batch(str(tmp_path / "*.las"), str(tmp_path / "{}_out.las"))

    events = list(run_batch(CONFIG, jobs, poll_interval=0.01))

    done = {e.input_file.stem for e in events if isinstance(e, FileDone)}
    assert done == {"a", "b"}
    assert [e for e in events if isinstance(e, Progress)][-1].fraction == 1.0
    for name, source in sources.items():
        assert_transformed(tmp_path / f"{name}_out.las", source)


def test_run_batch_reports_failed_files_without_stopping_others(tmp_path: Path) -> None:
    source = write_input(tmp_path / "good.las")
    write_input(tmp_path / "empty.las", n=0)  # no first chunk to derive offsets from
    jobs = plan_batch(str(tmp_path / "*.las"), str(tmp_path / "{}_out.las"))

    events = list(run_batch(CONFIG, jobs, poll_interval=0.01))

    assert [e.input_file.name for e in events if isinstance(e, FileDone)] == ["good.las"]
    assert [e.input_file.name for e in events if isinstance(e, FileFailed)] == ["empty.las"]
    assert_transformed(tmp_path / "good_out.las", source)
    assert not (tmp_path / "empty_out.las").exists()


def test_run_batch_stop_leaves_no_output(tmp_path: Path) -> None:
    write_input(tmp_path / "a.las", n=200_000)
    jobs = plan_batch(str(tmp_path / "a.las"), str(tmp_path / "{}_out.las"))
    polls = 0

    def stop_after_first_poll() -> bool:
        nonlocal polls
        polls += 1
        return polls > 1

    events = list(run_batch(CONFIG, jobs, should_stop=stop_after_first_poll, poll_interval=0.01))

    assert not any(isinstance(e, FileDone | FileFailed) for e in events)
    assert not (tmp_path / "a_out.las").exists()
