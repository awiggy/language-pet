import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QLockFile

from src.qt_desk_pet import InstanceLockError, acquire_instance_lock


class SingleInstanceLockTests(unittest.TestCase):
    def test_second_instance_does_not_replace_live_instance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "language-pet.lock"
            first = acquire_instance_lock(lock_path)
            self.assertIsNotNone(first)
            try:
                self.assertIsNone(acquire_instance_lock(lock_path))
                self.assertTrue(first.isLocked())
            finally:
                first.unlock()

    def test_corrupt_lock_file_is_recovered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "language-pet.lock"
            lock_path.write_text("not a valid QLockFile", encoding="utf-8")
            lock = acquire_instance_lock(lock_path)
            self.assertIsNotNone(lock)
            lock.unlock()

    def test_lock_from_terminated_process_is_recovered(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "language-pet.lock"
            child_code = (
                "import sys,time; from PySide6.QtCore import QLockFile; "
                "lock=QLockFile(sys.argv[1]); lock.setStaleLockTime(0); "
                "print('locked' if lock.tryLock(0) else 'failed', flush=True); "
                "time.sleep(60)"
            )
            child = subprocess.Popen(
                [sys.executable, "-c", child_code, str(lock_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                self.assertEqual(child.stdout.readline().strip(), "locked")
            finally:
                child.terminate()
                child.communicate(timeout=10)
                child.stdout.close()
                child.stderr.close()

            recovered = acquire_instance_lock(lock_path)
            self.assertIsNotNone(recovered)
            recovered.unlock()

    def test_permission_error_is_not_reported_as_existing_instance(self) -> None:
        class FailingLock:
            def __init__(self, _path):
                pass

            def setStaleLockTime(self, _milliseconds):
                pass

            def tryLock(self, _milliseconds):
                return False

            def error(self):
                return QLockFile.LockError.PermissionError

        with self.assertRaises(InstanceLockError):
            acquire_instance_lock("unused", FailingLock)


if __name__ == "__main__":
    unittest.main()
