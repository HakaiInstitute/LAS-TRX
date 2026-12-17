from las_trx.utils import choose_upgrade, release_version


def release(tag: str, *, prerelease: bool = False, draft: bool = False) -> dict:
    return {"tag_name": tag, "html_url": f"https://example.test/{tag}", "prerelease": prerelease, "draft": draft}


RELEASES = [  # newest first
    release("0.9.0", draft=True),
    release("0.8.1", prerelease=True),
    release("0.8.0"),
    release("0.7.0"),
    release("0.6.0"),
]


def test_offers_newest_stable_release() -> None:
    assert choose_upgrade("0.6.0", RELEASES)["tag_name"] == "0.8.0"


def test_skips_drafts_and_prereleases() -> None:
    assert choose_upgrade("0.8.0", RELEASES) is None


def test_offers_nothing_on_latest() -> None:
    assert choose_upgrade("0.8.0", RELEASES[2:]) is None


def test_unknown_version_gets_latest_stable() -> None:
    assert choose_upgrade("0.0.0-dev", RELEASES)["tag_name"] == "0.8.0"


# Real tags mix "v0.7.1" with older bare tags like "0.7.0rc3"; __version__ never has the "v".
TAGGED_RELEASES = [  # newest first
    release("v0.8.0rc1", prerelease=True),
    release("v0.7.1"),
    release("v0.7.0"),
    release("0.7.0rc3", prerelease=True),
    release("0.6.0"),
]


def test_matches_current_version_to_v_prefixed_tag() -> None:
    assert choose_upgrade("0.8.0rc1", TAGGED_RELEASES) is None


def test_offers_v_prefixed_release() -> None:
    assert choose_upgrade("0.7.0", TAGGED_RELEASES)["tag_name"] == "v0.7.1"


def test_matches_current_version_to_bare_tag() -> None:
    assert choose_upgrade("0.6.0", TAGGED_RELEASES)["tag_name"] == "v0.7.1"


def test_release_version_drops_v_prefix() -> None:
    assert release_version(release("v0.7.1")) == "0.7.1"
    assert release_version(release("0.6.0")) == "0.6.0"
