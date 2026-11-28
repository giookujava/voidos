"""Unit tests for /usr/lib/void/void-session-password (SR-01 fix).

A fake `passwd` reproduces Debian's prompts over a real pseudo-terminal, so
the pty driver is exercised exactly as in the live system.
"""

import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "..", "..", "applications", "includes.chroot", "usr", "lib",
                    "void", "void-session-password")
loader = importlib.machinery.SourceFileLoader("void_session_password", PATH)
spec = importlib.util.spec_from_loader(loader.name, loader)
vsp = importlib.util.module_from_spec(spec)
loader.exec_module(vsp)

FAKE_PASSWD = r'''
import sys
expected_old, min_len = sys.argv[1], int(sys.argv[2])
def ask(prompt):
    sys.stdout.write(prompt); sys.stdout.flush()
    return sys.stdin.readline().rstrip("\n")
print("Changing password for void.")
if ask("Current password: ") != expected_old:
    print("passwd: Authentication token manipulation error"); sys.exit(10)
new = ask("New password: ")
if len(new) < min_len:
    print("BAD PASSWORD: The password is shorter than %d characters" % min_len)
    ask("New password: "); sys.exit(1)
if ask("Retype new password: ") != new:
    print("Sorry, passwords do not match."); sys.exit(10)
print("passwd: password updated successfully")
'''


class SessionPasswordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = os.path.join(self.tmp.name, "fake_passwd.py")
        with open(self.fake, "w", encoding="utf-8") as fh:
            fh.write(FAKE_PASSWD)

    def tearDown(self):
        self.tmp.cleanup()

    def argv(self, old="TOKEN123", min_len=8):
        return (sys.executable, "-I", self.fake, old, str(min_len))

    def test_success(self):
        ok, msg = vsp.change_password("TOKEN123", "correct horse battery", self.argv())
        self.assertTrue(ok, msg)

    def test_wrong_token(self):
        ok, msg = vsp.change_password("WRONG", "correct horse battery", self.argv())
        self.assertFalse(ok)
        self.assertIn("error", msg.lower())

    def test_rejected_password_reports_reason_and_hides_secrets(self):
        ok, msg = vsp.change_password("TOKEN123", "short-pw1", self.argv(min_len=12))
        self.assertFalse(ok)
        self.assertIn("BAD PASSWORD", msg)
        self.assertNotIn("TOKEN123", msg)
        self.assertNotIn("short-pw1", msg)

    def test_validate(self):
        self.assertIsNone(vsp.validate("abcdefgh", "abcdefgh"))
        self.assertIsNotNone(vsp.validate("abcdefgh", "abcdefgX"))
        self.assertIsNotNone(vsp.validate("short", "short"))
        self.assertIsNotNone(vsp.validate("abc\ndefgh", "abc\ndefgh"))

    def test_no_token_means_nothing_to_do(self):
        original = vsp.TOKEN_FILE
        vsp.TOKEN_FILE = os.path.join(self.tmp.name, "missing")
        try:
            self.assertEqual(vsp.main(), 0)
        finally:
            vsp.TOKEN_FILE = original


if __name__ == "__main__":
    unittest.main()
