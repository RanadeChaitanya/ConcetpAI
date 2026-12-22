from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser
from sandbox.verify import chromium


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with chromium() as browser:
        yield browser
