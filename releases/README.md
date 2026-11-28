# releases/

Build output lands here (not committed to git):

```
releases/<version>/
  void-os-<version>-amd64.iso        bootable hybrid ISO (USB / DVD, BIOS + UEFI)
  void-os-<version>-amd64.cdx.json   CycloneDX SBOM
  void-os-<version>-amd64.packages   installed package list
  SHA256SUMS                         checksums
  SHA256SUMS.asc, *.iso.asc          OpenPGP signatures (scripts/sign-release.sh)
  void-release                       build metadata
```

Every build is **EXPERIMENTAL** until the conditions in SECURITY.md
("Release criteria") are met.
