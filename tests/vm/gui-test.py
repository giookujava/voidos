#!/usr/bin/python3 -I
"""GNOME GUI test for VOID OS in an isolated QEMU VM.

Drives the real desktop through QMP (screendump + send-key) and reads the
screen with tesseract OCR. Steps:

  1. GNOME Shell starts (journal on the serial console)
  2. the first-login session-password dialog appears (SR-01)
  3. a password is typed into the dialog; void-status must then report
     session_password=protected (token consumed, default password gone)
  4. Super+L locks the screen; the unlock prompt asks for a password;
     a wrong password does not unlock; the session password does
  5. Tor Browser is started from the Activities search and its window shows up

Each step is PASS / FAILED with the evidence used. OCR is heuristic: a
FAILED step means "not observed", and the screenshots in <outdir> show what
the screen looked like. Nothing here is treated as proof beyond what it
observed.

Usage: gui-test.py <iso> <outdir> <repo>
Requires: qemu-system-x86_64, xorriso, tesseract (tesseract-ocr).
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

PASSWORD = "voidgui2468test"   # throw-away VM-only test value
WRONG = "notthepassword1"


class QMP:
    def __init__(self, path: str, timeout: float = 120):
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.connect(path)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)
        self.file = self.sock.makefile("rwb")
        self._read()  # greeting
        self.cmd("qmp_capabilities")

    def _read(self):
        while True:
            line = self.file.readline()
            if not line:
                raise RuntimeError("QMP connection closed")
            msg = json.loads(line)
            if "event" not in msg:
                return msg

    def cmd(self, name, **args):
        self.file.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
        self.file.flush()
        reply = self._read()
        if "error" in reply:
            raise RuntimeError(f"QMP {name}: {reply['error']}")
        return reply.get("return")

    def click(self, x: int, y: int, width: int, height: int):
        """Left click at screen pixel (x, y) through the virtio tablet."""
        ax = max(0, min(32767, int(x * 32767 / max(1, width - 1))))
        ay = max(0, min(32767, int(y * 32767 / max(1, height - 1))))
        self.cmd("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": ax}},
            {"type": "abs", "data": {"axis": "y", "value": ay}}])
        time.sleep(0.2)
        for down in (True, False):
            self.cmd("input-send-event", events=[
                {"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(0.1)
        time.sleep(0.4)

    def keys(self, *qcodes, hold_ms: int = 80):
        self.cmd("send-key", keys=[{"type": "qcode", "data": k} for k in qcodes], **{"hold-time": hold_ms})
        time.sleep(0.12)

    def type(self, text: str):
        for ch in text:
            if ch.isalnum():
                self.keys(ch.lower()) if not ch.isupper() else self.keys("shift", ch.lower())
            elif ch == " ":
                self.keys("spc")
            else:
                raise ValueError(f"cannot type {ch!r}")


class GuiTest:
    def __init__(self, iso: str, outdir: str, repo: str):
        self.iso, self.outdir, self.repo = iso, outdir, repo
        self.work = tempfile.mkdtemp()
        self.serial = os.path.join(self.work, "serial.log")
        self.results = []
        self.shot_n = 0
        # Overridable: design-tour.py uses a laptop-like 1600x900 mode.
        # virtio-gpu: QEMU screendump reads the real scanout (std VGA returned
        # stale frames while GNOME page-flipped — identical screenshots).
        self.display_args = ["-device", "virtio-vga,xres=1600,yres=900", "-vga", "none"]
        # Design Preview: extra disk (design overlay) and boot options.
        self.extra_qemu_args = []
        self.extra_cmdline = []
        os.makedirs(outdir, exist_ok=True)

    # --- VM ---------------------------------------------------------------------
    def boot(self):
        listing = subprocess.run(["xorriso", "-indev", self.iso, "-find", "/live", "-type", "f"],
                                 capture_output=True, text=True).stdout.replace("'", "").split()
        kernel = next(p for p in listing if p.startswith("/live/vmlinuz"))
        initrd = next(p for p in listing if p.startswith("/live/initrd"))
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", self.iso,
                        "-extract", kernel, f"{self.work}/vmlinuz",
                        "-extract", initrd, f"{self.work}/initrd.img"],
                       check=True, capture_output=True)
        cmdline = []
        with open(os.path.join(self.repo, "kernel", "cmdline.conf"), encoding="utf-8") as fh:
            for line in fh:
                line = line.split("#", 1)[0].strip()
                if line and line != "quiet":
                    cmdline.append(line)
        cmdline += ["console=ttyS0,115200", "systemd.journald.forward_to_console=1"]
        cmdline += self.extra_cmdline
        accel = ["-enable-kvm", "-cpu", "host"] if os.access("/dev/kvm", os.W_OK) else []
        self.qemu = subprocess.Popen(
            ["qemu-system-x86_64", *accel, "-m", "4096", "-smp", "2",
             "-display", "none", *self.display_args,
             "-cdrom", self.iso, "-kernel", f"{self.work}/vmlinuz",
             "-initrd", f"{self.work}/initrd.img", "-append", " ".join(cmdline),
             "-nic", "user,model=virtio-net-pci", "-device", "virtio-tablet-pci",
             *self.extra_qemu_args,
             "-serial", f"file:{self.serial}",
             "-qmp", f"unix:{self.work}/qmp.sock,server=on,wait=off"])
        self.qmp = QMP(f"{self.work}/qmp.sock")

    def stop(self):
        try:
            self.qmp.cmd("quit")
        except Exception:
            pass
        try:
            self.qemu.wait(timeout=20)
        except Exception:
            self.qemu.kill()

    # --- evidence ---------------------------------------------------------------
    def serial_text(self) -> str:
        try:
            with open(self.serial, "rb") as fh:
                return fh.read().decode("utf-8", "replace")
        except OSError:
            return ""

    def wait_serial(self, pattern: str, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if re.search(pattern, self.serial_text()):
                return True
            time.sleep(5)
        return False

    def last_summary(self) -> str:
        found = re.findall(r"void-status: overall=[^\r\n]*", self.serial_text())
        return found[-1] if found else ""

    def screen(self, label: str) -> str:
        self.shot_n += 1
        path = os.path.join(self.outdir, f"{self.shot_n:02d}-{label}.png")
        self.qmp.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        out = subprocess.run(["tesseract", path, "stdout", "--psm", "11"],
                             capture_output=True, text=True).stdout
        with open(path[:-4] + ".txt", "w", encoding="utf-8") as fh:
            fh.write(out)
        return out

    def wait_screen(self, pattern: str, label: str, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        text = ""
        while time.monotonic() < deadline:
            text = self.screen(label)
            if re.search(pattern, text, re.I):
                return text
            time.sleep(8)
        return ""

    def word_boxes(self, label: str):
        """Screenshot + tesseract TSV -> [(text, left, top, width, height)], (W, H)."""
        self.shot_n += 1
        path = os.path.join(self.outdir, f"{self.shot_n:02d}-{label}.png")
        self.qmp.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        with open(path, "rb") as fh:
            head = fh.read(24)
        size = (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big"))
        tsv = subprocess.run(["tesseract", path, "stdout", "--psm", "11", "tsv"],
                             capture_output=True, text=True).stdout
        boxes = []
        for row in tsv.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) == 12 and cols[11].strip():
                boxes.append((cols[11].strip(), int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])))
        # The privacy gate withholds screenshots without OCR text: store it.
        with open(path[:-4] + ".txt", "w", encoding="utf-8") as fh:
            fh.write(" ".join(b[0] for b in boxes) + "\n")
        return boxes, size

    def fill_field(self, label_regex: str, text: str, label: str) -> bool:
        """Click to the right of the OCR'd field label and type text."""
        boxes, (w, h) = self.word_boxes(label)
        for word, left, top, bw, bh in boxes:
            if re.search(label_regex, word):  # case-sensitive: field labels are capitalised
                self.qmp.click(left + bw + 180, top + bh // 2, w, h)
                self.qmp.keys("ctrl", "a")
                self.qmp.type(text)
                return True
        # Fall back to the keyboard if the label was not recognised.
        self.qmp.type(text)
        self.qmp.keys("tab")
        return False

    def click_word(self, word_regex: str, label: str) -> bool:
        """Click the centre of the first OCR word matching word_regex."""
        boxes, (w, h) = self.word_boxes(label)
        for word, left, top, bw, bh in boxes:
            if re.search(word_regex, word):
                self.qmp.click(left + bw // 2, top + bh // 2, w, h)
                return True
        return False

    def submit_session_password(self) -> str:
        """Fill the SR-01 dialog (click into each field) and press its button."""
        p = self.fill_field(r"^Password$", PASSWORD, "password-dialog")
        c = self.fill_field(r"^Confirm$", PASSWORD, "password-dialog")
        # "Set password" is the dialog's OK button; Enter in a password entry
        # does not necessarily activate it.
        b = self.click_word(r"^Set$", "password-dialog-button")
        if not b:
            self.qmp.keys("ret")
        time.sleep(6)
        return f"labels found: Password={p} Confirm={c}; button clicked={b}"

    def record(self, ok: bool, name: str, evidence: str):
        self.results.append((ok, name, evidence))
        print(f"{'PASS  ' if ok else 'FAILED'}  {name} — {evidence}", flush=True)

    # --- steps --------------------------------------------------------------------
    def run(self) -> int:
        self.boot()
        try:
            ok = self.wait_serial(r"GNOME Shell started", 900)
            self.record(ok, "GNOME desktop starts", "journal: 'GNOME Shell started'" if ok
                        else "no 'GNOME Shell started' within 900 s")
            if not ok:
                self.screen("no-desktop")
                return self.finish()

            text = self.wait_screen(r"session password|choose a password", "password-dialog", 180)
            self.record(bool(text), "SR-01 session-password dialog shown at login",
                        "OCR found the dialog text" if text else "dialog text not seen on screen")
            if text:
                found = self.submit_session_password()
                after = " ".join(self.screen("after-password").split())[:160]
                ok = self.wait_serial(r"void-status: overall=[^\r\n]*session_password=protected", 200)
                self.record(ok, "SR-01 session password set (token consumed)",
                            "void-status: session_password=protected" if ok
                            else f"{found}; screen after submit: '{after}'")

            # Screen lock
            self.qmp.keys("meta_l", "l")
            time.sleep(6)
            self.screen("locked")
            self.qmp.keys("spc")
            time.sleep(4)
            prompt = self.wait_screen(r"password", "unlock-prompt", 40)
            self.record(bool(prompt), "screen lock shows a password prompt",
                        "OCR found 'Password' on the lock screen" if prompt else "no password prompt seen")
            if prompt:
                self.qmp.type(WRONG)
                self.qmp.keys("ret")
                time.sleep(6)
                still = self.wait_screen(r"password|sorry|try again", "after-wrong-password", 20)
                self.record(bool(still), "wrong password does not unlock",
                            "lock screen still shown" if still else "lock screen no longer visible")
                self.qmp.type(PASSWORD)
                self.qmp.keys("ret")
                time.sleep(8)
                after = self.screen("after-correct-password")
                unlocked = not re.search(r"\bpassword\b", after, re.I)
                self.record(unlocked, "session password unlocks the screen",
                            "password prompt gone" if unlocked else "password prompt still visible")

            # Tor Browser
            self.qmp.keys("meta_l")
            time.sleep(3)
            self.qmp.type("tor browser")
            time.sleep(3)
            self.screen("search")
            self.qmp.keys("ret")
            time.sleep(45)
            text = self.wait_screen(r"tor browser|explore|privately|onion", "tor-browser", 240)
            self.record(bool(text), "Tor Browser window opens",
                        "OCR found Tor Browser text after launch" if text else "no Tor Browser window seen")
            not_avail = "Tor Browser is not available" in self.serial_text()
            if not_avail:
                self.record(False, "Tor Browser bundled", "launcher reported it is not available")
            return self.finish()
        finally:
            self.stop()

    def finish(self) -> int:
        summary = self.last_summary()
        lines = [f"{'PASS' if ok else 'FAILED'}: {name} ({ev})" for ok, name, ev in self.results]
        if summary:
            lines.append(summary)
        with open(os.path.join(self.outdir, "results.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            level = "notice" if all(ok for ok, _, _ in self.results) else "error"
            msg = "%0A".join(l.replace("%", "%25")[:200] for l in lines)
            title = getattr(self, "title", "GUI test (GNOME, session password, lock screen, Tor Browser)")
            print(f"::{level} title={title}::{msg}")
        return 0 if self.results and all(ok for ok, _, _ in self.results) else 1


def main(argv):
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    return GuiTest(argv[1], argv[2], argv[3]).run()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
