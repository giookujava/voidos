#!/usr/bin/python3 -I
"""Capture real screenshots of the VOID OS design from a QEMU VM.

Not a pass/fail test: it records what the real system looks like so the
design can be reviewed. Screenshots (PNG) and their OCR text go to <outdir>.

  00-boot-menu          GRUB boot menu (real BIOS boot from the ISO)
  01-session-password   first-login dialog (SR-01) over the desktop
  02-desktop            wallpaper, logo, top bar, privacy indicator, dock
  03-overview           Activities overview
  04-app-grid           application launcher with the app icons
  05-settings-about     System Settings > About (VOID OS name + logo)
  06-settings-privacy   System Settings > Privacy & Security
  07-lock-screen        lock screen
  08-unlock-prompt      unlock prompt
  09-tor-browser        Tor Browser window

Usage: design-tour.py <iso> <outdir> <repo>
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("gui_test", os.path.join(HERE, "gui-test.py"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
gui = importlib.util.module_from_spec(_spec)
_loader.exec_module(gui)

DISPLAY = ["-device", "VGA,xres=1600,yres=900", "-vga", "none"]


def boot_menu(iso: str, outdir: str) -> None:
    """Boot the ISO through SeaBIOS and capture the GRUB menu."""
    work = tempfile.mkdtemp()
    qmp_path = os.path.join(work, "qmp.sock")
    accel = ["-enable-kvm"] if os.access("/dev/kvm", os.W_OK) else []
    vm = subprocess.Popen(["qemu-system-x86_64", *accel, "-m", "2048", "-display", "none",
                           *DISPLAY, "-cdrom", iso, "-boot", "d", "-nic", "none",
                           "-qmp", f"unix:{qmp_path},server=on,wait=off"])
    try:
        q = gui.QMP(qmp_path)
        time.sleep(12)
        path = os.path.join(outdir, "00-boot-menu.png")
        q.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        text = subprocess.run(["tesseract", path, "stdout", "--psm", "11"],
                              capture_output=True, text=True).stdout
        with open(path[:-4] + ".txt", "w", encoding="utf-8") as fh:
            fh.write(text)  # needed by the privacy gate before publishing
        q.cmd("quit")
    finally:
        try:
            vm.wait(timeout=20)
        except Exception:
            vm.kill()


class Tour(gui.GuiTest):
    def shot(self, name: str) -> None:
        path = os.path.join(self.outdir, f"{name}.png")
        self.qmp.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        text = subprocess.run(["tesseract", path, "stdout", "--psm", "11"],
                              capture_output=True, text=True).stdout
        with open(path[:-4] + ".txt", "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"captured {name}", flush=True)

    def search_and_open(self, query: str, wait: float) -> None:
        self.qmp.keys("meta_l")
        time.sleep(2)
        self.qmp.type(query)
        time.sleep(3)
        self.qmp.keys("ret")
        time.sleep(wait)

    def run(self) -> int:
        self.display_args = getattr(self, "display_args_override", DISPLAY)
        self.boot()
        try:
            if not self.wait_serial(r"GNOME Shell started", 900):
                self.shot("no-desktop")
                return 1
            time.sleep(25)
            self.shot("01-session-password")
            self.qmp.type(gui.PASSWORD)
            self.qmp.keys("tab")
            self.qmp.type(gui.PASSWORD)
            self.qmp.keys("ret")
            time.sleep(8)
            self.shot("02-desktop")

            self.qmp.keys("meta_l")
            time.sleep(3)
            self.shot("03-overview")
            self.qmp.keys("meta_l")
            time.sleep(3)
            self.shot("04-app-grid")
            self.qmp.keys("esc")
            time.sleep(1)
            self.qmp.keys("esc")
            time.sleep(2)

            self.search_and_open("about", 20)
            self.shot("05-settings-about")
            self.qmp.keys("ctrl", "q")
            time.sleep(3)
            self.search_and_open("privacy", 15)
            self.shot("06-settings-privacy")
            self.qmp.keys("ctrl", "q")
            time.sleep(3)

            self.qmp.keys("meta_l", "l")
            time.sleep(6)
            self.shot("07-lock-screen")
            self.qmp.keys("spc")
            time.sleep(4)
            self.shot("08-unlock-prompt")
            self.qmp.type(gui.PASSWORD)
            self.qmp.keys("ret")
            time.sleep(6)

            self.search_and_open("tor browser", 90)
            self.shot("09-tor-browser")
            return 0
        finally:
            self.stop()


def main(argv):
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    iso, outdir, repo = argv[1:]
    os.makedirs(outdir, exist_ok=True)
    try:
        boot_menu(iso, outdir)
    except Exception as exc:  # the desktop tour is still useful without it
        print(f"boot menu capture failed: {exc}", file=sys.stderr)
    rc = 1
    try:
        tour = Tour(iso, outdir, repo)
        rc = tour.run()
        if rc != 0:
            # The custom 1600x900 mode may not reach the desktop; retry with
            # the display the GUI test uses successfully.
            print("design tour: retrying with -vga std", flush=True)
            retry = Tour(iso, outdir, repo)
            retry.display_args_override = ["-vga", "std"]
            rc = retry.run()
    except Exception as exc:
        print(f"design tour failed: {exc!r}", flush=True)
    report(outdir, rc)
    return rc


def report(outdir: str, rc: int) -> None:
    """Annotation: which screenshots exist, their size and first OCR words."""
    lines = []
    for name in sorted(os.listdir(outdir)):
        if name.endswith(".png"):
            size = os.path.getsize(os.path.join(outdir, name))
            txt = os.path.join(outdir, name[:-4] + ".txt")
            words = ""
            if os.path.exists(txt):
                with open(txt, encoding="utf-8", errors="replace") as fh:
                    words = " ".join(fh.read().split())[:90]
            lines.append(f"{name} {size // 1024} KB: {words}")
    print("\n".join(lines) or "no screenshots", flush=True)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        msg = "%0A".join(l.replace("%", "%25") for l in lines) or "no screenshots"
        print(f"::notice title=design tour (rc={rc}, {len(lines)} screenshots)::{msg}")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
