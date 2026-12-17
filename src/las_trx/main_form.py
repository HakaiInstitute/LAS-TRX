"""Qt adapter for the transformation form defined in resources/mainwindow.ui."""

from datetime import date
from typing import Literal

from loguru import logger
from PyQt6 import uic
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QWidget

from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd
from las_trx.form import FormState
from las_trx.utils import resource_path
from las_trx.widgets import WidgetFactory

Side = Literal["input", "output"]
SIDES: tuple[Side, Side] = ("input", "output")
UTM = "UTM"
UTM_ZONES = [c.utm_zone for c in TrxCoordType if c.is_utm()]


class MainForm:
    """Loads the form widgets and keeps them consistent with each other.

    Read and write the form as a whole through ``read`` and ``write_config``. ``ui`` exposes the
    loaded widgets for the window chrome (action buttons, progress bar, log, upgrade link); the
    form fields themselves should only be touched through this class.
    """

    def __init__(self) -> None:
        self.ui = QWidget()
        uic.loadUi(resource_path("resources/mainwindow.ui"), self.ui)
        self._install_worker_cores_spinbox()

        for side in SIDES:
            # Match the zones the config supports, so loading a saved config never clamps its zone.
            self._widget(side, "spinBox", "utm_zone").setRange(min(UTM_ZONES), max(UTM_ZONES))
            self._widget(side, "comboBox", "reference").currentTextChanged.connect(
                lambda text, side=side: self._offer_vertical_datums(side, TrxReference(text))
            )
            self._widget(side, "comboBox", "coordinates").currentTextChanged.connect(
                lambda text, side=side: self._widget(side, "spinBox", "utm_zone").setEnabled(text == UTM)
            )
            self._offer_vertical_datums(side, TrxReference(self._widget(side, "comboBox", "reference").currentText()))

        self.ui.checkBox_epoch_trans.toggled.connect(self._sync_output_epoch)
        self.ui.dateEdit_input_epoch.dateChanged.connect(self._sync_output_epoch)

    def read(self) -> FormState:
        input_epoch = self.ui.dateEdit_input_epoch.date().toPyDate()
        output_epoch = (
            self.ui.dateEdit_output_epoch.date().toPyDate() if self.ui.checkBox_epoch_trans.isChecked() else input_epoch
        )
        return FormState(
            config=TransformConfig(
                origin=self._read_reference("input", input_epoch),
                destination=self._read_reference("output", output_epoch),
                max_workers=self.ui.spinBox_worker_cores.value(),
            ),
            input_pattern=self.ui.lineEdit_input_file.text(),
            output_pattern=self.ui.lineEdit_output_file.text(),
        )

    def write_config(self, config: TransformConfig) -> None:
        """Show ``config`` in the form. File paths are left as they are."""
        self._write_reference("input", config.origin)
        self._write_reference("output", config.destination)
        self.ui.checkBox_epoch_trans.setChecked(config.origin.epoch != config.destination.epoch)
        self.ui.dateEdit_output_epoch.setDate(QDate(config.destination.epoch))
        self.ui.spinBox_worker_cores.setValue(config.max_workers)

    def set_input_pattern(self, pattern: str) -> None:
        self.ui.lineEdit_input_file.setText(pattern)

    def set_output_pattern(self, pattern: str) -> None:
        self.ui.lineEdit_output_file.setText(pattern)

    def _read_reference(self, side: Side, epoch: date) -> ReferenceConfig:
        coord_text = self._widget(side, "comboBox", "coordinates").currentText()
        coord_type = (
            TrxCoordType.from_utm_zone(self._widget(side, "spinBox", "utm_zone").value())
            if coord_text == UTM
            else TrxCoordType(coord_text)
        )
        return ReferenceConfig(
            ref_frame=TrxReference(self._widget(side, "comboBox", "reference").currentText()),
            epoch=epoch,
            vd=TrxVd(self._widget(side, "comboBox", "vertical_reference").currentText()),
            coord_type=coord_type,
        )

    def _write_reference(self, side: Side, ref: ReferenceConfig) -> None:
        # Reference first: changing it repopulates the vertical datum options.
        self._widget(side, "comboBox", "reference").setCurrentText(ref.ref_frame.value)
        self._widget(side, "dateEdit", "epoch").setDate(QDate(ref.epoch))
        if ref.coord_type.is_utm():
            self._widget(side, "comboBox", "coordinates").setCurrentText(UTM)
            self._widget(side, "spinBox", "utm_zone").setValue(ref.coord_type.utm_zone)
        else:
            self._widget(side, "comboBox", "coordinates").setCurrentText(ref.coord_type.value)
        self._widget(side, "comboBox", "vertical_reference").setCurrentText(ref.vd.value)

    def _offer_vertical_datums(self, side: Side, reference: TrxReference) -> None:
        combo = self._widget(side, "comboBox", "vertical_reference")
        combo.clear()
        combo.addItems([vd.value for vd in reference.vertical_datums])

    def _sync_output_epoch(self) -> None:
        enabled = self.ui.checkBox_epoch_trans.isChecked()
        self.ui.dateEdit_output_epoch.setEnabled(enabled)
        if not enabled:
            self.ui.dateEdit_output_epoch.setDate(self.ui.dateEdit_input_epoch.date())

    def _install_worker_cores_spinbox(self) -> None:
        spinbox = WidgetFactory.create_worker_cores_spinbox()
        if WidgetFactory.replace_widget_in_layout(self.ui.spinBox_worker_cores, spinbox):
            self.ui.spinBox_worker_cores = spinbox
        else:
            logger.warning("Failed to replace worker cores spinbox")

    def _widget(self, side: Side, kind: str, name: str) -> QWidget:
        return getattr(self.ui, f"{kind}_{side}_{name}")
