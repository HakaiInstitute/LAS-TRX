"""Qt thread that runs a batch transformation and reports it through signals."""

from loguru import logger
from PyQt6.QtCore import QThread, pyqtSignal as Signal

from las_trx.config import TransformConfig
from las_trx.constants import UIConstants
from las_trx.transformation import FileDone, FileFailed, Progress, TransformationError, plan_batch, run_batch


class TransformWorker(QThread):
    """Worker thread for coordinate transformations."""

    # Signals
    started = Signal()
    finished = Signal()
    progress = Signal(int)  # Progress percentage (0-100)
    success = Signal()
    error = Signal(Exception)
    file_completed = Signal(str, str)  # input_file, output_file

    def __init__(
        self, config: TransformConfig, input_pattern: str, output_pattern: str, parent: object | None = None
    ) -> None:
        """Initialize the worker thread.

        Args:
            config: Transformation configuration
            input_pattern: Input file pattern (supports wildcards)
            output_pattern: Output file pattern (supports {} formatting)
            parent: Parent QObject
        """
        super().__init__(parent)
        self.config = config
        self.input_pattern = input_pattern
        self.output_pattern = output_pattern
        self._should_stop = False

    def stop_transformation(self) -> None:
        """Request transformation to stop. Running files are abandoned and their partial output removed."""
        self._should_stop = True
        logger.info("Stop requested for transformation")

    def run(self) -> None:
        """Execute the transformation in the thread."""
        self.started.emit()

        try:
            jobs = plan_batch(self.input_pattern, self.output_pattern)
            succeeded = failed = 0

            for event in run_batch(
                self.config,
                jobs,
                should_stop=lambda: self._should_stop,
                poll_interval=UIConstants.PROGRESS_UPDATE_INTERVAL,
            ):
                if isinstance(event, Progress):
                    self.progress.emit(int(100 * event.fraction))
                elif isinstance(event, FileDone):
                    succeeded += 1
                    self.file_completed.emit(str(event.input_file), str(event.output_file))
                elif isinstance(event, FileFailed):
                    failed += 1
                    self.error.emit(TransformationError(f"Failed to transform {event.input_file}: {event.error}"))

            if self._should_stop:
                logger.info("Transformation stopped by user request")
            elif failed:
                logger.warning(f"Transformation completed with errors: {succeeded} succeeded, {failed} failed")
            else:
                logger.info(f"All {succeeded} file(s) transformed successfully")
                self.success.emit()

        except Exception as e:
            logger.error(f"Transformation failed: {e}")
            self.error.emit(e)
        finally:
            self.finished.emit()

    def cleanup(self) -> None:
        """Stop the transformation, if running, and wait for the thread to exit."""
        if self.isRunning():
            self.stop_transformation()
            if not self.wait(5000):
                logger.warning("Thread did not finish gracefully, terminating")
                self.terminate()
                self.wait()
        logger.debug("Worker cleanup completed")

    def __del__(self) -> None:
        """Destructor to ensure cleanup."""
        self.cleanup()
