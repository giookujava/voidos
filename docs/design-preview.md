# Design Preview

Fast visual check of the GNOME design, separate from the security pipeline.

**Visual preview only.** Not a security test, not a release build. The
security pipeline (`build-iso.yml`: ISO + VM security tests) runs
independently and is the only basis for merging into `main`.

## How it works (`.github/workflows/design-preview.yml`)

1. Downloads the newest already-built ISO (artifact `void-os-iso` of
   `phase3/design`, else `main`) and verifies its SHA-256 — no rebuild.
2. `tests/vm/make-design-overlay.sh` packs this branch's design files
   (compiled dconf database, wallpaper, icons, avatar, GNOME Shell extension;
   rendered with the same `scripts/render-design-assets.sh` as the full
   build) into an ext4 image.
3. QEMU boots the ISO's kernel with `persistence`; live-boot overlays the
   design files (union mounts). The overlay is unencrypted test data.
4. `tests/vm/design-tour.py` takes real screenshots and checks them (blank,
   identical, frozen capture, wallpaper, Dash to Dock state, About, lock).
5. OCR privacy gate, then the `design-preview-screenshots` artifact.

Runs on pushes to `phase3/**` that touch design files, or manually.
Typical duration: ISO download ~1–2 min + overlay seconds + tour ~10 min.

## Limits

* New Debian packages (fonts, extensions) and GRUB theme changes need a full
  ISO build first; the preview boots whatever the base ISO contains.
* The boot-menu screenshot shows the base ISO's GRUB theme.
