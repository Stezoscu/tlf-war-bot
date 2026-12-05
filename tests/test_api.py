import asyncio
import pytest
from utils.api import TornClient, TornError

def test_rejects_invalid_url():
    with pytest.raises(TornError):
        asyncio.run(TornClient().get('https://example.com/?key=secret'))

def test_missing_key():
    with pytest.raises(TornError):
        asyncio.run(TornClient().get('https://api.torn.com/user/?key=None'))

def test_budget():
    async def run():
        c = TornClient(2)
        await c.reserve()
        await c.reserve()
        assert len(c.calls) == 2
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(c.reserve(), .02)
    asyncio.run(run())
