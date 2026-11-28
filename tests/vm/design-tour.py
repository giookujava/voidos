#!/usr/bin/python3 -I
"""VOID OS design test: real screenshots from QEMU, with real checks.

A PNG file existing proves nothing. Every step below is checked:

  * no screenshot may be blank/uniform;
  * a screenshot taken after an action must differ from the one before it;
  * the display capture must not be frozen (the top-bar clock changes);
  * the desktop must show the wallpaper (silver contours + centred logo),
    not a solid colour;
  * Dash to Dock must be active (state reported by GNOME Shell's extension
    manager through the VOID privacy indicator's diagnostic journal line);
  * Settings > About must show "VOID OS"; the lock screen must ask for a
    password.

Screenshots (PNG + OCR text) go to <outdir>; results to <outdir>/results.txt
and a GitHub annotation. Exit status 1 if any check fails.

  00-boot-menu  01-session-password  02-desktop  02b-desktop-later
  03-overview   04-app-grid          05-settings-about  06-settings-privacy
  07-lock-screen  08-unlock-prompt   09-tor-browser

Usage: design-tour.py <iso> <outdir> <repo> [--overlay <design-overlay.img>]
Requires: qemu, xorriso, tesseract, python3-pil.
"""

from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("gui_test", os.path.join(HERE, "gui-test.py"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
gui = importlib.util.module_from_spec(_spec)
_loader.exec_module(gui)

DISPLAY = ["-device", "virtio-vga,xres=1600,yres=900", "-vga", "none"]
TOPBAR = 34  # px


# --------------------------------------------------------------------------- image checks

def pixels_hash(path: str) -> str:
    with Image.open(path) as im:
        return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()


def stddev(path: str, box=None) -> float:
    with Image.open(path) as im:
        g = im.convert("L")
        if box:
            g = g.crop(box)
        return ImageStat.Stat(g).stddev[0]


def is_blank(path: str) -> bool:
    return stddev(path) < 2.0


def bright_pixels(path: str, box, threshold: int = 120) -> int:
    with Image.open(path) as im:
        g = im.convert("L").crop(box)
        return sum(1 for v in g.getdata() if v >= threshold)


def region_differs(a: str, b: str, box) -> bool:
    with Image.open(a) as ia, Image.open(b) as ib:
        return ia.convert("RGB").crop(box).tobytes() != ib.convert("RGB").crop(box).tobytes()


def boot_menu(iso: str, outdir: str) -> str:
    """Boot the ISO through SeaBIOS and capture the GRUB menu."""
    work = tempfile.mkdtemp()
    qmp_path = os.path.join(work, "qmp.sock")
    accel = ["-enable-kvm"] if os.access("/dev/kvm", os.W_OK) else []
    vm = subprocess.Popen(["qemu-system-x86_64", *accel, "-m", "2048", "-display", "none",
                           "-vga", "std", "-cdrom", iso, "-boot", "d", "-nic", "none",
                           "-qmp", f"unix:{qmp_path},server=on,wait=off"])
    path = os.path.join(outdir, "00-boot-menu.png")
    try:
        q = gui.QMP(qmp_path)
        time.sleep(12)
        q.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        ocr(path)
        q.cmd("quit")
    finally:
        try:
            vm.wait(timeout=20)
        except Exception:
            vm.kill()
    return path


def ocr(path: str) -> str:
    text = subprocess.run(["tesseract", path, "stdout", "--psm", "11"],
                          capture_output=True, text=True).stdout
    with open(path[:-4] + ".txt", "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


# --------------------------------------------------------------------------- tour

class Tour(gui.GuiTest):
    title = "Design test (real screenshots, checked)"

    def shot(self, name: str) -> str:
        path = os.path.join(self.outdir, f"{name}.png")
        self.qmp.cmd("screendump", filename=path, format="png")
        time.sleep(0.5)
        ocr(path)
        print(f"captured {name}", flush=True)
        return path

    def expect_change(self, prev: str, cur: str, what: str):
        changed = pixels_hash(prev) != pixels_hash(cur)
        blank = is_blank(cur)
        self.record(changed and not blank, f"{what}: screen changed and is not blank",
                    "ok" if changed and not blank else
                    ("identical to the previous screenshot" if not changed else "blank screenshot"))

    def search_and_open(self, query: str, wait: float):
        self.qmp.keys("meta_l")
        time.sleep(2)
        self.qmp.type(query)
        time.sleep(3)
        self.qmp.keys("ret")
        time.sleep(wait)

    def run(self) -> int:
        self.display_args = DISPLAY
        self.boot()
        try:
            ok = self.wait_serial(r"GNOME Shell started", 900)
            self.record(ok, "GNOME Shell starts", "journal" if ok else "not within 900 s")
            if not ok:
                self.shot("no-desktop")
                return self.finish()
            time.sleep(25)
            s1 = self.shot("01-session-password")
            self.record(not is_blank(s1), "first screen is not blank", "ok" if not is_blank(s1) else "blank")
            dialog = self.wait_screen(r"session password|choose a password", "dialog", 60)
            if dialog:
                info = self.submit_session_password()
                self.record(True, "session-password dialog submitted", info)
            else:
                self.record(False, "session-password dialog visible", "not found by OCR")
            time.sleep(8)

            s2 = self.shot("02-desktop")
            w, h = Image.open(s2).size
            body = (0, TOPBAR, w, h)
            centre = (w // 2 - 260, h // 2 - 260, w // 2 + 260, h // 2 + 260)
            logo_px = bright_pixels(s2, centre)
            sd = stddev(s2, body)
            # A window in the centre (e.g. the dialog still open) would also
            # produce bright pixels: only judge the wallpaper on a clear desktop.
            covered = bool(re.search(r"session password|choose a password",
                                     open(s2[:-4] + ".txt", encoding="utf-8").read(), re.I))
            self.record(not covered and logo_px > 400 and sd > 3.0,
                        "wallpaper rendered (contours + centred logo)",
                        "dialog still covers the desktop" if covered else
                        f"bright pixels in centre={logo_px}, stddev={sd:.1f}")

            dock = re.findall(r"void-design: dash-to-dock state=(\S+)(.*)", self.serial_text())
            state = dock[-1][0] if dock else "no report"
            self.record(state == "1", "Dash to Dock active",
                        f"extension state={state}{dock[-1][1][:80] if dock else ''} (1 = active)")

            time.sleep(70)
            s2b = self.shot("02b-desktop-later")
            moving = region_differs(s2, s2b, (0, 0, w, TOPBAR))
            self.record(moving, "display capture is live (top-bar clock changed after 70 s)",
                        "ok" if moving else "top bar identical: capture frozen or clock stopped")

            self.qmp.keys("meta_l")
            time.sleep(3)
            s3 = self.shot("03-overview")
            self.expect_change(s2b, s3, "Activities overview opens")
            self.qmp.keys("meta_l")
            time.sleep(3)
            s4 = self.shot("04-app-grid")
            self.expect_change(s3, s4, "application launcher (app grid) opens")
            self.qmp.keys("esc")
            time.sleep(1)
            self.qmp.keys("esc")
            time.sleep(2)

            self.search_and_open("about", 20)
            s5 = self.shot("05-settings-about")
            self.expect_change(s4, s5, "Settings > About opens")
            about = open(s5[:-4] + ".txt", encoding="utf-8").read()
            self.record(bool(re.search(r"VOID", about)), "About shows VOID OS",
                        "OCR found 'VOID'" if re.search(r"VOID", about) else "no 'VOID' in OCR text")
            self.qmp.keys("ctrl", "q")
            time.sleep(3)
            self.search_and_open("privacy", 15)
            s6 = self.shot("06-settings-privacy")
            self.expect_change(s5, s6, "Settings > Privacy opens")
            self.qmp.keys("ctrl", "q")
            time.sleep(3)

            self.qmp.keys("meta_l", "l")
            time.sleep(6)
            s7 = self.shot("07-lock-screen")
            self.expect_change(s6, s7, "screen locks")
            self.qmp.keys("spc")
            time.sleep(4)
            s8 = self.shot("08-unlock-prompt")
            prompt = open(s8[:-4] + ".txt", encoding="utf-8").read()
            self.record(bool(re.search(r"Password", prompt)), "unlock prompt asks for a password",
                        "ok" if re.search(r"Password", prompt) else "no 'Password' on screen")
            self.qmp.type(gui.PASSWORD)
            self.qmp.keys("ret")
            time.sleep(8)

            self.search_and_open("tor browser", 90)
            s9 = self.shot("09-tor-browser")
            self.expect_change(s8, s9, "Tor Browser window")
            return self.finish()
        finally:
            self.stop()


def main(argv):
    overlay = None
    if "--overlay" in argv:
        i = argv.index("--overlay")
        overlay = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    iso, outdir, repo = argv[1:]
    os.makedirs(outdir, exist_ok=True)
    pre = []
    try:
        menu = boot_menu(iso, outdir)
        ok = not is_blank(menu) and "VOID" in open(menu[:-4] + ".txt", encoding="utf-8").read()
        pre.append((ok, "boot menu shows the VOID OS theme", "ok" if ok else "blank or no 'VOID'"))
    except Exception as exc:
        pre.append((False, "boot menu captured", repr(exc)))
    tour = Tour(iso, outdir, repo)
    if overlay:
        # Design Preview: overlay the branch's design files on a prebuilt ISO
        # through live-boot persistence (union). Visual preview only.
        tour.extra_qemu_args = ["-drive", f"file={overlay},format=raw,if=virtio"]
        tour.extra_cmdline = ["persistence"]
    tour.results.extend(pre)
    for ok, name, ev in pre:
        print(f"{'PASS  ' if ok else 'FAILED'}  {name} — {ev}", flush=True)
    try:
        return tour.run()
    except Exception as exc:
        tour.record(False, "design tour ran to the end", repr(exc))
        return tour.finish()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
