import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from fake_device import FakeDevice  # noqa: E402

from revivemydroid.backup import backup  # noqa: E402


@pytest.fixture
def dev():
    return FakeDevice()


@pytest.fixture
def session(dev, tmp_path):
    return backup(dev, tmp_path / "backups")
