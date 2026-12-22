"""Keep the offline suite independent of deployment settings and mounted data."""
import os
import tempfile
import pytest

for name in list(os.environ):
    if name.startswith(('TORN_API_KEY', 'AUCTION_')) or name in ('DATABASE_URL', 'BOT_TOKEN'):
        os.environ.pop(name)

_storage = tempfile.TemporaryDirectory(prefix='market-offline-')
os.environ['MARKET_DATA_DIR'] = _storage.name


def pytest_sessionfinish(session, exitstatus):
    _storage.cleanup()


@pytest.fixture(scope="session")
def disposable_postgres():
    """One verified local server per run. Each scenario retains its own fresh schema."""
    from test_auction_database import start_cluster
    yield from start_cluster()
