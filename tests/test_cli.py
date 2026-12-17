import json
from pathlib import Path

import laspy
import pytest
from test_transformation import CONFIG, assert_transformed, write_input

from las_trx.__main__ import main
from las_trx.cli import UsageError, parse_enum
from las_trx.config import TransformConfig, TrxCoordType, TrxReference, TrxVd

# Matches CONFIG: NRCan TRX reference case, ITRF2014 geographic -> NAD83(CSRS) UTM 10
FLAGS = [
    "--from-frame", "itrf2014", "--from-epoch", "2010-01-01", "--from-coords", "geog",
    "--to-frame", "nad83csrs", "--to-coords", "utm10",
]  # fmt: skip


def run(*args: str | Path) -> int:
    with pytest.raises(SystemExit) as exit_info:
        main(["transform", *map(str, args), "--skip-grid-sync"])
    return exit_info.value.code


@pytest.mark.parametrize(
    ("enum_cls", "text", "expected"),
    [
        (TrxReference, "ITRF14", TrxReference.ITRF14),
        (TrxReference, "itrf2014", TrxReference.ITRF14),
        (TrxReference, "NAD83(CSRS)", TrxReference.NAD83CSRS),
        (TrxReference, "nad83csrs", TrxReference.NAD83CSRS),
        (TrxVd, "cgg2013a", TrxVd.CGG2013A),
        (TrxVd, "CGVD28/HT2_2010v70", TrxVd.HT2_2010v70),
        (TrxCoordType, "UTM10", TrxCoordType.UTM10),
        (TrxCoordType, "Geographic", TrxCoordType.GEOG),
    ],
)
def test_parse_enum_accepts_names_and_values(enum_cls: type, text: str, expected: object) -> None:
    assert parse_enum(enum_cls, text) == expected


def test_parse_enum_rejects_unknown_value() -> None:
    with pytest.raises(UsageError, match="ITRF2020"):
        parse_enum(TrxReference, "itrf2099")


def test_transform_from_flags(tmp_path: Path) -> None:
    source = write_input(tmp_path / "in.las")

    assert run(tmp_path / "in.las", tmp_path / "sub" / "out.laz", *FLAGS) == 0

    assert_transformed(tmp_path / "sub" / "out.laz", source)


def test_transform_from_config_file_with_override(tmp_path: Path) -> None:
    source = write_input(tmp_path / "in.las")
    utm9 = CONFIG.destination.model_copy(update={"coord_type": TrxCoordType.UTM9})
    config = CONFIG.model_copy(update={"destination": utm9})
    (tmp_path / "trx.json").write_text(config.model_dump_json())
    saved = tmp_path / "resolved.json"

    code = run(tmp_path / "in.las", tmp_path / "out.las", "-c", tmp_path / "trx.json", "--to-coords", "utm10",
               "--save-config", saved)  # fmt: skip

    assert code == 0
    assert_transformed(tmp_path / "out.las", source)
    assert TransformConfig.model_validate_json(saved.read_text()) == CONFIG


def test_to_epoch_and_vd_default_from_input(tmp_path: Path) -> None:
    write_input(tmp_path / "in.las", n=10)
    saved = tmp_path / "resolved.json"

    assert run(tmp_path / "in.las", tmp_path / "out.laz", *FLAGS, "--save-config", saved) == 0

    config = json.loads(saved.read_text())
    assert config["destination"]["epoch"] == "2010-01-01"
    assert config["destination"]["vd"] == TrxVd.GRS80.value


def test_refuses_to_overwrite_without_flag(tmp_path: Path) -> None:
    write_input(tmp_path / "in.las", n=10)
    (tmp_path / "out.laz").write_bytes(b"keep me")

    assert run(tmp_path / "in.las", tmp_path / "out.laz", *FLAGS) == 2
    assert (tmp_path / "out.laz").read_bytes() == b"keep me"

    assert run(tmp_path / "in.las", tmp_path / "out.laz", *FLAGS, "--overwrite") == 0
    assert len(laspy.read(tmp_path / "out.laz")) == 10


def test_refuses_to_write_over_input(tmp_path: Path) -> None:
    write_input(tmp_path / "in.las", n=10)

    assert run(tmp_path / "in.las", tmp_path / "in.las", *FLAGS, "--overwrite") == 2


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--to-vd", "cgg2013a", "--to-frame", "itrf2014"], "isn't available for ITRF2014"),
        (["--to-frame", "itrf2014", "--to-coords", "geog"], "identical"),
        (["--to-epoch", "2010-13-01"], "Invalid epoch"),
    ],
)
def test_usage_errors(tmp_path: Path, capsys: pytest.CaptureFixture, extra: list[str], message: str) -> None:
    write_input(tmp_path / "in.las", n=10)

    assert run(tmp_path / "in.las", tmp_path / "out.laz", *FLAGS, *extra) == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "out.laz").exists()


def test_missing_options_are_named(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    write_input(tmp_path / "in.las", n=10)

    assert run(tmp_path / "in.las", tmp_path / "out.laz", "--from-frame", "itrf2014") == 2
    assert "--from-epoch, --from-coords" in capsys.readouterr().err


def test_failed_transform_removes_partial_output(tmp_path: Path) -> None:
    (tmp_path / "in.las").write_bytes(b"not a las file")

    assert run(tmp_path / "in.las", tmp_path / "out.laz", *FLAGS) == 1
    assert not (tmp_path / "out.laz").exists()
