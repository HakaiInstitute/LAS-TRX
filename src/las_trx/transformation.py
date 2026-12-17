"""Batch coordinate transformation of LAS/LAZ files."""

import contextlib
import copy
import math
import multiprocessing
import os
from collections.abc import Callable, Iterator
from concurrent import futures
from dataclasses import dataclass
from pathlib import Path

import laspy
import numpy as np
from csrsrs import CSRSTransformer
from laspy import LasHeader
from laspy.vlrs.known import WktCoordinateSystemVlr
from loguru import logger
from pyproj import CRS

from las_trx.config import TransformConfig
from las_trx.constants import ProcessingConstants
from las_trx.file_operations import FileOperationError, ensure_output_extension, validate_file_paths
from las_trx.vlr import TrxGeoAsciiParamsVlr, TrxGeoKeyDirectoryVlr


class TransformationError(Exception):
    """Base exception for transformation operations."""

    pass


@dataclass(frozen=True)
class Progress:
    """Fraction of all point chunks in the batch transformed so far (0.0 to 1.0)."""

    fraction: float


@dataclass(frozen=True)
class FileDone:
    """A file was transformed successfully."""

    input_file: Path
    output_file: Path


@dataclass(frozen=True)
class FileFailed:
    """A file failed to transform. Its partial output, if any, has been removed."""

    input_file: Path
    output_file: Path
    error: Exception


BatchEvent = Progress | FileDone | FileFailed


def plan_batch(input_pattern: str, output_pattern: str) -> list[tuple[Path, Path]]:
    """Resolve the input glob and output format string into (input, output) file pairs.

    Args:
        input_pattern: Input path; its file name may contain glob wildcards, e.g. ``/data/*.laz``.
        output_pattern: Output path; ``{}`` is replaced by each input file's stem. ``.laz`` is
            appended when there is no extension.

    Raises:
        FileOperationError: If nothing matches, an output would overwrite an input, or two
            inputs map to the same output.
    """
    pattern = Path(input_pattern)
    input_files = sorted(f for f in pattern.parent.glob(pattern.name) if f.is_file())
    if not input_files:
        raise FileOperationError(f"No input files match {input_pattern}")

    output_files = [ensure_output_extension(Path(output_pattern.format(f.stem))) for f in input_files]
    validate_file_paths(input_files, output_files)
    return list(zip(input_files, output_files))


def run_batch(
    config: TransformConfig,
    jobs: list[tuple[Path, Path]],
    *,
    should_stop: Callable[[], bool] = lambda: False,
    poll_interval: float = 0.1,
) -> Iterator[BatchEvent]:
    """Transform each (input, output) pair in a process pool, yielding events as work progresses.

    ``should_stop`` is polled every ``poll_interval`` seconds. Once it returns True, queued files
    are cancelled, running files stop at their next chunk and have their partial output removed,
    and the iterator ends without yielding further events.
    """
    total_chunks = sum(_count_chunks(input_file) for input_file, _ in jobs)
    num_workers = max(1, min(config.max_workers, os.cpu_count() or 1))

    logger.info(f"Found {len(jobs)} input files")
    logger.info(f"Transform config: {config}")
    logger.info(f"Input CRS\n{config.origin.crs.to_wkt(pretty=True)}")
    logger.info(f"Output CRS\n{config.destination.crs.to_wkt(pretty=True)}")
    logger.info(f"Total chunks until complete: {total_chunks}")
    logger.info(f"CPU process pool size: {num_workers}")

    with multiprocessing.Manager() as manager:
        lock = manager.Lock()
        chunks_done = manager.Value("i", 0)
        stop_event = manager.Event()

        pool = futures.ProcessPoolExecutor(max_workers=num_workers)
        try:
            pending = {
                pool.submit(_run_job, config, input_file, output_file, lock, chunks_done, stop_event): (
                    input_file,
                    output_file,
                )
                for input_file, output_file in jobs
            }
            in_flight = set(pending)
            last_fraction = -1.0

            while in_flight:
                if should_stop():
                    logger.info("Stopping batch transformation")
                    stop_event.set()
                    return

                done, in_flight = futures.wait(in_flight, timeout=poll_interval, return_when=futures.FIRST_COMPLETED)

                fraction = chunks_done.value / total_chunks if total_chunks else 1.0
                if fraction != last_fraction:
                    last_fraction = fraction
                    yield Progress(fraction)

                for future in done:
                    input_file, output_file = pending[future]
                    error = future.exception()
                    if error:
                        logger.error(f"Error transforming {input_file}: {error}")
                        yield FileFailed(input_file, output_file, error)
                    else:
                        logger.info(f"{input_file} -> {output_file}")
                        yield FileDone(input_file, output_file)
        finally:
            # Also runs if the consumer abandons the iterator; don't leave workers writing files.
            stop_event.set()
            pool.shutdown(wait=True, cancel_futures=True)


class _Stopped(Exception):  # noqa: N818 - control flow, not an error
    pass


def _run_job(
    config: TransformConfig,
    input_file: Path,
    output_file: Path,
    lock: object,
    chunks_done: object,
    stop_event: object,
) -> None:
    """Process-pool entry point: transform one file, reporting chunks to the shared counter."""

    def on_chunk() -> None:
        with lock:
            chunks_done.value += 1
        if stop_event.is_set():
            raise _Stopped

    try:
        transform_file(config, input_file, output_file, on_chunk=on_chunk)
    except BaseException:
        output_file.unlink(missing_ok=True)
        raise


def _count_chunks(input_file: Path) -> int:
    with laspy.open(str(input_file)) as las_file:
        return math.ceil(las_file.header.point_count / ProcessingConstants.DEFAULT_CHUNK_SIZE)


def transform_file(
    config: TransformConfig,
    input_file: Path,
    output_file: Path,
    on_chunk: Callable[[], None] = lambda: None,
) -> None:
    """Transform a single LAS/LAZ file, writing LAZ when ``output_file`` ends in ``.laz``.

    ``on_chunk`` is called after each chunk of points is written; an exception it raises aborts
    the transformation and propagates unchanged.

    Raises:
        TransformationError: If reading, transforming, or writing fails.
    """
    try:
        transformer = config.build_transformer()

        with laspy.open(str(input_file)) as in_las:
            new_header = prepare_output_header(in_las.header, config, input_file, transformer)

            laz_backend = laspy.LazBackend.Laszip if output_file.suffix == ".laz" else None
            logger.debug(f"Using LAZ backend: {laz_backend}")

            with laspy.open(str(output_file), mode="w", header=new_header, laz_backend=laz_backend) as out_las:
                for points in in_las.chunk_iterator(ProcessingConstants.DEFAULT_CHUNK_SIZE):
                    transformed_data = transformer.transform_array(stack_point_dimensions(points))

                    points.change_scaling(offsets=new_header.offsets, scales=new_header.scales)
                    points.x = transformed_data[:, 0]
                    points.y = transformed_data[:, 1]
                    points.z = transformed_data[:, 2]
                    out_las.write_points(points)

                    on_chunk()

    except _Stopped:
        raise
    except Exception as e:
        raise TransformationError(f"Failed to transform {input_file}: {e}") from e


def prepare_output_header(
    input_header: LasHeader, config: TransformConfig, input_file: Path, transformer: CSRSTransformer
) -> LasHeader:
    """Prepare output LAS header with proper CRS and scaling."""
    new_header = copy.deepcopy(input_header)

    # Clear existing geo keys
    new_header = clear_header_geokeys(new_header)

    # Set new CRS information
    new_header = write_header_geokeys_from_crs(new_header, config.destination.crs)

    # Set scales and offsets
    new_header = write_header_scales(new_header)
    new_header = write_header_offsets(new_header, input_file, transformer)

    return new_header


def clear_header_geokeys(header: LasHeader) -> LasHeader:
    """Remove existing CRS VLRs from header."""
    crs_vlr_names = [
        "WktCoordinateSystemVlr",
        "GeoKeyDirectoryVlr",
        "GeoAsciiParamsVlr",
        "GeoDoubleParamsVlr",
    ]

    for vlr_name in crs_vlr_names:
        with contextlib.suppress(IndexError):
            header.vlrs.extract(vlr_name)

    return header


def write_header_geokeys_from_crs(header: LasHeader, crs: CRS) -> LasHeader:
    """Write CRS information to header VLRs."""
    header.vlrs.append(TrxGeoAsciiParamsVlr.from_crs(crs))
    header.vlrs.append(TrxGeoKeyDirectoryVlr.from_crs(crs))
    header.vlrs.append(WktCoordinateSystemVlr(crs.to_wkt()))
    logger.debug(f"Added VLRs: {header.vlrs}")
    return header


def write_header_scales(header: LasHeader) -> LasHeader:
    """Set header coordinate scales."""
    scales = np.array([
        ProcessingConstants.DEFAULT_SCALE_PRECISION,
        ProcessingConstants.DEFAULT_SCALE_PRECISION,
        ProcessingConstants.DEFAULT_SCALE_PRECISION,
    ])
    header.scales = scales
    logger.debug(f"Set scales: {header.scales}")
    return header


def write_header_offsets(header: LasHeader, input_file: Path, transformer: CSRSTransformer) -> LasHeader:
    """Calculate and set header coordinate offsets based on first chunk."""
    with laspy.open(str(input_file)) as las_file:
        points = next(las_file.chunk_iterator(ProcessingConstants.DEFAULT_CHUNK_SIZE))
        # Transform coordinates to get representative offset
        transformed_data = transformer.transform_array(stack_point_dimensions(points))
        header.offsets = np.min(transformed_data, axis=0)

    logger.debug(f"Set offsets: {header.offsets}")
    return header


def stack_point_dimensions(points: object) -> np.ndarray:
    """Stack point X, Y, Z coordinates into array for transformation."""
    x = points.x.scaled_array().copy()
    y = points.y.scaled_array().copy()
    z = points.z.scaled_array().copy()
    return np.stack((x, y, z)).T
