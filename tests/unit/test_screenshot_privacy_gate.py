"""Unit tests for tests/vm/screenshot-privacy-gate.py."""

import importlib.machinery
import importlib.util
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader(
    "gate", os.path.join(HERE, "..", "vm", "screenshot-privacy-gate.py"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
gate = importlib.util.module_from_spec(_spec)
_loader.exec_module(gate)


class GateTests(unittest.TestCase):
    def test_gate(self):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            shots = {"clean": "VOID OS Privacy by Design 12:34",
                     "ip": "Your IP 203.0.113.7",
                     "mac": "ether 52:54:00:12:34:56",
                     "mail": "contact someone@example.org",
                     "pw": "password: void gui 2468 test",
                     "token": "session token abc"}
            for name, text in shots.items():
                open(os.path.join(src, name + ".png"), "wb").close()
                with open(os.path.join(src, name + ".txt"), "w") as fh:
                    fh.write(text)
            open(os.path.join(src, "noocr.png"), "wb").close()
            out = io.StringIO()
            with redirect_stdout(out):
                gate.main(["x", src, dst, "voidgui2468test"])
            self.assertEqual(sorted(os.listdir(dst)), ["clean.png", "clean.txt"])
            self.assertEqual(out.getvalue().count("WITHHELD"), 6)


if __name__ == "__main__":
    unittest.main()
