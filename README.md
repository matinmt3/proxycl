# REVMAMAD · 5.0.0-beta.4

**[راهنمای کامل فارسی](docs/v5-beta4/REVMAMAD-fa.md) · [Full English guide](docs/v5-beta4/REVMAMAD-en.md) · [GitHub Release](https://github.com/matinmt3/proxycl/releases/tag/v5.0.0-beta.4) · [ZIP](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/REVMAMAD-v5.0.0-beta.4.zip) · [Source](https://github.com/matinmt3/proxycl/tree/v5.0.0-beta.4)**

پروکسی‌های تلگرام را روی اینترنت خودتان آزمایش کنید، نتیجه‌ها را دوباره بسنجید و تا ده لینک معتبر را در یک متن فارسی کپی کنید. **بتای چهارم** برای آزمون عادی به حساب تلگرام نیاز ندارد.

Test Telegram proxies on your own network, recheck a shortlist and copy up to ten qualifying links in a Persian post. **Beta 4** runs standard checks without a Telegram login.

## نصب یک‌خطی · One-line installation

فقط دستور دستگاه خودتان را اجرا کنید. نصب‌کننده منو را باز می‌کند. نسخه‌های قبلی در پوشه‌های جدا می‌مانند. این دستورها کد دانلودشده را اجرا می‌کنند. می‌توانید پیش از اجرا [اسکریپت اندروید](termux.sh) یا [اسکریپت ویندوز](win.ps1) را بخوانید.

Run the command for your device. It opens the menu and uses a separate folder from earlier betas. These commands run downloaded code. Review the [Android script](termux.sh) or [Windows script](win.ps1) first if needed.

### اندروید · Android / Termux

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/matinmt3/proxycl/main/termux.sh)
```

اگر curl نصب نیست، اول دستور زیر را در Termux اجرا کنید. If curl is missing, run this in Termux first.

```bash
pkg install -y curl
```

اگر هنگام ارتقای بسته‌ها دربارهٔ `openssl.cnf` پرسیده شد، متن گزینه‌ها را بخوانید. در پرسش `[default=N]` برای حفظ تنظیمات فعلی Enter بزنید. اگر نصب به دلیل بسته‌شدن ورودی در همین مرحله متوقف شد، در Termux دستور `dpkg --configure -a` را اجرا کنید، به پرسش پاسخ دهید و دستور نصب را دوباره بزنید.

If a package upgrade asks about `openssl.cnf`, read the choices. At the `[default=N]` prompt, press Enter to keep the current configuration. If the installer stopped because input closed at this prompt, run `dpkg --configure -a` in Termux, answer the prompt and retry the install command.

اجرای دوباره · Run again

```bash
cd ~/Revmamad-v5-beta4 && python launcher.py
```

### ویندوز · Windows PowerShell 5.1 / PowerShell 7

```powershell
irm https://raw.githubusercontent.com/matinmt3/proxycl/main/win.ps1 | iex
```

اجرای دوباره · Run again — `& "$HOME\Revmamad-v5-beta4-win\Run-REVMAMAD.cmd"`

در صورت نبود Python 3.12 یا بالاتر، نصب‌کننده نصب Python 3.14 با WinGet را امتحان می‌کند. If Python 3.12+ is missing, the installer tries to install Python 3.14 through WinGet for your account.

## اولین استفاده · First run

| کلید / Key | فارسی | English |
| --- | --- | --- |
| `8` → `17` | نام شبکه را انتخاب و ذخیره کنید، مثل `wifi` یا `mci` | Pick and save a network label such as `wifi` or `mci` |
| `1` / `S` | اسکن MTProto با تعداد دلخواه یا ALL / اسکن کوتاه | MTProto scan with a count or ALL / short scan |
| `J` | حداکثر سه گزینه را تازه بسنجید. برای انتخاب لینک از منوی کپی Enter بزنید | Recheck up to three suggestions. Press Enter at the copy prompt to choose a link |
| `P` / `Ctrl+S` / `C` | بعد از نمایش نتیجه، پیش‌نمایش یا کپی فهرست | Preview or copy a post at the results prompt |
| `4` | داشبورد محلی را باز کنید و ترمینال را باز نگه دارید | Open the local dashboard and keep the terminal running |
| `Ctrl+C` → `7` | اسکن را متوقف و صف همان شبکه را بعداً ادامه دهید | Stop a scan and resume its queue on the same network |
| `W` / `M` / `6` | پایش / سایر گزینه‌ها / خروج | Monitor / more actions / exit |

پروکسی را خودتان داخل تلگرام فعال کنید. اگر نتیجه‌ای تأیید نشد، شبکه و محدودیت‌ها را بررسی کنید و اسکن بزرگ‌تری انجام دهید. نتیجهٔ موقت یا منقضی قابل اتکا نیست. هرکس متن کپی‌شده را ببیند، به کلید اتصال پروکسی هم دسترسی دارد.

Confirm the proxy yourself in Telegram. If none qualify, check the selected network and limits, then try a larger scan. Partial and expired results need a new check. The copied message includes proxy credentials.

**وضعیت آزمون · Test status** — [گزارش آزمون / Validation report](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/RELEASE-VALIDATION.json) · [SHA-256](https://github.com/matinmt3/proxycl/releases/download/v5.0.0-beta.4/SHA256SUMS.txt)

این نسخه آزمایشی است. عملکرد Telegram WEB عمومی، دانلود با ورود به حساب و پایداری چندروزه هنوز به آزمون میدانی نیاز دارند. کد بتای چهارم را از [برچسب نسخه](https://github.com/matinmt3/proxycl/tree/v5.0.0-beta.4) بگیرید. سورس اصلی شاخهٔ `main` هنوز مربوط به نسخهٔ ۳٫۴ است.

This prerelease still needs field validation for public Telegram WEB relays, signed-in downloads and multi-day reliability. Use the [version tag](https://github.com/matinmt3/proxycl/tree/v5.0.0-beta.4) for Beta 4 source. The application files on `main` are still v3.4.

---

<details>
<summary>راهنمای نسخهٔ قدیمی ۳٫۴ روی شاخهٔ main · Legacy v3.4 documentation</summary>

## REVMAMAD v3.4 — Telegram WEB, Adaptive Scans and Local Controls

Test Telegram server identity, encrypted ping replies and independent reconnects through MTProto proxies. The default scan screens candidates, runs strict sessions, then retests up to twenty finalists for longer before recommending up to ten. Support Telegram WEB relays over certified HTTPS/WSS as an independent fourth mode. Export direct `tg://` links and Telegram HTTPS shares; test HTTP/SOCKS internet proxies separately. Adaptive workers, optional time budgets and local dashboard controls make long scans easier to manage. Stop with Ctrl+C, retain provisional evidence and resume a recent matching scan. Network profiles keep results and history separate.

## Install or update in Termux

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/matinmt3/proxycl/main/install.sh)
```

If curl is missing, run `pkg install -y curl` first. The installer installs Python, pip, Git and build tools, clones into `~/Revmamad`, installs `requirements-lite.txt`, checks dependencies and opens the menu. Process substitution keeps keyboard input available.

Run the same command to update. Existing tracked edits, another repository or another branch stop the update so your work is preserved. Next time:

```bash
cd ~/Revmamad && python main.py
```

Overrides: `REVMAMAD_DIR`, `REVMAMAD_REPO` and `REVMAMAD_BRANCH`. A branch override also requires the same branch in the raw installer URL. Root and nested `TelegramProxySelector/` layouts are supported. Termux manages pip through `python-pip`; see its [official package patch](https://github.com/termux/termux-packages/blob/master/packages/python-pip/install_py_preventing_pip_from_installing.patch).

## Menu and commands

| Menu | Action |
| --- | --- |
| 1 | Strict MTProto checks; show and save up to ten eligible `tg://` links |
| 2 | Scan Telegram Web Link; export `https://t.me/proxy?...` links |
| 3 | Scan HTTP/SOCKS internet proxies |
| 4 | Open the local dashboard |
| 5 | Collect candidates; choose any of the four groups |
| 6 | Exit |
| 7 | Resume the last interrupted scan for the selected network and mode |
| 8 | Choose a local network profile name |
| 9 | View that network's observation history |
| 10 | Freshly recheck up to twenty saved qualified connections |
| 11 | Scan Telegram WEB relays (`tg://webproxy`, HTTPS/WSS carrier) |
| 12 | Add a WEB share link to the local manual source |
| 13 | Choose unlimited scans or a time budget in minutes |

Each scan offers **1 ALL / 2 Custom count / 0 Back**. A custom N limits unique candidates after deduplication and source interleaving; it does not request N successful results. ALL selects the whole collected pool. Default Telegram scans run a transport prefilter on that pool and full strict tests on its passing candidates; `--no-prefilter` applies full strict tests to every selected candidate. Large HTTP/SOCKS collections can take a long time, so start with a small N on a phone. The terminal shows stage, counts, approximate remaining time and failed attempts. Fewer than ten results means fewer passed verification and output filters.

Strict Telegram checks cost more than a TCP connection or `resPQ` response. Start with a small candidate count; MTProto concurrency defaults to 16, independently of the HTTP/SOCKS worker setting.

```bash
python main.py best10 --mode mtproto --count ALL
python main.py best10 --mode telegram --count 100
python main.py best10 --mode web --count 100
python main.py best10 --mode webproxy --minutes 3
python main.py add-webproxy --link "tg://webproxy?server=relay.example.com&secret=000102030405060708090a0b0c0d0e0f"
python main.py best10 --mode mtproto --minutes 10
python main.py best10 --mode mtproto --count 25 --fixed-workers
python main.py best10 --mode mtproto --count 25 --network mobile
python main.py best10 --mode mtproto --resume --network mobile
python main.py recheck --mode mtproto --network mobile
python main.py history 10 --mode mtproto --network mobile
python main.py selftest --network mobile
python main.py best10 --mode mtproto --count 25 --no-prefilter
python main.py best10 --mode mtproto --count 25 --single-stage
python main.py collect --mode telegram
python main.py benchmark --mode web --count 25
python main.py dashboard --no-browser
python main.py dashboard --read-only --network mobile
python main.py top 20 --mode web
python main.py --config /path/to/custom.yaml best10 --count 50
python main.py --help
python main.py --version
```

Existing `run`, `best10`, `collect`, `benchmark`, `export`, `scheduler`, `top`, `json` and `csv` commands remain available. Test commands accept `--mode mtproto|telegram|web|webproxy` and `--count ALL|N`; defaults are MTProto and ALL. The legacy `web` mode name means HTTP/SOCKS; `telegram` means ordinary `t.me/proxy` MTProto shares; `webproxy` means Telegram’s distinct WEB relay protocol. The example import above uses a documentation-only hostname, not a working server. `--minutes N` accepts 0.01–1,440 minutes and applies to collection, setup and probing. The dashboard offers 3/10/20 minutes, ALL and custom count. Adaptive admission reacts to local event-loop lag; remote connection failures do not imply local CPU pressure. `--fixed-workers` disables adaptive admission while retaining platform and configured caps. `--single-stage` uses the v3.2 strict baseline without sustained finalists; `--no-prefilter` bypasses only the initial transport screen. Benchmark displays results without exports, checkpoints, history or persistent source-health updates. Invalid menu input retries and EOF exits. Operational errors return a nonzero status.

## Stop a scan and keep its results

Press **Ctrl+C during probing** to stop and show qualifying results so far. Finished samples remain in accounting; pending attempts are not invented as failures. Interrupted staged scans use the strict baseline gate and prominently label results **PROVISIONAL**: sustained finalist testing did not finish. Two successful reconnects out of two interrupted attempts still fail the minimum of three. A normally completed staged scan applies the stronger finalist policy; baseline-only candidates cannot enter its top ten. The menu returns after showing results, a direct stopped-scan command returns success after saving them, and scheduled runs stop their loop.

The saved summary marks `interrupted: true` and records stage/provisional status, `selected`, `tested` (at least one finished strict attempt), `skipped`, `fully_tested`, `partial_tested` and retry budgets. Prefilter outcomes have separate counters. The current `snapshot.json` shows this partial run; `completed_snapshot.json` retains the last full run. A normal completed scan updates both. Ctrl+C during collection, before probing begins, leaves the previous snapshot intact.

## Resume, profiles and fresh rechecks

Use `best10 --resume --mode MODE --network NAME`, or menu 7, to continue the saved candidate pool and finished attempts. Omit `--count` on resume; supplying a different count is rejected. The mode, network, source/configuration fingerprint and scan strategy must match. Repeat any original `--single-stage` or `--no-prefilter` override. Completed, corrupt, future-dated or configuration-mismatched checkpoints are rejected. Smart Resume retains a matching candidate pool for at most seven days and remeasures expired proof before it can qualify links.

The default evidence lifetime is **30 minutes** (`scan.checkpoint_max_age_minutes`, configurable up to 1,440). With `scan.refresh_stale_on_resume: true`, any candidate with an expired sample loses all of its saved samples and is tested again; fresh candidates retain their finished evidence. Old screening decisions are reset coherently, while the pool order and run identity are preserved. The original pool-creation time cannot be renewed by repeated saving. Set refresh to false for the previous strict age rejection. An active ALL scan can keep running and saving beyond the evidence lifetime. Small scans use atomic JSON; HTTP/SOCKS (`web`) scans above 20,000 selected candidates use transactional SQLite, with a one-million-candidate safety cap. Checkpoints are throttled to one second, or five seconds for large scans; Ctrl+C forces a final flush. An abrupt process/Android termination can lose work since the last committed checkpoint.

`--network wifi` and `--network mobile` are **names you choose**, not automatic Wi-Fi/carrier detection. The default profile writes `output/MODE/`; a named profile writes `output/networks/NAME/MODE/`. Change the label yourself when changing internet connections. Checkpoints, source health and history are isolated by profile/mode; MTProto and Telegram-share-link discovery share MTProto source health.

`history` shows recorded observations with last-test time and past success counts; history never qualifies a current recommendation. Each run records at most 1,000 ranked observations, retaining at most 1,000 runs and 100,000 historical observations. `recheck` loads up to twenty already-qualified saved candidates for that network/mode and runs fresh tests. It does not reuse historical scores or account login; if no qualified saved candidates exist, run a fresh scan first.

## Mobile dashboard

Menu 4 uses Python's standard-library server; the lightweight installation includes everything it needs. Open the printed address, normally **http://127.0.0.1:8000**, if the browser does not open automatically. Keep that terminal session running; Ctrl+C stops the server.

The dashboard has separate MTProto, Telegram Web Link, Telegram WEB Proxy and HTTP/SOCKS tabs, live stage/progress, provisional labels, source-quality counts, network history, filtering and copyable qualifying links. Strict cards show **Telegram RTT p95**, session passes as **n/N**, matched pong/DC counts and a labeled reliability lower bound. The separate **Probe duration** includes setup time. Old transport-only results are read-only evidence and request a new strict scan; malformed strict metadata cannot enable connection actions. Refresh/pause controls manage dashboard updates; polling pauses while hidden. The standard local dashboard provides real Start, Stop & save, Resume and Recheck controls, with one active job and explicit Scan/Recheck resume selection. It validates network/count/time inputs, an unpredictable per-server header token, exact Host/Origin and loopback peers. Controls bind to `127.0.0.1`; `--read-only` disables them. A non-loopback configured host and the optional ASGI adapter remain read-only. The standard server blocks cross-site embedding and cross-origin control requests. Commands remain available to copy. Assets are local, with no CDN dependency. Use `dashboard --network NAME` to view the intended profile.

Optional desktop/container adapter:

```bash
uvicorn dashboard.app:app --host 0.0.0.0 --port 8000
```

## Desktop installation

Python 3.12 or newer:

```bash
git clone https://github.com/matinmt3/proxycl.git Revmamad
cd Revmamad
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-lite.txt
python main.py
```

`requirements.txt` additionally installs the optional FastAPI adapter and development/test tools.

## Sources and configuration

The catalog ships **51 enabled remote MTProto feeds**, one optional manual list, **64 enabled HTTP/SOCKS feeds**, and a separate WEB catalog with one public operator README plus an empty local manual file. The WEB starter is discovery only; its public endpoint did not pass the dated host probe. We do not fabricate additional WEB sources or label untested relays active. MTProto and Telegram-link modes share the same MTProto sources and tests. An HTTP/SOCKS endpoint is never converted into a fabricated Telegram secret. Publishers and endpoints can overlap; more feeds do not guarantee more working proxies. See [source provenance and dated availability](docs/SOURCES.md).

Edit `config/config.yaml` or use `--config`. The built-in config loads `source_catalog: config/sources.yaml`. An explicit `sources`, `web_sources` or `webproxy_sources` list replaces only that mode's catalog list, including `[]`. Older external configs use only their explicit sources. Relative paths resolve from the project root for `config/config.yaml`, or from an external config's containing directory.

```yaml
source_catalog: config/sources.yaml
sources: []                   # disable MTProto/Telegram discovery; keep HTTP/SOCKS
testing:
  workers: 50
  mtproto_profile: telegram_session
  mtproto_workers: 16
  auth_timeout_seconds: 12
  ping_timeout_seconds: 3
  ping_count: 3
  ping_interval_seconds: 0.5
  telegram_dc_ids: [2, 4]
  timeout_seconds: 5
  connect_timeout_seconds: 3
  retries: 3
scan:
  strategy: staged
  prefilter: true
  finalists: 20
  finalist_retries: 5
  finalist_ping_count: 10
  finalist_ping_interval_seconds: 1
  finalist_reconnect_delay_seconds: 2
  finalist_workers: 4
  network: default
  resume: false
  checkpoint_enabled: true
  checkpoint_max_age_minutes: 30
  history_enabled: true
  source_health_enabled: true
  source_failure_threshold: 3
  source_cooldown_minutes: 30
  adaptive_workers: true
  time_budget_seconds: null
  finalist_reserve_fraction: 0.4
  refresh_stale_on_resume: true
output:
  folder: output
  min_score: 0
  max_latency_ms: 5000
  top_sizes: [10, 50, 100]
  mtproto_min_successes: 3
  mtproto_min_success_rate: 0.8
  mtproto_max_ping_p95_ms: 1500
  mtproto_max_ping_jitter_ms: 500
```

Feeds support text, JSON and local `file://` lists. MTProto also supports public Telegram channel previews and `tg://proxy`/`https://t.me/proxy` links. Failed feeds are isolated and reported; both collectors enforce 4 MiB per source and eight concurrent reads. Testing workers and timeouts are bounded. Public Web feed entries with credentials are excluded.

Three consecutive network/HTTP fetch errors temporarily cool down a remote source for 30 minutes; it is retried automatically after expiry. Empty feeds, parser/size errors and local manual files do not trigger quarantine. Successful/empty fetches reset the failure streak. Source-health metadata stores URL digests, fetch counts/status and tested/qualified counts, without feed credentials. Deduplicated candidates are credited only to their first known source; ambiguous source names on resume are not given invented attribution. Health-file IO failures warn without stopping collection. One removed MTProto feed was replaced after a 404; the final 2026-10-23 host read found all 51 MTProto feeds nonempty. The 51/64 counts do not promise future feed or endpoint availability.

## Verification, ranking and output

**MTProto / Telegram Web Link / Telegram WEB:** all three modes use strict `telegram_session` verification. They complete Telegram's RSA_PAD/DH authorization-key exchange against pinned Telegram RSA keys, then require matched encrypted MTProto 2.0 ping/pong replies. The default staged scan runs a transport screen, a baseline of three independent connections with three pings per connection, then five additional fresh connections for up to twenty eligible finalists. Finalist connections request ten pongs at one-second intervals with a two-second reconnect delay, using at most four finalist workers. This takes roughly a minute per successful finalist, plus setup/network delays; a whole scan with several batches takes longer.

Normally completed staged scans require at least **seven successful strict connections by default**, an observed pass rate of at least 80%, both configured DCs (2 and 4), p95 RTT at most 1,500 ms and jitter at most 500 ms. The minimum is raised according to the configured baseline/finalist budgets and pass rate; nonfinalists with baseline-only evidence are excluded. Interrupted results are provisional under the baseline minimum of three. `--single-stage` deliberately uses that baseline policy without the sustained stage. `min_score: 0` cannot bypass any policy. See [protocol and metric definitions](docs/PERFORMANCE.md) for the exact rules.

This establishes server-authenticated protocol responsiveness at test time. It does not log into an account, send messages or measure file-download throughput. No phone number, login code or Telegram API credentials are needed. A fresh MAIN authorization key stays in RAM; bounded `destroy_auth_key` cleanup is attempted. Failed cleanup can leave an unused server-side key with no account association. A `https://t.me/proxy?...` link is an MTProto share link, not an HTTP proxy. See [protocol and metric definitions](docs/PERFORMANCE.md).

**Telegram WEB (`webproxy`):** the official relay carries the existing MTProxy-encrypted stream over HTTPS or WSS. It uses a certified DNS hostname, fixed port 443, optional canonical base path and raw/dd inner secrets. A relay bootstrap or WSS 101 response alone cannot qualify a result: the same pinned-key exchange, encrypted pongs, DC coverage and finalist rules run through the relay. Python/OpenSSL has a different TLS fingerprint from Telegram’s embedded browser, so this tests protocol interoperability rather than reproducing the exact WebView/DPI behavior. Direct `tg://webproxy` actions require a client with WEB support. The optional `https://t.me/webproxy` share may currently open an unrelated channel in browsers; use the direct app link. See [official protocol research and limits](docs/TELEGRAM-WEB.md).

`testing.mtproto_profile: transport` retains the old nonce-matched `resPQ` diagnostic. It does not satisfy strict verification or produce usable Telegram link exports. Legacy snapshots are never silently upgraded to strict results.

**HTTP/SOCKS (`web`):** HTTP CONNECT, certificate-verified HTTPS-to-proxy, SOCKS4a or SOCKS5 must reach `https://www.gstatic.com/generate_204` through the proxy, negotiate certificate-verified TLS to that origin and receive HTTP 204. There is no direct connection fallback. Success measures reachability to that origin at scan time. An `https` filename often describes HTTP CONNECT support; an explicit `https://` proxy URI means TLS to the proxy. Certificate checks remain enabled.

All modes use a common ranking order across console, readable links and `top10.json`. Strict Telegram scores use reconnect confidence, encrypted-ping p95 RTT and ping jitter; ties use RTT and endpoint key. Even eight successful connections are a short, correlated sample, not proof of long-term uptime. HTTP/SOCKS retains its existing scoring. Failed or nonqualifying candidates are excluded. Account-authorized media/download testing remains a future feature.

Time-limited scans preserve completed observations, candidate coverage and the full resumable pool. Staged scans reserve the configured budget fraction for finalists and label incomplete coverage **PROVISIONAL**. The absolute deadline includes collection and checkpoint setup; cleanup and final atomic output writes can extend wall-clock exit slightly. A budget does not guarantee that ten candidates will qualify.

Files are isolated by mode and network as described above:

| File | Contents |
| --- | --- |
| `proxy.json`, `proxy.txt`, `proxy.csv` | Ranked eligible results |
| `telegram_links.txt` | Direct `tg://` links in MTProto and WEB relay modes; `https://t.me/proxy` shares in Telegram mode |
| `proxy_links.txt` | HTTP/SOCKS connection URIs in Web mode |
| `best10_links.txt` | Up to ten eligible results with metrics and links |
| `top10.json`, `top50.json`, `top100.json` | Top-N subsets; top10 is always generated |
| `snapshot.json` | Latest full or interrupted scan's summary, source reports and eligible rows |
| `completed_snapshot.json` | Last normally completed scan, retained during interrupted runs |
| `observations.json` | All completed attempt evidence, including failed and insufficient strict results; no session keys |
| `progress.json` | Read-only current stage/progress and resumability metadata |
| `history.json` | Bounded historical observations for the selected network/mode |

Private runtime state lives under `output/.state/`; it contains public proxy settings and finished evidence, never Telegram authorization keys or feed credentials. A network-level `selftest-report.json` records offline runtime/loopback diagnostics separately from proxy measurements.

A completed empty scan clears its mode's current exports. Files are replaced atomically; the dashboard reads counts and rows from a single snapshot generation. Scheduler modes are manual, continuous and interval.

## Validation

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -m ruff check .
```

Run `python main.py selftest` on the installed device for dependency, AES/runtime, parser, atomic checkpoint and real local-dashboard HTTP checks. It needs no pytest, account login or external proxy connection; it does not test Android browser intent or live Telegram connectivity. Follow the [Termux device check](docs/TERMUX-CHECK.md) for those separate manual flows. See [validation evidence](docs/TESTING.md) for actual release checks and dated live observations; local deterministic tests do not establish phone or current public-proxy performance.

## License

MIT — see [LICENSE](LICENSE).

</details>
