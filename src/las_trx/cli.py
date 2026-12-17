"""Command-line interface for transforming a single LAS/LAZ file.

Kept free of Qt imports so ``las-trx transform`` works without loading the GUI stack.
Loop over many files with shell tools, e.g.::

    for f in tiles/*.laz; do las-trx transform "$f" "out/$(basename "$f")" --config trx.json; done
"""

import argparse
import enum
import re
import sys
from datetime import date
from pathlib import Path
from typing import TypeVar

from loguru import logger

from las_trx import __version__
from las_trx.config import ReferenceConfig, TransformConfig, TrxCoordType, TrxReference, TrxVd
from las_trx.file_operations import ConfigFileError, load_config_from_file, save_config_to_file

E = TypeVar("E", bound=enum.Enum)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130

LAS_SUFFIXES = (".las", ".laz")
SIDES = (("from", "origin", "input"), ("to", "destination", "output"))
COORD_ALIASES = {"geog": TrxCoordType.GEOG, "cart": TrxCoordType.CART, "ecef": TrxCoordType.CART}


class UsageError(Exception):
    """The command line asks for something that can't be done. Reported with exit code 2."""


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def parse_enum(enum_cls: type[E], text: str, aliases: dict[str, E] | None = None) -> E:
    """Match ``text`` to a member by name or value, ignoring case and punctuation.

    Raises:
        UsageError: If nothing matches.
    """
    key = _normalize(text)
    for alias, member in (aliases or {}).items():
        if key == _normalize(alias):
            return member
    for member in enum_cls:
        if key in {_normalize(member.name), _normalize(member.value)}:
            return member
    raise UsageError(f"Unknown value {text!r}; choose from: {', '.join(m.value for m in enum_cls)}")


def parse_epoch(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise UsageError(f"Invalid epoch {text!r}; use YYYY-MM-DD") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="las-trx",
        description=(
            "Convert lidar .las/.laz coordinates between ITRF realizations and NAD83(CSRS). "
            "Run without a command to open the desktop app."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    commands.add_parser("gui", help="Open the desktop app (the default when no command is given)")

    frames = ", ".join(r.value for r in TrxReference)
    vds = ", ".join(v.value for v in TrxVd)
    transform = commands.add_parser(
        "transform",
        help="Transform one LAS/LAZ file",
        description=(
            "Transform one LAS/LAZ file. The reference system comes from --config, from the --from-*/--to-* "
            "options, or both (options override the config file). Values are case-insensitive and ignore "
            "punctuation, so 'itrf2014', 'ITRF14', 'nad83csrs' and 'cgg2013a' all work."
        ),
        epilog=(
            f"Frames: {frames}\n"
            f"Vertical datums: {vds}\n"
            "Coordinates: geographic, cartesian, utm3 ... utm23\n\n"
            "Example:\n"
            "  las-trx transform in.laz out.laz --from-frame itrf2014 --from-epoch 2023-06-01 \\\n"
            "    --from-coords geographic --to-frame nad83csrs --to-epoch 2010-01-01 --to-coords utm10 \\\n"
            "    --to-vd cgg2013a"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    transform.add_argument("input", type=Path, help="Input .las or .laz file")
    transform.add_argument("output", type=Path, help="Output file; .laz writes compressed, .las uncompressed")
    transform.add_argument("-c", "--config", type=Path, help="Config JSON, as saved from the desktop app")
    for prefix, _, label in SIDES:
        group = transform.add_argument_group(f"{label} reference system")
        group.add_argument(f"--{prefix}-frame", metavar="FRAME", help="Reference frame, e.g. ITRF2014, NAD83(CSRS)")
        epoch_help = "Epoch as YYYY-MM-DD" + (" (defaults to --from-epoch)" if prefix == "to" else "")
        group.add_argument(f"--{prefix}-epoch", metavar="DATE", help=epoch_help)
        group.add_argument(
            f"--{prefix}-vd",
            metavar="DATUM",
            help="Vertical datum, e.g. GRS80, CGG2013a, HT2_2010v70 (defaults to the frame's ellipsoid)",
        )
        group.add_argument(f"--{prefix}-coords", metavar="COORDS", help="geographic, cartesian, or utmN, e.g. utm10")
    transform.add_argument("--overwrite", action="store_true", help="Replace the output file if it exists")
    transform.add_argument("--save-config", type=Path, metavar="FILE", help="Also write the resolved config JSON")
    transform.add_argument("--skip-grid-sync", action="store_true", help="Don't download missing PROJ grid files")
    transform.add_argument("-q", "--quiet", action="store_true", help="Only print errors")
    transform.add_argument("-v", "--verbose", action="count", default=0, help="More logging (-vv for debug)")
    return parser


def resolve_config(args: argparse.Namespace) -> TransformConfig:
    """Combine the config file (if any) with command-line overrides.

    Raises:
        UsageError: If a required setting is missing or the combination is invalid.
    """
    base = None
    if args.config:
        try:
            base = load_config_from_file(args.config)
        except ConfigFileError as e:
            raise UsageError(str(e)) from None

    references = {}
    for prefix, side, _ in SIDES:
        current = getattr(base, side, None)
        frame_arg = getattr(args, f"{prefix}_frame")
        epoch_arg = getattr(args, f"{prefix}_epoch")
        vd_arg = getattr(args, f"{prefix}_vd")
        coords_arg = getattr(args, f"{prefix}_coords")

        frame = parse_enum(TrxReference, frame_arg) if frame_arg else current and current.ref_frame
        if epoch_arg:
            epoch = parse_epoch(epoch_arg)
        elif current:
            epoch = current.epoch
        elif prefix == "to" and "origin" in references:
            epoch = references["origin"].epoch
        else:
            epoch = None
        coords = parse_enum(TrxCoordType, coords_arg, COORD_ALIASES) if coords_arg else current and current.coord_type

        missing = [
            f"--{prefix}-{name}"
            for name, value in (("frame", frame), ("epoch", epoch), ("coords", coords))
            if value is None
        ]
        if missing:
            raise UsageError(f"Missing {', '.join(missing)} (or give a --config file)")

        if vd_arg:
            vd = parse_enum(TrxVd, vd_arg)
        elif current and current.vd in frame.vertical_datums:
            vd = current.vd
        else:
            vd = frame.vertical_datums[0]
        if vd not in frame.vertical_datums:
            allowed = ", ".join(v.value for v in frame.vertical_datums)
            raise UsageError(f"--{prefix}-vd {vd.value} isn't available for {frame.value}; choose from: {allowed}")

        references[side] = ReferenceConfig(ref_frame=frame, epoch=epoch, vd=vd, coord_type=coords)

    config = TransformConfig(**references, max_workers=base.max_workers if base else 1)
    if config.origin == config.destination:
        raise UsageError("Origin and destination are identical; there is nothing to transform")
    return config


def check_paths(input_file: Path, output_file: Path, *, overwrite: bool) -> None:
    """Raises: UsageError if the input is missing or the output can't safely be written."""
    if not input_file.is_file():
        raise UsageError(f"Input file not found: {input_file}")
    if output_file.suffix.lower() not in LAS_SUFFIXES:
        raise UsageError(f"Output file must end in .las or .laz: {output_file}")
    if output_file.exists():
        if output_file.resolve() == input_file.resolve():
            raise UsageError("Output file is the input file; refusing to overwrite it")
        if not overwrite:
            raise UsageError(f"Output file exists: {output_file} (use --overwrite to replace it)")


def _describe(ref: ReferenceConfig) -> str:
    return f"{ref.ref_frame.value} {ref.coord_type.value} {ref.vd.value} @ {ref.epoch.isoformat()}"


def _configure_logging(quiet: bool, verbose: int) -> None:
    logger.remove()
    level = "ERROR" if quiet else ("DEBUG" if verbose >= 2 else "INFO" if verbose == 1 else "WARNING")
    logger.add(sys.stderr, level=level, format="<level>{level}</level>: {message}")


def _sync_grids() -> None:
    # Imported here so --help doesn't pay for csrsrs/pyproj start-up.
    from csrsrs.utils import sync_missing_grid_files

    try:
        for path in sync_missing_grid_files():
            logger.info(f"Downloaded PROJ grid {path.name}")
    except Exception as e:  # offline is fine if this transformation doesn't need the grids
        logger.warning(f"Could not download PROJ grid files ({e}); transformations that need them will fail")


class _ProgressLine:
    """Percent-complete line on stderr, redrawn in place. Silent unless stderr is a terminal."""

    def __init__(self, total_chunks: int, *, enabled: bool) -> None:
        self.total = max(total_chunks, 1)
        self.done = 0
        self.enabled = enabled and sys.stderr.isatty()

    def advance(self) -> None:
        self.done += 1
        if self.enabled:
            sys.stderr.write(f"\rTransforming... {min(100, 100 * self.done // self.total):3d}%")
            sys.stderr.flush()

    def close(self) -> None:
        if self.enabled and self.done:
            sys.stderr.write("\n")


def run_transform(args: argparse.Namespace) -> int:
    # Imported here so --help doesn't pay for laspy/csrsrs start-up.
    from las_trx.transformation import count_chunks, transform_file

    _configure_logging(args.quiet, args.verbose)
    try:
        config = resolve_config(args)
        check_paths(args.input, args.output, overwrite=args.overwrite)
    except UsageError as e:
        logger.error(str(e))
        return EXIT_USAGE

    if args.save_config:
        try:
            save_config_to_file(config, args.save_config)
        except ConfigFileError:
            return EXIT_FAILED

    if not args.skip_grid_sync:
        _sync_grids()

    logger.info(f"{_describe(config.origin)} -> {_describe(config.destination)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    progress = _ProgressLine(0, enabled=False)
    try:
        progress = _ProgressLine(count_chunks(args.input), enabled=not args.quiet)
        transform_file(config, args.input, args.output, on_chunk=progress.advance)
    except KeyboardInterrupt:
        progress.close()
        args.output.unlink(missing_ok=True)
        logger.error("Interrupted; partial output removed")
        return EXIT_INTERRUPTED
    except Exception as e:
        progress.close()
        args.output.unlink(missing_ok=True)
        logger.error(str(e))
        return EXIT_FAILED
    progress.close()
    logger.info(f"Wrote {args.output}")
    return EXIT_OK
