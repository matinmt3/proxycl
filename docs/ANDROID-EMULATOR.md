# Android emulator validation

Date: 2026-10-25. This audit runs the application inside official Termux on an Android emulator. It provides Android runtime evidence; physical-phone behavior and stable-release acceptance remain separate. Final suite totals and artifact identity are recorded in [TESTING.md](TESTING.md) and the release's `RELEASE-VALIDATION.json` for the packaged artifact.

## Environment

| Component | Observed version |
| --- | --- |
| Android | 14, API 34, x86_64 emulator |
| Termux APK | Official 0.118.3, x86_64 |
| Python | 3.14.8 |
| pip | 26.2.2, managed by the Termux package |
| Clang | 21.1.8; Termux package 21.1.8-3 |
| PyCryptodome | 4.2.0; 3.23.0 used only as a diagnostic comparison |
| termux-exec before repair | 1:2.3.0 |
| termux-exec after repair | 1:2.5.0-1 |

This is one x86_64 environment. It does not establish ARM device compatibility, battery use, screen-off behavior, or Telegram client compatibility.

## Native dependency build failure and repair

The first installer attempt compiled PyCryptodome's extensions and wrote the wheel, then its build subprocess aborted with signal 6 (`-6`). Android logged `Scudo ERROR: corrupted chunk header`. This occurred in the ADB `run-as` test context, after compilation, rather than as a Python exception or compiler error.

Controlled comparisons isolated the failure:

| Comparison | Outcome |
| --- | --- |
| PyCryptodome 4.2.0, old termux-exec, initial QA context | Build subprocess aborted |
| PyCryptodome 3.23.0, same environment | Same abort; downgrading Crypto did not repair it |
| PyCryptodome 4.2.0, genuine foreground Termux terminal | Wheel build passed |
| PyCryptodome 4.2.0, canonical preload path in `run-as`, old termux-exec | Still aborted; the preload symlink was not the explanation |
| Same uncached 4.2.0 build after upgrading only termux-exec to 1:2.5.0-1 | Passed |

The package-manager log confirms one upgraded package, zero new packages and zero removals in the repair transaction. The build was repeated with `--no-cache-dir`, so success did not reuse the foreground wheel. The repaired build produced `pycryptodome-4.2.0-cp39-abi3-android_24_x86_64.whl`, SHA-256 `e0cdb05e628b02b1af025b6664f9cddbc77e87e4cca8863c276e56463a3dee9d`. This identifies that diagnostic wheel, not the REVMAMAD release ZIP.

Upstream termux-exec 2.5.0 fixes an undersized argument-array allocation when intercepted execution adds an interpreter and/or Android system linker. Its reported symptom includes a Python process aborting after its child finishes. The documented fix and the single-package comparison support the diagnosis of an old termux-exec failure. They do not imply every old installation or every Python subprocess will fail. [Official fix](https://github.com/termux/termux-exec-package/commit/8b9af440), [upstream reproduction](https://github.com/termux/termux-exec-package/issues/38), [2.5.0 release notes](https://github.com/termux/termux-exec-package/blob/master/site/pages/en/projects/releases/2/v2.5.0.md).

The fresh installer now includes `termux-exec` in its existing package-install transaction before building Python dependencies. PyCryptodome requirements remain unchanged. Existing-checkout updates keep their staged-runtime path and do not automatically upgrade Termux system packages. For an affected existing environment, update the package index and the specific package in Termux, then retry:

```bash
pkg update
pkg install termux-exec
```

The successful foreground build and source inspection also provide no basis for calling this a PyCryptodome 4.2.0 regression. Its published metadata supports Python 3.14. [Official package metadata](https://pypi.org/pypi/pycryptodome/4.2.0/json).

Retained local audit logs: `install-rc2-android.log`, `qa-crypto323.log`, `qa-crypto42-canonical.log`, `qa-crypto42-foreground.log`, `qa-termux-exec-upgrade.log`, `qa-crypto42-fixed-exec.log`, and `crypto42-native.log`. These names refer to the audit evidence directory; they are not promised release assets.

## Launcher regression and automated suites

A real POSIX controlling-terminal regression reproduced a launcher failure on Android before the fix. After Ctrl+C, the fixture application confirmed that it stopped and saved, accepted its exit command, and printed its clean-exit marker; the outer launcher nevertheless exited from SIGINT (`-2`) instead of returning zero. This evidence does not show lost scan data. The fixed POSIX launcher replaces itself with the selected application process, avoiding a second process handling the terminal interrupt.

The focused Android run then passed **64 tests** covering CLI behavior, launcher signals, runner interruption and v4 CLI integration, with no failures or skips. The full Android run passed **1,116 tests**, with **11 skips**: three optional FastAPI cases because the lightweight installation omits FastAPI, and eight opt-in official-relay cases. One Python deprecation warning concerned the deliberately exercised multi-threaded `fork()` regression; it did not fail the test.

The Windows source run passed **1,117 tests**, with **10 skips**: the POSIX terminal and fork cases plus the eight opt-in official-relay cases. Its **39 installer tests passed**, including the staged fresh-install failure/retry coverage. These are source-suite results, and overlapping focused runs are not added to the full-suite totals. They do not replace an end-to-end installation or update on Android.

Evidence: `qa-launcher-before-final.log`, `qa-launcher-after.xml`, `qa-pytest-android.log`, `qa-pytest-android.xml`, and `pytest-windows-source.xml` in the local audit evidence directory.

The separate Android CLI integration run passed **49/49 checks** using actual application subprocesses, isolated personal data and output, loopback blackhole sockets and reserved `.invalid` WEB hosts. It exercised ALL/custom counts, time budgets and resume in all four modes (`mtproto`, `telegram`, `web`, `webproxy`), preserved the same scan identity on resume and produced no qualified proxy from these controlled failures. Personal-source/settings flows, doctor/selftest, menu navigation and invalid-input checks also passed. These negative fixtures establish control-flow behavior, not usable proxies or real Telegram-client performance. Evidence: `android-cli-flows.json`; the host comparison passed the same 49 checks.

## Shallow upgrade and Android lifecycle

A real upgrade from the public installer's shallow RC2 history failed because the staged Git clone did not contain the candidate fetched into `FETCH_HEAD`. The unchanged installation and personal data were retained. Fetching the pinned candidate SHA from the stage's local origin before checkout fixed the issue without contacting an additional remote. The successful runtime audit verified that the fresh, upgrade and candidate-origin repositories were all shallow. It checked the active interpreter prefix and actual launcher handoff, not just version text.

The first runtime harness attempt lacked lowercase proxy variables needed by the emulator's APT setup and stalled during package retrieval; it was stopped and retained as failed environment evidence. Retrying with the emulator's HTTP proxy explicitly configured passed the actual fresh installation. This network setup is not an application change.

A separate real foreground Termux scan advanced from 17 to 22 saved results while the emulator screen was off for five seconds. Android `am force-stop` then killed the scan. Restarting and resuming retained those 22 samples, the candidate pool and run ID, and completed all 48 negative candidates. This does not establish physical-phone suspend, battery behavior or network-outage recovery.

## Audit status

| Check | Status |
| --- | --- |
| Android full Python source suite | 1,116 passed, 11 skipped; reasons above |
| Windows full Python source suite | 1,117 passed, 10 skipped; reasons above |
| Focused Android CLI/launcher/interruption suite | 64 passed; includes the reproduced signal regression |
| Host installer regression suite | 39 passed; source fixtures, not an Android install claim |
| Android fresh installation with the repaired installer | Passed in a fresh app directory using the prepared Termux packages; real pkg/pip/menu/selftest |
| Android staged upgrade and rollback | 33 commands passed across installation and runtime flows; active isolated interpreter verified, RC2 restored, broken-pointer recovery and personal hashes preserved |
| Android CLI integration, checkpoint and resume | 49/49 passed; all four modes resumed under controlled negative input |
| Android local dashboard HTTP/backend checks | 41 passed on the actual headless service; not browser UI evidence |
| JavaScript dashboard unit suite | 35 passed on Windows |
| Android browser interaction and automatic opening | Not demonstrated; browser automation was blocked by automatic approval review |
| Final extracted ZIP, public download and SHA-256 verification | Recorded for the exact released artifact in the release validation report and publication receipt |

HTTP/backend tests and JavaScript unit tests cannot establish that the browser opens, renders correctly, or handles touch controls on Android. Prior desktop browser evidence remains separately dated in [TESTING.md](TESTING.md).

Physical-phone installation/upgrade, battery and screen-off behavior remain pending. Real-account media download and data-center migration, an actual Telegram client using WEB relays, and eighteen paired ranking trials across three days and two networks also remain pending. Emulator tests do not clear these [stable-release gates](RELEASE-GATES.json).
