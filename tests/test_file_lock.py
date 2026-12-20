import multiprocessing
import os
import tempfile
import time
import unittest
from pathlib import Path

from engine.file_lock import serialized_update


@serialized_update(lambda args, kwargs: Path(args[0]).with_suffix(".lock"))
def _increment_counter(counter_path):
    path = Path(counter_path)
    value = int(path.read_text(encoding="utf-8"))
    time.sleep(0.02)
    path.write_text(str(value + 1), encoding="utf-8")


def _increment_worker(counter_path, count):
    for _ in range(count):
        _increment_counter(counter_path)


class CrossProcessFileLockTests(unittest.TestCase):
    def test_advisory_lock_prevents_lost_updates_across_processes(self):
        with tempfile.TemporaryDirectory() as temp:
            counter = Path(temp) / "counter.txt"
            counter.write_text("0", encoding="utf-8")
            context = multiprocessing.get_context("spawn")
            workers = [
                context.Process(target=_increment_worker, args=(str(counter), 12))
                for _ in range(4)
            ]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(15)
            self.assertTrue(all(worker.exitcode == 0 for worker in workers))
            self.assertEqual(counter.read_text(encoding="utf-8"), "48")

    def test_lock_file_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            counter = Path(temp) / "counter.txt"
            counter.write_text("0", encoding="utf-8")
            outside = Path(temp) / "outside"
            outside.write_text("not a lock", encoding="utf-8")
            lock = counter.with_suffix(".lock")
            lock.symlink_to(outside)
            with self.assertRaises(OSError):
                _increment_counter(str(counter))


if __name__ == "__main__":
    unittest.main()
