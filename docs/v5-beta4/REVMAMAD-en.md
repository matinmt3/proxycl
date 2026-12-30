# REVMAMAD 5.0.0-beta.4 · User guide

[فارسی](https://github.com/matinmt3/proxycl/blob/main/docs/v5-beta4/REVMAMAD-fa.md) · [Release and downloads](https://github.com/matinmt3/proxycl/releases/tag/v5.0.0-beta.4) · [Source for this version](https://github.com/matinmt3/proxycl/tree/v5.0.0-beta.4)

Test public proxies on the device and network where you use Telegram. Standard tests run without a Telegram login. You choose the proxy and confirm the connection in Telegram. The terminal has English controls. The dashboard and the default share message are in Persian.

## 1. Android with Termux

Install [Termux](https://github.com/termux/termux-app/releases) from a trusted source, open it and wait until the shell is ready. Run the Android commands inside Termux. If you see `curl: command not found`, install curl first.

```bash
pkg install -y curl
```

Copy the entire line below. Long-press in Termux, tap **Paste** and press Enter. This runs downloaded code. You can inspect the [starter script](https://github.com/matinmt3/proxycl/blob/main/termux.sh) and the [Beta 4 installer](https://github.com/matinmt3/proxycl/blob/v5.0.0-beta.4/install.sh) before running them.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/matinmt3/proxycl/main/termux.sh)
```

A fresh installation refreshes the Termux package index, installs Python and build tools, clones the Beta 4 branch into `~/Revmamad-v5-beta4` and installs the lightweight dependencies. Allow a few minutes on the first run. The menu opens after dependency checks. Earlier betas stay in their own folders.

**Run again** without repeating the installation.

```bash
cd ~/Revmamad-v5-beta4 && python launcher.py
```

If you previously unpacked a ZIP into another directory, use that directory instead. Keep Termux running during scans.

## 2. Windows with PowerShell

Open **Windows PowerShell 5.1** or **PowerShell 7** from Start. If you are in Command Prompt, switch to PowerShell. Use your normal Windows account. The [Windows starter script](https://github.com/matinmt3/proxycl/blob/main/win.ps1) downloads the release ZIP and checks its SHA-256 before running the installer inside it.

```powershell
irm https://raw.githubusercontent.com/matinmt3/proxycl/main/win.ps1 | iex
```

Python 3.12 or newer is required. If it is missing, the installer tries to install Python 3.14 for the current user through WinGet, automatically accepting the package and source agreements. For a manual installation, install [Python for Windows](https://www.python.org/downloads/windows/) first and reopen PowerShell.

The installer creates a separate virtual environment in `$HOME\Revmamad-v5-beta4-win`, installs dependencies, runs the self-test and opens the menu.

**Run again** by double-clicking `Run-REVMAMAD.cmd` in that folder or using PowerShell.

```powershell
& "$HOME\Revmamad-v5-beta4-win\Run-REVMAMAD.cmd"
```

The menu can reopen offline. Fetching feeds and testing live proxies require an internet connection.

## 3. Find a working proxy

1. At the main menu enter `8` and press Enter. Name your current connection, for example `wifi`, `mci`, `irancell` or `rightel`. Enter `17` to save settings. The name is a local label. Change it when you switch networks to keep history and results separate.
2. Enter `S` for a small sample. To choose a count, enter `1` for MTProto, then `2` for **Custom count** and enter `30`. To try the entire collected pool, enter `1` or `ALL` at the second prompt. The count controls how many candidates the app considers. You get up to ten qualifying results.
3. Enter `J` to recheck up to three recent choices before connecting. When no choice is available, the app may try up to 12 new candidates within the remaining time and data budget. At the copy prompt press Enter to continue, then choose an available link number. If Android asks which app to use, select your Telegram client. Confirm the connection in Telegram. Enter `0` to return.
4. Try loading a new message. If the proxy performs poorly, try a backup. You can record feedback when prompted or press Enter to skip. The app does not send messages on your behalf.

### Menu reference

| Key | Action |
| --- | --- |
| `1` | Run strict MTProto checks and display `tg://proxy` links |
| `2` | Use the same proxy family with shareable `https://t.me/proxy?...` links |
| `11` / `12` | Test Telegram WEB over HTTPS/WSS separately or add a manual `t.me/webproxy?...` link |
| `3` | Check general HTTP/SOCKS proxies separately from Telegram tests |
| `5` / `15` | Collect candidates without measuring quality or list personal sources. Manage sources in the dashboard |
| `L` / `9` | View the latest saved results without a fresh test or inspect network history |
| `10` / `18` / `19` | Recheck up to 20 saved candidates, quickly retest up to three, or compare candidates in alternating rounds |
| `13` / `20` | Set a per-scan time limit in minutes or an application data cap in MiB. Zero clears the selected limit |
| `14` / `16` | Run diagnostics or start the optional media test |
| `M` / `6` | Show more actions or exit |

### Read results and resume a scan

- Strict MTProto checks verify the Telegram server identity, encrypted replies and reconnects. P95 is the time by which 95% of measured replies arrived. Compare it alongside success counts and jitter. Download performance needs a separate measurement.
- A complete, fresh result applies to that network at the time of the test. Resume an incomplete scan or retest an expired result. Past success alone cannot qualify a proxy today.
- During a scan, press `Ctrl+C` once and wait for saving to finish. Some results may be provisional. With the same network and mode selected, enter `7` and choose `1` for a scan or `2` for a saved-candidate recheck. Use `21` to test a stopped queue on a different network.
- `ALL` still respects available sources, time and data limits. `S` tries up to 30 candidates in two minutes with an 8 MiB cap. `J` allows up to three minutes and 8 MiB. Lower user limits still apply. Device data usage may be higher due to network overhead.

## 4. Local dashboard, sharing and monitoring

- Enter `4`. Choose a browser if Android shows **Open with**. If the page stays closed, copy the exact `http://127.0.0.1:PORT` address printed in the terminal, including the actual port, into a browser on the same device. Keep the terminal running. Return to it and press `Ctrl+C` to stop the dashboard.
- At the Telegram results prompt, `P` previews the post, `T` edits the template and `R` rechecks up to three entries. Use `Ctrl+S` or `C` to copy. In Termux, tap the extra **CTRL** key, then S. If the shortcut is unavailable, tap **کپی فهرست تلگرام** in the dashboard or manually copy the prepared text.
- The template supports a title, channel name, optional Persian calendar date, latency, proxy type, duplicate filtering and a limit of 3, 5 or 10 links. The default signature is `@SymexVPN`. A failed completed recheck excludes that entry. Review the post before sending it. Anyone with the links can see the proxy connection secrets.
- `W` monitors up to three saved MTProto choices in the foreground. Choose a 5, 15, 30 or 60 minute interval and 1–25 rounds. The whole session has an 8 MiB cap or your lower limit. The terminal bell is optional. `Ctrl+C` or a replacement scan stops monitoring. Switching proxies is always your choice.
- In `M`, use `F` to record feedback and `X` for local 7-day and 30-day summaries. Goals include `message`, `balanced`, `stability` and `lite`. The `download` and `video` goals require measured media data. The video estimate does not play or stream a video.

## 5. Diagnostics and troubleshooting

Run the commands for your platform. `selftest` checks local components and `doctor` reports diagnostic information. A successful local test does not guarantee a current Telegram connection.

**Termux**

```bash
cd ~/Revmamad-v5-beta4
python launcher.py --version
python launcher.py selftest
python launcher.py doctor
```

**PowerShell**

```powershell
Set-Location "$HOME\Revmamad-v5-beta4-win"
.\Run-REVMAMAD.cmd --version
.\Run-REVMAMAD.cmd selftest
.\Run-REVMAMAD.cmd doctor
```

| Problem | What to try |
| --- | --- |
| Termux package mirror error | Run `pkg update`. If the mirror is unavailable, use `termux-change-repo` to choose another mirror and retry. |
| `pyexpat` error | In Termux run `pkg reinstall python libexpat`, then repeat installation. |
| Incomplete download, checksum or GitHub error | Check your connection and fetch the files from the same release again. Keep checksum verification enabled. |
| Existing folder or local edits | Preserve your files. Use a fresh folder for a separate installation. In Termux, run `export REVMAMAD_DIR="$HOME/Revmamad-beta4-new"` before the install command and use that path on subsequent launches. |
| Another scan is active or a queue is incomplete | Stop the previous task in the terminal or dashboard, wait for saving to finish, then use `7`. |
| No qualifying results | Check the device clock, connection, sources and budgets. Try a bigger sample. A working website alone cannot qualify a Telegram WEB relay. |
| Windows Python setup fails | Install a supported Python manually. Open a new PowerShell window and check `py -3 --version` or `python --version`. |

### Optional experimental media test

Start with a complete, fresh MTProto scan. Only use this example if you want to sign in locally. It selects one candidate with a 24 MiB measured application budget. Replace `wifi` with the network label used for the scan.

**Termux**

```bash
cd ~/Revmamad-v5-beta4
python -m pip install -r requirements-media.txt
python launcher.py media-test --mode mtproto --network wifi --top 1 --budget-mib 24
```

**PowerShell**

```powershell
Set-Location "$HOME\Revmamad-v5-beta4-win"
.\.venv\Scripts\python.exe -m pip install -r requirements-media.txt
.\Run-REVMAMAD.cmd media-test --mode mtproto --network wifi --top 1 --budget-mib 24
```

Enter a public Telegram post containing a file, such as `https://t.me/CHANNEL/123`, and your own API and login details only in your terminal. Defaults allow up to five candidates, two downloads of up to 8 MiB each per candidate and a total measured cap of 100 MiB. CDN redirects are unsupported. Check logout status at the end. For `not_confirmed`, review Telegram **Settings → Devices** and end the test session. See [media limits and privacy](https://github.com/matinmt3/proxycl/blob/v5.0.0-beta.4/media_test/README.md).

## 6. Version, upgrades and rollback

The short commands on `main` may point to a later version in the future. To keep this build, save the [named Beta 4 ZIP](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/REVMAMAD-v5.0.0-beta.4.zip) and [SHA-256 file](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/SHA256SUMS.txt). GitHub's automatic source archives have a different layout. This is the expected digest of the named release ZIP.

```text
1c6cb891193eba34f5b3128993ee71d4907eb8e305ebdc514333af4e75bc71e9
```

In the download directory use `sha256sum REVMAMAD-v5.0.0-beta.4.zip` in Termux or `Get-FileHash .\REVMAMAD-v5.0.0-beta.4.zip -Algorithm SHA256` in PowerShell. Compare the entire result with the digest above.

- Back up your settings, personal sources and `output` directory privately before changing versions. If you installed each beta in a separate directory, launch the earlier copy from its own directory to switch back.
- On a Termux Git installation, rerunning the matching version's installer checks for a staged update. If a managed previous version exists, run `python launcher.py update --rollback` inside the installation directory to restore it.
- In the Windows installation folder, `.\Run-REVMAMAD.cmd update --check` checks the installation. Use `.\Run-REVMAMAD.cmd update --rollback` after a managed upgrade to restore its previous build. A fresh install may have no rollback available.

### Manual installation from the named release ZIP

**Windows** — Put the release's `install.ps1` and the named ZIP in the same folder and run the following command from that folder after verifying the hash.

```powershell
.\install.ps1 -ArchivePath .\REVMAMAD-v5.0.0-beta.4.zip -ArchiveSHA256 1c6cb891193eba34f5b3128993ee71d4907eb8e305ebdc514333af4e75bc71e9
```

**Termux** — Place the named ZIP in your phone's Download folder. If necessary, run `termux-setup-storage` and grant access on the phone. The following commands verify the ZIP, extract into a fresh private directory and print the next launch command.

```bash
(
  set -e
  zip="$HOME/storage/downloads/REVMAMAD-v5.0.0-beta.4.zip"
  echo "1c6cb891193eba34f5b3128993ee71d4907eb8e305ebdc514333af4e75bc71e9  $zip" | sha256sum -c
  pkg install -y python python-pip libexpat git clang make pkg-config termux-exec
  python -I -c 'import pyexpat'
  cd "$(mktemp -d "$HOME/revmamad-v5.XXXXXX")"
  python -m zipfile -e "$zip" .
  cd Revmamad-v5.0.0-beta.4
  sha256sum -c --quiet MANIFEST.sha256
  python -m pip install -r requirements-lite.txt
  python launcher.py selftest
  printf 'Next launch: cd %q && python launcher.py\n' "$PWD"
  python launcher.py
)
```

**What was tested** — The [validation report](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/RELEASE-VALIDATION.json) covers a physical phone, Windows and an emulator. Signed-in media, successful public Telegram WEB routing and multi-day reliability still need field validation. Keep raw output, private links, passwords and login codes out of issue reports.
