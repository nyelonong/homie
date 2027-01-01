from pathlib import Path
import os
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "laptop-check.sh"


class LaptopCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.bin = Path(directory.name)
        cls.fake("sysctl", 'echo "total = 13312.00M  used = $SWAP_USED  free = 1.00M  (encrypted)"')
        cls.fake("df", 'printf "Filesystem 1024-blocks Used Available\\n/dev/disk3s5 1 1 %s\\n" "$DISK_KB"')
        cls.fake("ps", 'printf " 500 /bin/small\\n 9437184 /opt/tools/next-server\\n"')
        cls.fake("gui-settings", 'echo "$*" >>"$RECORDED"; exit "${RECORD_EXIT:-0}"')
        cls.fake("date", 'echo "$TODAY"')
        cls.fake("terminal-notifier", 'printf "%s\\n" "$*" >>"$SENT"; exit "${NOTIFY_EXIT:-0}"')

    @classmethod
    def fake(cls, name: str, body: str) -> None:
        path = cls.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def setUp(self) -> None:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.root = Path(home.name)
        self.sent = self.root / "sent"

    def check(self, swap: str = "100.00M", free_gb: int = 300, today: str = "2026-12-22", **extra: str) -> int:
        environment = {
            "PATH": f"{self.bin}{os.pathsep}/usr/bin:/bin",
            "HOME": str(self.root),
            "SENT": str(self.sent),
            "RECORDED": str(self.root / "recorded"),
            "SWAP_USED": swap,
            "DISK_KB": str(free_gb * 1024 * 1024),
            "TODAY": today,
            **extra,
        }
        return subprocess.run(["bash", "-euo", "pipefail", str(SCRIPT)], env=environment, check=False).returncode

    def messages(self) -> list[str]:
        return self.sent.read_text().splitlines() if self.sent.exists() else []

    def test_settings_are_recorded_and_a_failure_there_keeps_the_warnings(self) -> None:
        self.assertEqual(self.check(swap="20000.00M", RECORD_EXIT="1"), 0)
        self.assertEqual((self.root / "recorded").read_text(), "record\n")
        self.assertEqual(len(self.messages()), 1)

    def test_healthy_laptop_is_silent(self) -> None:
        self.assertEqual(self.check(swap="10239.00M", free_gb=100), 0)
        self.assertEqual(self.messages(), [])

    def test_high_swap_names_the_largest_process(self) -> None:
        self.assertEqual(self.check(swap="12595.20M"), 0)
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("12 GB", self.messages()[0])
        self.assertIn("next-server (9 GB)", self.messages()[0])

    def test_low_disk_names_the_free_space(self) -> None:
        self.assertEqual(self.check(free_gb=42), 0)
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("42 GB", self.messages()[0])

    def test_each_cause_is_reported_once_a_day(self) -> None:
        self.check(swap="12595.20M")
        self.check(swap="12595.20M")
        self.assertEqual(len(self.messages()), 1)
        self.check(swap="12595.20M", free_gb=42)
        self.assertEqual(len(self.messages()), 2)
        self.check(swap="12595.20M", today="2026-12-23")
        self.assertEqual(len(self.messages()), 3)

    def test_failed_notification_is_tried_again(self) -> None:
        self.assertNotEqual(self.check(free_gb=42, NOTIFY_EXIT="1"), 0)
        self.check(free_gb=42)
        self.assertEqual(len(self.messages()), 2)

    def test_unreadable_values_fail_loudly(self) -> None:
        self.assertNotEqual(self.check(swap="unknown"), 0)
        self.assertEqual(self.messages(), [])


if __name__ == "__main__":
    unittest.main()
