import json
import os
import subprocess
from typing import Optional

import pytest

# Templates allowed to change without an eeprom_data_version bump
IGNORE_DATA_VERSION_CHECK = []

DATA_VERSION = "eeprom_data_version"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def last_release_tag() -> Optional[str]:
    try:
        return git("describe", "--tags", "--abbrev=0", "--match", "[0-9]*-[0-9]*").strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def resolve(data: dict, read) -> dict:
    """Merge the included template like the EEPROM tooling does."""
    include_name = data.get("include")
    if include_name:
        return json.loads(read(f"templates/{include_name}")) | data

    return data


RELEASE_TAG = last_release_tag()

released_templates = (
    sorted(
        f
        for f in git("ls-tree", "--name-only", RELEASE_TAG).splitlines()
        if f.startswith("revpi-hat-") and f.endswith(".json")
    )
    if RELEASE_TAG
    else []
)


def test_release_tag_available() -> None:
    # Without a tag the version check below would silently test nothing
    assert RELEASE_TAG, "No release tag found, fetch the full history with tags"


@pytest.mark.parametrize("template", released_templates)
def test_data_version_bumped(template: str) -> None:
    """Every released change needs a higher eeprom_data_version."""
    if template in IGNORE_DATA_VERSION_CHECK:
        pytest.skip("Ignore data version check for " + template)

    if not os.path.exists(template):
        pytest.skip(f"{template} was removed")

    def read_released(path: str) -> str:
        return git("show", f"{RELEASE_TAG}:{path}")

    def read_current(path: str) -> str:
        with open(path, "r") as f:
            return f.read()

    released = resolve(json.loads(read_released(template)), read_released)
    current = resolve(json.loads(read_current(template)), read_current)

    released_version = released.pop(DATA_VERSION)
    current_version = current.pop(DATA_VERSION)

    assert current_version >= released_version, (
        f"{DATA_VERSION} decreased from {released_version} to {current_version} "
        f"since {RELEASE_TAG}"
    )

    if current != released:
        changed = sorted(
            k
            for k in released.keys() | current.keys()
            if released.get(k) != current.get(k)
        )
        assert current_version > released_version, (
            f"Content changed since {RELEASE_TAG} ({', '.join(changed)}), "
            f"but {DATA_VERSION} is still {current_version}"
        )
