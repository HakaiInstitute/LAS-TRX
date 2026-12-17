import os
from datetime import date

import pytest

from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd
from las_trx.form import FormState

ORIGIN = ReferenceConfig(
    ref_frame=TrxReference.ITRF14, epoch=date(2020, 8, 12), vd=TrxVd.GRS80, coord_type=TrxCoordType.GEOG
)
DESTINATION = ReferenceConfig(
    ref_frame=TrxReference.NAD83CSRS, epoch=date(2002, 1, 1), vd=TrxVd.CGG2013A, coord_type=TrxCoordType.UTM9
)
CONFIG = TransformConfig(origin=ORIGIN, destination=DESTINATION, max_workers=1)


def test_ready_form_has_no_problems() -> None:
    assert FormState(config=CONFIG, input_pattern="in/*.laz", output_pattern="out/{}.laz").problems() == []


def test_problems_lists_every_issue() -> None:
    state = FormState(
        config=TransformConfig(origin=ORIGIN, destination=ORIGIN, max_workers=0),
        input_pattern=" ",
        output_pattern="",
    )

    assert state.problems() == [
        "Input file path is required",
        "Output file path is required",
        "Origin and destination configurations are identical - no transformation needed",
        "Worker count must be at least 1",
    ]


@pytest.fixture(scope="module")
def qapp() -> object:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qtwidgets = pytest.importorskip("PyQt6.QtWidgets")
    return qtwidgets.QApplication.instance() or qtwidgets.QApplication([])


@pytest.mark.parametrize(
    "config",
    [
        CONFIG,
        TransformConfig(
            origin=ORIGIN.model_copy(update={"coord_type": TrxCoordType.CART}),
            destination=DESTINATION.model_copy(update={"epoch": ORIGIN.epoch, "vd": TrxVd.HT2_2010v70}),
            max_workers=1,
        ),
        TransformConfig(
            origin=ORIGIN.model_copy(update={"ref_frame": TrxReference.WGS84, "vd": TrxVd.WGS84}),
            destination=DESTINATION.model_copy(update={"coord_type": TrxCoordType.UTM23}),
            max_workers=1,
        ),
    ],
)
def test_main_form_round_trips_config(qapp: object, config: TransformConfig) -> None:
    from las_trx.main_form import MainForm

    form = MainForm()
    form.set_input_pattern("in/*.laz")
    form.set_output_pattern("out/{}.laz")
    form.write_config(config)

    assert form.read() == FormState(config=config, input_pattern="in/*.laz", output_pattern="out/{}.laz")


def test_main_form_offers_only_compatible_vertical_datums(qapp: object) -> None:
    from las_trx.main_form import MainForm

    form = MainForm()
    combo = form.ui.comboBox_output_vertical_reference
    for reference in TrxReference:
        form.ui.comboBox_output_reference.setCurrentText(reference.value)
        assert tuple(combo.itemText(i) for i in range(combo.count())) == tuple(
            vd.value for vd in reference.vertical_datums
        )
