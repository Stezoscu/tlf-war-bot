import json
import pytest
from utils.atomic import atomic_open

def test_failed_write_preserves_original(tmp_path):
    path = tmp_path / 'bank.json'
    path.write_text('{"1": -10}')
    with pytest.raises(RuntimeError):
        with atomic_open(path) as f:
            f.write('broken')
            raise RuntimeError()
    assert json.loads(path.read_text()) == {'1': -10}
    assert list(tmp_path.iterdir()) == [path]

def test_successful_replace(tmp_path):
    path = tmp_path / 'bank.json'
    with atomic_open(path) as f:
        json.dump({'1': 20}, f)
    assert json.loads(path.read_text()) == {'1': 20}

def test_bank_negative_balance(tmp_path, monkeypatch):
    from utils import bank
    monkeypatch.setattr(bank, 'BANK_FILE', str(tmp_path / 'bank.json'))
    bank.initialise_bank_file()
    bank.update_balance(1, -50)
    bank.initialise_bank_file()
    bank.update_balance(1, 20)
    assert bank.get_balance(1) == -30
