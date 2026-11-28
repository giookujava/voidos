# VOID OS — პროგრესის ანგარიში

ბოლო განახლება: 2026-11-28, ~12:00 UTC · სტატუსი: **Experimental, აუდიტი არ ჩატარებულა**

> სისტემა არ არის „სრულად უსაფრთხო“ ან „გაუტეხავი“. ყველა დაცვის მექანიზმი
> **გადაუმოწმებლად** ითვლება, სანამ ISO VM ტესტებს არ გაივლის.

## 1. Phase-ების სტატუსი

| Phase | სტატუსი | Branch |
| --- | --- | --- |
| 1 — Foundation | კოდი და დოკუმენტაცია მზადაა; **ISO build მიმდინარეობს** (იხ. §3) | `main` |
| 2 — Security | შიდა მიმოხილვა + გამოსწორებები მზადაა; CI checks ✅; boot ტესტი საჭიროა | `phase2/security` |
| 3 — Design & Branding | თემა, wallpaper, icons, dock, GRUB თემა, top-bar indicator; boot ტესტი საჭიროა | `phase3/design` |
| 4 — Applications | არქიტექტურა, API კონტრაქტები, Privacy Dashboard პროტოტიპი | `phase4/apps` |
| 5 — Testing | ავტომატური ტესტების ნაწილი მზადაა (unit, static, VM, leak) | — |
| 6 — Release | არ დაწყებულა (საჭიროა release გასაღები — თქვენი ჩართულობა) | — |

Phase 2–4 branch-ები **არ არის merge-ილი** `main`-ში: ჯერ ISO-ს აწყობა და VM
ტესტები უნდა გაიაროს (წესი: დაუტესტავი ცვლილება `main`-ში არ შედის).

## 2. Git branch-ები და commit-ები

**`main`**
| Commit | აღწერა |
| --- | --- |
| `8a54f12` | Phase 1: საფუძველი |
| `e68a14f` | ShellCheck გამოსწორებები; შეცდომები annotation-ებად; build push-ზე |
| `0c90fd6` | SC2164 |
| `d5f2ad7` | ჩავარდნილი build-ის ლოგი annotation-ად; `pipefail` |
| `01dac99` | `sha256sum -c` build-ის შემდეგ და artifact-ის გადაცემის შემდეგ |
| `2ee18be` | წაკითხვადი შეცდომების annotation-ები |
| `4c987c4` | **ISO build-ის გამოსწორება** (APT წყაროები, იხ. §4) |

| `6887a5d` | PROGRESS.md |
| `0676ad8` | post-build შემოწმების ყალბი დადებითის გასწორება; resolv.conf |

**`phase2/security`** — `864e2af` ✅ CI · **`phase3/design`** — `1ddf4da`, `88e418e` ✅ CI ·
**`phase4/apps`** — `629eab6` ✅ CI · **`phase1/firmware-boot-tests`** — `1eca41b` ✅ CI

`phase1/firmware-boot-tests` ამატებს ნამდვილ **BIOS / UEFI / UEFI Secure Boot** VM
ტესტებს (`tests/vm/firmware-boot.sh`) და VM-ის ქსელის **გარე** leak-შემოწმებას pcap-ით
(`tests/vm/pcap-leak-check.py`: DNS/IPv6/არა-DHCP UDP/ICMP/ნამდვილი MAC). მისი `main`-ში
merge-ის მცდელობა უარყო უფლებების შემოწმებამ (თქვენი წესი: merge მხოლოდ
ტესტირების შემდეგ) — **merge თქვენი გადაწყვეტილებაა.**

## 3. ISO Build-ის მდგომარეობა

| Run | Commit | შედეგი | მიზეზი |
| --- | --- | --- | --- |
| 1 | `8a54f12` | ❌ checks | ShellCheck (SC2154, SC2044) |
| 2 | `e68a14f` | ❌ checks | ShellCheck (SC2164) |
| 3 | `0c90fd6` | გაუქმდა | ახალი push |
| 4 | `d5f2ad7` | ❌ iso (~8 წთ) | annotation მოიჭრა — მიზეზი ვერ გამოჩნდა |
| 5 | `2ee18be` | ❌ iso (~8 წთ) | `tor+https` APT წყაროები build-ის დროს (§4) |
| 6 | `4c987c4` | ❌ post-build check | **live-build დასრულდა წარმატებით** („Build completed successfully“); ჩემმა შემოწმებამ grub.cfg-ის კომენტარში სიტყვა `@PLACEHOLDER@` იპოვა (ყალბი დადებითი) |
| 7 | `0676ad8` | ✅ **ISO აეწყო** · ❌ vm-tests | VM ტესტმა ISO-ში `/live/vmlinuz` ვერ იპოვა (live-build ფაილს kernel-ის ვერსიას არქმევს) — ტესტის სკრიპტის ხარვეზი, ჩატვირთვამდე |
| 8 | `9ab17cc` | ⏳ მიმდინარეობს | VM ტესტი ISO-ში kernel/initrd-ის ნამდვილ სახელებს პოულობს |

### პირველი წარმატებული ISO (run 7 — [46140667640](https://github.com/giookujava/voidos/actions/runs/46140667640))

| | |
| --- | --- |
| ფაილი | `void-os-0.1.0-experimental+11-amd64.iso` |
| ზომა | 1 375 080 448 ბაიტი (~1.3 GB) |
| SHA-256 | `e569bfb1dee0eadedba7923414ed62d7b3a37cff4e8dd34201df83fe968e993f` |
| `sha256sum -c` | ✅ build-ის შემდეგ · ✅ artifact-ის გადაცემის შემდეგ |
| ჩამოტვირთვა | run-ის გვერდი → **Artifacts → void-os-iso** (GitHub-ზე შესვლა საჭიროა; ინახება 7 დღე) |
| VM ტესტი | ❌ ჯერ არ ჩატვირთულა (run 8 ამოწმებს) — **ეს ISO გადაუმოწმებელია** |

წარმატებულად გავიდა: unit-ტესტები, static checks (container-ში **10/10, 0 გამოტოვებული**:
ShellCheck, `nft -c`, `tor --verify-config`, `dconf compile` …), Tor Browser-ის ჩამოტვირთვა
და **OpenPGP ხელმოწერის შემოწმება**, Debian bootstrap, ყველა პაკეტის ინსტალაცია,
squashfs და ISO-ს შექმნა (run 6).

## 4. აღმოჩენილი და გამოსწორებული პრობლემები

* **ISO build (run 5):** live-build chroot-ის ბოლოს `apt-get update`-ს უშვებს
  image-ის საბოლოო წყაროებით; `tor+https://` build-ის დროს ვერ იმუშავებს (Tor არ
  არის). გამოსწორება: image-ში ჩვეულებრივი `https://` წყაროები + APT-ის
  `socks5h://127.0.0.1:9050` proxy, რომელიც მხოლოდ გაშვებულ სისტემაში ირთვება
  (tmpfiles.d). **უსაფრთხოება არ შესუსტებულა**: APT კვლავ მხოლოდ Tor-ით
  მუშაობს, firewall სხვა გზას ბლოკავს (fail-closed). `apt-transport-tor`
  ამოღებულია.
* ShellCheck-ის 4 გაფრთხილება; static-check სკრიპტის ყალბი PASS (secret scan).
* CI: `tee` ჩავარდნას მალავდა (`pipefail`); ლოგები შესვლის გარეშე უხილავი იყო (annotation-ები).

## 5. უსაფრთხოების მიმოხილვა (Phase 2) — `docs/security-review-2026-11.md`

| ID | სიმძიმე | პრობლემა | სტატუსი |
| --- | --- | --- | --- |
| SR-01 | High | სესიის პაროლი live-config-ის საჯარო `live` | ღია — Welcome Screen (სპეციფიკაცია მზადაა) |
| SR-02 | High | Tor Browser rollback (ძველი, ხელმოწერილი ვერსია) | ✅ phase2 |
| SR-03 | Medium | ვადაგასული/გაუქმებული გასაღების ხელმოწერა არ უარიყოფოდა | ✅ phase2 |
| SR-04 | Medium | systemd-ს შეეძლო შიდა დისკის swap-ის ჩართვა | ✅ phase2 (`systemd.swap=0`, `systemd.gpt_auto=0`) |
| SR-05 | Medium | მომხმარებელი audio/video/plugdev ჯგუფებში | ✅ phase2 (მხოლოდ netdev) |
| SR-06 | Medium | CPU microcode არ იყო | ✅ phase2 |
| SR-07 | Medium | Tor Browser-ს AppArmor პროფილი არ აქვს | ღია (საჭიროა ჩატვირთული image) |
| SR-08 | Medium | unprivileged user namespaces | მიღებული რისკი, შეფასდება |
| SR-09 | Medium | დროის სინქრონიზაცია არ არის | ღია |
| SR-10 | Medium | Actions/image tag-ით, არა SHA/digest-ით | ღია |
| SR-11 | Medium | მოწყვლადობების სკანირება არ იყო | ✅ phase2 (`check-vulnerabilities.py`) |
| SR-12–14 | Low | systemd sandbox, cmdline თანხვედრა, setuid | ✅ phase2 |

## 6. ტესტირება

| ტესტი | სად | შედეგი |
| --- | --- | --- |
| Unit: void-status (27) | CI `main` | ✅ |
| Unit: vulnerability scanner (version compare) | CI `phase2` | ✅ |
| Unit: dashboard model + API contract | CI `phase4` | ⏳ |
| Static checks (ShellCheck, compile, dconf, secrets, LF, hooks, cmdline, setuid) | CI | ✅ (`main`, `phase2`) |
| Negative ტესტები (secret scan, cmdline) | ლოკალურად | ✅ |
| ISO build | CI | ⏳ |
| SHA-256 (`sha256sum -c`) | CI, build-ის შემდეგ | ⏳ |
| VM boot offline / online (`boot-smoke.sh`) | CI | ⏳ — **შენიშვნა:** kernel პირდაპირ გადაეცემა QEMU-ს, ანუ bootloader-ს **არ** ამოწმებს |
| VM boot BIOS / UEFI / UEFI Secure Boot (`firmware-boot.sh`) | branch `phase1/firmware-boot-tests` | დაწერილია, unit-ტესტები ✅; ISO-ზე გაშვებას `main`-ში merge სჭირდება |
| Leak ტესტები ჩატვირთულ სისტემაში | ხელით | არ ჩატარებულა |
| რეალურ კომპიუტერზე USB boot | თქვენ | არ ჩატარებულა |

### რეალურად შემოწმებულია / არ არის შემოწმებული

* **შემოწმებულია:** void-status-ის ლოგიკა (unit), სკრიპტების სინტაქსი და
  ShellCheck, საიდუმლო გასაღებების არარსებობა, Tor Browser-ის ხელმოწერა
  (CI build-ის დროს), Debian პაკეტების ხელმოწერები (apt, build-ის დროს).
* **არ არის შემოწმებული (ISO ჯერ არ ჩატვირთულა):** fail-closed firewall,
  Kill Switch, DNS/IPv6 leak დაცვა, MAC რანდომიზაცია, AppArmor, LUKS2
  persistence, Secure Boot, ეკრანის დაბლოკვა, დიზაინის კომპონენტები.

## 7. დარჩენილი დავალებები

1. ISO build-ის დასრულება → VM ტესტები → SHA-256 → ბმული (მიმდინარეობს).
2. UEFI VM ტესტი (QEMU + OVMF) — დასამატებელია `tests/vm/boot-smoke.sh`-ში.
3. Phase 2/3/4 branch-ების boot ტესტი და merge (**თქვენი თანხმობით**).
4. SR-01 (სესიის პაროლი), SR-07 (AppArmor), SR-09 (დრო), SR-10 (pinning).

## 8. თქვენი ჩართულობა საჭიროა

* **Phase 2-ზე ოფიციალური გადასვლა და branch-ების merge** — თქვენი თანხმობა.
* **რეალურ კომპიუტერზე USB ტესტი** (BIOS/UEFI/Secure Boot).
* **Release ხელმოწერის გასაღები** (Phase 6) — უნდა შეიქმნას თქვენს კომპიუტერზე, არა CI-ში.
* **სახელის შემოწმება** („Void Linux“-თან დამთხვევა).
