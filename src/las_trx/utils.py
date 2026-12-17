import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import requests
from loguru import logger

from las_trx.constants import NetworkConstants


def resource_path(relative_path: str) -> str:
    """Get absolute path to resource, works for dev and for PyInstaller.

    Args:
        relative_path: Path relative to the application root

    Returns:
        Absolute path to the resource
    """
    base_path = getattr(sys, "_MEIPASS", Path(__file__).parent)
    return str((Path(base_path) / relative_path).resolve())


def fetch_releases() -> list[Mapping[str, Any]] | None:
    """Fetch LAS-TRX releases from GitHub, newest first. Returns None if the request fails."""
    try:
        response = requests.get(
            "https://api.github.com/repos/HakaiInstitute/LAS-TRX/releases",
            headers=NetworkConstants.GITHUB_API_HEADERS,
            timeout=NetworkConstants.GITHUB_API_TIMEOUT,
        )
    except requests.RequestException as e:
        logger.warning(f"Failed to fetch version information: {e}")
        return None

    if response.status_code != requests.codes.ok:
        logger.warning(f"GitHub API request failed with status {response.status_code}")
        return None
    return response.json()


def release_version(release: Mapping[str, Any]) -> str:
    """The release's version without the tag's "v" prefix, e.g. "0.7.1" for tag "v0.7.1"."""
    return release["tag_name"].removeprefix("v")


def choose_upgrade(current_version: str, releases: list[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """Pick the newest stable release that is newer than ``current_version``.

    ``releases`` is newest first, as GitHub returns them. If ``current_version`` isn't among them,
    every stable release counts as newer.
    """
    versions = [release_version(r) for r in releases]
    newer = releases[: versions.index(current_version)] if current_version in versions else releases
    stable = [r for r in newer if not r["prerelease"] and not r["draft"]]
    return stable[0] if stable else None


def get_upgrade_version(current_version: str) -> Mapping[str, Any] | None:
    """Check GitHub for a newer stable release. Returns None if there isn't one or the check fails."""
    releases = fetch_releases()
    upgrade = choose_upgrade(current_version, releases) if releases else None
    if upgrade:
        logger.info(f"Upgrade available: {upgrade['tag_name']}")
    return upgrade
