"""Entry point: opens the desktop app, or runs a command-line command (see ``las-trx --help``)."""

import logging
import os
import sys
from datetime import date
from multiprocessing import freeze_support
from pathlib import Path
from queue import Queue

from loguru import logger

from las_trx.cli import build_parser, run_transform
from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd

# Set to a directory containing in.las to have the app transform it to in.laz and quit. Used by
# packaging/smoke_test.py to check that frozen builds can run the process pool.
SMOKE_TEST_ENV = "LAS_TRX_SMOKE_TEST"


def main(argv: list[str] | None = None) -> None:
    freeze_support()

    args = build_parser().parse_args(argv)
    if args.command == "transform":
        sys.exit(run_transform(args))
    run_gui()


def run_gui() -> None:
    # Qt is imported here so command-line commands work without the optional "gui" extra.
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        sys.exit(
            "The desktop app needs PyQt6, which isn't installed. Install it with the gui extra, e.g.\n"
            "  uv tool install 'las-trx[gui] @ git+https://github.com/HakaiInstitute/LAS-TRX'\n"
            "or use the command line: las-trx transform --help"
        )
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from las_trx.main_window import LogDisplayThread, LogWriteStream, MainWindow

    # Configure logging
    log_msg_queue = Queue()
    log_write_stream = LogWriteStream(log_msg_queue)
    log_handler = logging.StreamHandler(log_write_stream)

    log_level = logging.DEBUG if os.getenv("DEBUG") else logging.INFO
    logging.basicConfig(level=log_level, handlers=[log_handler])

    # Configure loguru to use both the queue and stdout
    logger.add(
        log_write_stream,
        level="DEBUG" if os.getenv("DEBUG") else "INFO",
        format="{time:YYYY-MM-DD HH:mm:ss} | <level>{level: <8}</level> | <level>{message}</level>",
    )

    # Create application
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()

    # Setup log display thread
    log_thread = LogDisplayThread(log_msg_queue)
    log_thread.on_msg.connect(window.append_text)
    app.aboutToQuit.connect(log_thread.requestInterruption)
    log_thread.start()

    if smoke_dir := os.getenv(SMOKE_TEST_ENV):
        QTimer.singleShot(0, lambda: app.exit(_smoke_test(Path(smoke_dir))))

    exit_code = app.exec()
    log_thread.wait()
    sys.exit(exit_code)


def _smoke_test(directory: Path) -> int:
    """Transform directory/in.las from ITRF2014 geographic to NAD83(CSRS) UTM 10. Returns an exit code."""
    from las_trx.transformation import FileDone, plan_batch, run_batch

    epoch = date(2010, 1, 1)
    config = TransformConfig(
        origin=ReferenceConfig(
            ref_frame=TrxReference.ITRF14, epoch=epoch, vd=TrxVd.GRS80, coord_type=TrxCoordType.GEOG
        ),
        destination=ReferenceConfig(
            ref_frame=TrxReference.NAD83CSRS, epoch=epoch, vd=TrxVd.GRS80, coord_type=TrxCoordType.UTM10
        ),
        max_workers=1,
    )
    jobs = plan_batch(str(directory / "in.las"), str(directory / "{}"))
    events = list(run_batch(config, jobs))
    return 0 if any(isinstance(e, FileDone) for e in events) else 1


if __name__ == "__main__":
    main()
