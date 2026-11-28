"""run_forecast.Lock: a killed run's lock is taken over, a live one blocks (offline)."""
import os

import pytest

import run_forecast as rf


def test_lock_of_a_dead_process_is_taken_over(tmp_path):
    lock = tmp_path / "run.lock"
    lock.write_text("999999999", encoding="utf-8")       # no such process
    assert rf.lock_stale(lock)
    with rf.Lock(lock):
        assert lock.read_text(encoding="utf-8") == str(os.getpid())
    assert not lock.exists()


def test_lock_of_a_live_process_blocks(tmp_path):
    lock = tmp_path / "run.lock"
    lock.write_text(str(os.getpid()), encoding="utf-8")  # this test process is alive
    assert not rf.lock_stale(lock)
    with pytest.raises(SystemExit, match="in progress"):
        with rf.Lock(lock):
            pass
    assert lock.exists()
