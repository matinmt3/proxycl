# REVMAMAD 5.0.0-beta.4 validation

Run the following checks on the extracted, manifest-verified package in a disposable profile.

```bash
python main.py selftest
python main.py doctor
python -m pytest -q
node --test tests/dashboard_client.test.cjs tests/dashboard_presentation.test.cjs
python main.py field readiness
```

Use [the field protocol](V5-FIELD-FA.md) and [the release criteria](RELEASE-GATES.json) for the exact build under test. An empty field ledger is not evidence of success. Keep synthetic sessions, emulated Android, physical Termux, real client observations, public WEB connectivity and authenticated media results separate. The sections below document earlier releases only.

---

# Version 4.0.0-rc.3 validation

Date: 2026-10-25. This is a **prerelease**. The release asset `RELEASE-VALIDATION.json` records the exact source commit, ZIP hash and extracted-artifact checks. Earlier evidence is retained in [RC2](archive/TESTING-v4-rc2.md), [RC1](archive/TESTING-v4-rc1.md) and [v3.4](archive/TESTING-v3.4.md). Repeated or overlapping suites are not added together.

## Reproduced and corrected

- The POSIX launcher retained a second signal-owning process. An Android controlling-terminal regression failed on RC2 and passed after replacing that wrapper with the application process. A real application scan now also passed terminal Ctrl+C, saved provisional results, returned to the menu and resumed the same candidate pool.
- A failed dependency installation left a fresh checkout looking installed. Fresh clones now stay staged until imports work; failure remains retryable. Destination races preserve unrelated files. Incomplete old checkouts receive a separate recovery-install command. Managed-runtime updates do not require base Python to own their dependencies.
- Old Termux `termux-exec` 2.3.0 caused a reproducible native-build abort in the ADB test context. The same uncached build passed after upgrading only that package to 2.5.0-1. Fresh installs now include it in package prerequisites. Crypto requirements were not downgraded. See the [diagnosis and official references](ANDROID-EMULATOR.md).

- A shallow installation could fetch a new candidate but omit it from the staged clone. A real Android upgrade failed at checkout. Explicitly fetching the pinned SHA from the local installation into staging repaired it. Real depth-1 Git regressions also cover branch-only FETCH_HEAD candidates and Windows read-only pack cleanup.

- A previous regression used a 150 ms wall-clock budget and could expire during emulator setup. A controlled policy clock now tests the same cancellation/reserve/resume assertions independently of disk speed; a deliberately slow checkpoint reproduced the old failure and passed after correction. The final timing file passed 13 tests on Android.

## Executed checks

| Check | Observed result |
| --- | --- |
| Android 14/API 34 x86_64, official Termux 0.118.3, Python 3.14.8 | 1,116 Python tests passed; 11 skipped |
| Windows, Python 3.14.6 | 1,117 Python tests passed; 10 skipped |
| Dashboard JavaScript | 35 passed |
| Android real CLI processes | 49 checks passed: sources, settings, diagnostics, menu navigation, invalid inputs, ALL/custom/time and same-pool Resume in all four compatible modes |
| Android actual launcher/menu | Terminal-generated Ctrl+C returned to menu; saved samples and run identity survived Resume. Separate SIGKILL recovery also passed |
| Android screen-off / force-stop | Five seconds with screen off advanced saved results from 17 to 22. Android `am force-stop` killed the real foreground Termux scan. Restart resumed all 48 candidates with the same pool/run ID and all 22 saved samples preserved |
| Android dashboard HTTP service | 41 checks passed: assets, local authorization/origin restrictions, source management, concurrent-start refusal, ALL start, stop/save, same-scan resume and clean server shutdown |
| Android installer / staged runtime | 33 real commands passed: fresh application-directory install, RC2 upgrade, active isolated interpreter handoff, selftest, rollback and broken-pointer recovery; synthetic personal files preserved; all three fixture repositories verified shallow |
| Final extracted ZIP | See exact checks and manifest hashes in the release validation report |

The Android suite skips three optional FastAPI adapter cases absent from the lightweight install and eight opt-in official-relay cases. Windows skips two POSIX-only cases and the same eight relay cases. Android has one deliberate multi-threaded-fork deprecation warning; Windows has one FastAPI/Starlette dependency warning. Neither warning failed a test. The unchanged eight official relay scenarios passed separately during RC2; they were not rerun or counted as new Android evidence.

The controlled CLI, interruption and dashboard scans use failing loopback/reserved-name candidates. Their top ten must remain empty. They prove workflow and rejection behavior, not positive Telegram performance. Dashboard HTTP checks do not demonstrate Android browser rendering, touch or automatic opening; automatic approval review blocked the browser-opening command. The prior desktop browser evidence is separately dated in the RC2 report.

## Bounded live emulator observations

A real scan selected ten MTProto candidates from 2,613 collected candidates. All ten failed the transport screen (seven timeouts, three invalid handshakes); no Telegram recommendation was emitted. All 51 remote MTProto feeds were nonempty; the additional local manual source was empty.

HTTP/SOCKS fetched 64 nonempty feeds and collected 195,966 candidates. Ten were selected and one qualified under the HTTP/SOCKS policy. Telegram WEB collected one candidate, which timed out at the transport screen and did not qualify. HTTP/SOCKS approval is not Telegram approval. Feed count is not publisher independence or working-proxy count.

This is an emulator using the host's NAT connection; feed retrieval used the host's configured HTTP proxy. It is not a physical mobile network, a ranking comparison or a promise that any endpoint remains available.

## Repeat verification

```bash
python -m pip install -r requirements-lite.txt pytest pytest-asyncio
python -m pytest -q
python main.py selftest
python main.py doctor
node --test tests/dashboard_client.test.cjs
python -m ruff check .
python -m black --check .
bash -n install.sh
```

Optional account-adapter tests require `requirements-media.txt`. The official relay fixture is opt-in and documented in `tests/test_webproxy_certified_interop.py`.

## Stable promotion remains pending

One x86_64 emulator cannot establish physical ARM phone compatibility, battery/suspend behavior or Telegram client integration. Physical-phone installation/upgrade, real account download and media-DC migration, an actual WEB-capable Telegram client, and eighteen paired trials across three days/two networks with independent 5/30-minute holdouts remain pending. Ranking v1 stays default, v2 and WEB remain experimental, and CDN media migration remains unsupported.

The [machine-readable release gates](RELEASE-GATES.json) preserve these limits. Version 3.4 remains latest stable.
