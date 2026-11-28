# Writing VOID OS to a USB stick on Windows

You need a USB stick of **8 GB or more**. **Everything on the stick is
erased.** Your computer's internal disk and Windows are not changed.

## 1. Verify the download

Put the ISO, `SHA256SUMS` and `SHA256SUMS.asc` in one folder and open
PowerShell there.

**Checksum** (detects corrupted downloads):

```powershell
Get-FileHash .\void-os-<version>-amd64.iso -Algorithm SHA256
```

Compare the result with the line for the ISO in `SHA256SUMS`. They must match
exactly.

**Signature** (detects tampered downloads — the checksum alone does not):
install [Gpg4win](https://www.gpg4win.org/), import the VOID OS release key
(published with the first release), verify its fingerprint through a second
channel, then:

```powershell
gpg --verify SHA256SUMS.asc SHA256SUMS
```

Only continue if it reports **Good signature** from the VOID OS release key.

## 2. Write the image

**Option A — Rufus** (<https://rufus.ie/>)

1. Select the USB stick under *Device* and the VOID OS ISO under *Boot selection*.
2. Click **START**. When Rufus asks how to write the hybrid image, choose
   **"Write in DD Image mode"**. (ISO mode modifies the boot files and is not
   supported.)
3. Confirm that the stick will be erased.

**Option B — balenaEtcher** (<https://etcher.balena.io/>)

*Flash from file* → select the ISO → *Select target* → the USB stick → *Flash*.

After writing, Windows may say the stick needs formatting. **Do not format
it** — Windows cannot read the Linux filesystem; that is expected.

## 3. Boot from the stick

1. **BitLocker users: have your BitLocker recovery key ready.** Changing boot
   settings can make Windows ask for it on the next start.
2. Plug in the stick and restart. Open the boot menu with the vendor key,
   commonly **F12** (Dell, Lenovo), **F9** (HP), **F8** (ASUS), **F11** (MSI),
   **Esc** or **F10**. Alternatively, in Windows: *Settings → System →
   Recovery → Advanced startup → Restart now → Use a device*.
3. Choose the USB stick (the *UEFI:* entry if there are two).
4. In the VOID OS menu choose **"Live (amnesic)"**.

**Privacy tip:** in the firmware (BIOS/UEFI) settings, disable **network boot / PXE**
(sometimes "IPv4/IPv6 PXE Support" or "Network Stack"). Otherwise the firmware itself
can send network packets with your computer's real MAC address before VOID OS starts.

Secure Boot can stay **on**: VOID OS uses Debian's signed boot chain (see
`secure-boot.md`). If the firmware refuses to boot the stick, see that file.

## 4. After use

Shut down from the menu. Remove the stick. Restart the computer to return to
Windows. Nothing from the session remains, unless you used Encrypted
Persistent Storage.
