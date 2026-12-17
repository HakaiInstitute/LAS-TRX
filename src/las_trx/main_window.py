"""Modern main window implementation using improved components."""

import queue
from pathlib import Path
from queue import Queue

from csrsrs.utils import sync_missing_grid_files
from loguru import logger
from PyQt6.QtCore import QThread, pyqtSignal as Signal
from PyQt6.QtGui import QCloseEvent, QIcon, QKeySequence, QTextCursor
from PyQt6.QtWidgets import (
    QErrorMessage,
    QFileDialog,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
)

from las_trx import __version__
from las_trx.constants import FileConstants, UIConstants
from las_trx.file_operations import (
    FileOperationError,
    export_logs_to_file,
    load_config_from_file,
    save_config_to_file,
)
from las_trx.main_form import MainForm
from las_trx.utils import get_upgrade_version, release_version, resource_path
from las_trx.worker import TransformWorker


class MainWindow(QMainWindow):
    """Main application window: menus, dialogs, and running the transformation."""

    def __init__(self) -> None:
        super().__init__()
        self.current_worker: TransformWorker | None = None
        self.dialog_directory = Path("~").expanduser()

        self._setup_window()
        self.form = MainForm()
        self.setCentralWidget(self.form.ui)
        self._setup_dialogs()
        self._setup_menu_bar()
        self._connect_signals()
        self._check_for_upgrade()

        sync_missing_grid_files()

    def _setup_window(self) -> None:
        """Setup main window properties."""
        self.setWindowIcon(QIcon(resource_path("resources/las-trx.ico")))
        self.setWindowTitle(f"LAS TRX v{__version__}")

        rect = self.frameGeometry()
        rect.setWidth(UIConstants.DEFAULT_WINDOW_WIDTH)
        rect.setHeight(UIConstants.DEFAULT_WINDOW_HEIGHT)
        self.setProperty("geometry", rect)

    def _setup_dialogs(self) -> None:
        """Setup dialog boxes."""
        self.success_msg_box = QMessageBox(self)
        self.success_msg_box.setWindowTitle("Success")

        self.error_msg_box = QErrorMessage(self)
        self.error_msg_box.setWindowTitle("Error")

        self.help_msg_box = QMessageBox(self)
        self.help_msg_box.setText(
            "<h3>Batch Processing</h3>"
            "<p>Use '*' in the input file to select multiple files, <i>e.g.</i>"
            "<pre>C:\\\\path\\to\\files\\*.laz</pre>"
            "<p>Use '{}' in the output file to generate a name from the input name, <i>e.g.</i></p>"
            "<pre>C:\\\\path\\to\\files\\{}_nad83.laz</pre>"
        )
        self.help_msg_box.setWindowTitle("Help")

    def _setup_menu_bar(self) -> None:
        """Setup menu bar with actions."""
        self.menu_bar = QMenuBar(self)
        self.setMenuBar(self.menu_bar)

        file_menu = QMenu("File", self)
        self.menu_bar.addMenu(file_menu)

        export_log_action = file_menu.addAction("Export Logs")
        export_log_action.triggered.connect(self._export_logs)

        file_menu.addSeparator()

        exit_action = file_menu.addAction("Exit")
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.triggered.connect(self.close)

        config_menu = QMenu("Config", self)
        self.menu_bar.addMenu(config_menu)

        save_config_action = config_menu.addAction("Save")
        save_config_action.setShortcut(QKeySequence.StandardKey.Save)
        save_config_action.triggered.connect(self._save_config)

        load_config_action = config_menu.addAction("Load")
        load_config_action.setShortcut(QKeySequence.StandardKey.Open)
        load_config_action.triggered.connect(self._load_config)

        help_menu = QMenu("Help", self)
        self.menu_bar.addMenu(help_menu)

        batch_mode_action = help_menu.addAction("Batch Processing")
        batch_mode_action.triggered.connect(self.help_msg_box.exec)

    def _connect_signals(self) -> None:
        """Connect the window's action buttons."""
        ui = self.form.ui
        ui.toolButton_input_file.clicked.connect(self._select_input_file)
        ui.toolButton_output_file.clicked.connect(self._select_output_file)
        ui.toolButton_help.clicked.connect(self.help_msg_box.exec)
        ui.pushButton_convert.clicked.connect(self._start_conversion)

    def _check_for_upgrade(self) -> None:
        """Check for available upgrades."""
        label = self.form.ui.label_upgrade_link
        upgrade_version = get_upgrade_version(__version__)
        if upgrade_version is None:
            label.hide()
        else:
            label.setText(
                f'<a href="{upgrade_version["html_url"]}">'
                '<span style="text-decoration: underline; color:rgb(153, 193, 241)">'
                f"New version available (v{release_version(upgrade_version)})"
                f"</span></a>"
            )

    def _ask_path(self, title: str, file_filter: str, *, save: bool) -> Path | None:
        """Show a file dialog, remembering its directory. Returns None if cancelled."""
        dialog = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        file_path, _ = dialog(self, title, directory=str(self.dialog_directory), filter=file_filter)
        if not file_path:
            return None
        self.dialog_directory = Path(file_path).parent
        return Path(file_path)

    def _select_input_file(self) -> None:
        if path := self._ask_path("Select input LAS file", FileConstants.LAS_FILTER, save=False):
            self.form.set_input_pattern(str(path))

    def _select_output_file(self) -> None:
        if path := self._ask_path("Select output LAS file", FileConstants.LAS_FILTER, save=True):
            self.form.set_output_pattern(str(path))

    def _save_config(self) -> None:
        try:
            config = self.form.read().config
        except ValueError as e:
            self._show_error_message(f"Failed to save configuration: {e}")
            return
        if path := self._ask_path("Save Config", FileConstants.CONFIG_FILTER, save=True):
            try:
                save_config_to_file(config, path)
                self._show_success_message("Configuration saved successfully")
            except FileOperationError as e:
                self._show_error_message(str(e))

    def _load_config(self) -> None:
        if path := self._ask_path("Load Config", FileConstants.CONFIG_FILTER, save=False):
            try:
                self.form.write_config(load_config_from_file(path))
            except FileOperationError as e:
                self._show_error_message(str(e))

    def _export_logs(self) -> None:
        if path := self._ask_path("Export Logs", FileConstants.LOG_FILTER, save=True):
            try:
                export_logs_to_file(self.form.ui.textBrowser_log_output.toPlainText(), path)
                self._show_success_message("Logs exported successfully")
            except FileOperationError as e:
                self._show_error_message(str(e))

    def _start_conversion(self) -> None:
        """Start coordinate transformation."""
        try:
            state = self.form.read()
        except ValueError as e:
            self._show_error_message(f"Failed to start conversion: {e}")
            return

        if issues := state.problems():
            self._show_error_message("Configuration issues:\n" + "\n".join(issues))
            return

        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.stop_transformation()
            self.current_worker.wait()

        ui = self.form.ui
        worker = TransformWorker(
            config=state.config, input_pattern=state.input_pattern, output_pattern=state.output_pattern, parent=self
        )
        worker.progress.connect(ui.progressBar.setValue)
        worker.success.connect(lambda: self._show_success_message("File(s) converted successfully"))
        worker.error.connect(lambda error: self._show_error_message(f"Conversion failed: {error}"))
        worker.started.connect(lambda: ui.pushButton_convert.setEnabled(False))
        worker.finished.connect(self._on_conversion_finished)
        worker.file_completed.connect(lambda i, o: logger.info(f"Completed: {i} -> {o}"))
        self.current_worker = worker
        worker.start()

    def _on_conversion_finished(self) -> None:
        self.form.ui.pushButton_convert.setEnabled(True)
        self.form.ui.progressBar.setValue(0)

    def _show_success_message(self, message: str) -> None:
        """Show success message dialog."""
        self.success_msg_box.setText(message)
        self.success_msg_box.exec()

    def _show_error_message(self, message: str) -> None:
        """Show error message dialog."""
        self.error_msg_box.showMessage(message)
        self.error_msg_box.exec()

    def append_text(self, text: str) -> None:
        """Append text to log output (for LogDisplayThread compatibility)."""
        log = self.form.ui.textBrowser_log_output
        log.moveCursor(QTextCursor.MoveOperation.End)
        log.insertPlainText(text)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """Handle window close event."""
        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.stop_transformation()
            self.current_worker.wait(5000)

        super().closeEvent(event)


class LogWriteStream:
    """Stream for writing log messages to queue."""

    def __init__(self, queue_: Queue) -> None:
        super().__init__()
        self.queue = queue_

    def write(self, text: str) -> None:
        """Write text to queue."""
        self.queue.put(text)


class LogDisplayThread(QThread):
    """Thread for displaying log messages from queue."""

    on_msg = Signal(str)

    def __init__(self, queue_: Queue, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.queue = queue_

    def run(self) -> None:
        """Run the log display loop."""
        while not self.isInterruptionRequested():
            try:
                text = self.queue.get(timeout=0.1)
                self.on_msg.emit(text)
            except queue.Empty:
                continue
