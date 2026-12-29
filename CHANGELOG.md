# Changelog

## 5.0.0-beta.4

- Recheck saved routes and use remaining budgets for bounded discovery. Add optional foreground monitoring, six goals and local feedback summaries.
- Add a six-section Persian dashboard and independent post editors for the terminal and browser.
- Require timed, consistent media evidence for video estimates. Keep protocol qualification, user reports and media outcomes separate.
- Add guided field trials, an optional two-hour follow-up, novice evidence and a per-network readiness report. Keep v1 as the default policy.
- Resolve version-specific installers and add regression checks for archive selection and data preservation.

## 5.0.0-beta.3

- Restore quick scans with HTTPX 0.29 while enforcing the feed and probe quotas. Validate the installed transport in both selftest and doctor.
- Avoid untested HTTP transport versions in new Windows environments.
- Ignore extended Windows key codes at the copy prompt to prevent F9 and Alt+R from copying links accidentally.

## 5.0.0-beta.2

- Copy the displayed fresh Telegram list as a Persian post with Ctrl+S, C at the terminal prompt, or the dashboard button.
- Show field-specific media setup errors, allow private post entry and local corrections, and report unsuccessful transfers through the CLI exit code.
- Keep the unconfirmed-logout warning visible if saving fails and use the installed Python for Windows media instructions.
- Keep invalidated media rankings out of subsequent protocol checks until a new paired download completes.
- Refresh provisional dashboard cards on resume and discard old profile actions on network changes.
- Point the Windows online installer at the published first beta and detect missing dashboard files. Use the local ZIP for beta 2.

## 5.0.0-beta.1 — 2026-12-13 (local beta)

- Preserve valid strict results after prefilter rejection and limited feed reads. Apply current and saved age limits together, label provisional results, and suppress actions after failed spot checks.
- Restrict saved-list retests to that list and network. Rotate publishers and their feeds. Refresh broken defaults without rewriting custom lists.
- Validate paired downloads, expiry, stalls and hashes before ranking. Keep media and protocol measurements separate.
- Fit the Termux entry screen on a phone, check link handlers, and add quick and latest shortcuts. Keep dashboard commands consistent with network, count, time and data choices.
- Handle Windows console interruption in the child. Add verified local ZIP installation, repair, rollback and an offline launcher.
- Keep Telegram WEB, media and the build experimental pending client, phone and multi-network verification.

## 4.0.0-rc.3 — 2026-10-25 (prerelease)

- Replace the POSIX launcher process instead of retaining a signal-owning wrapper. Actual Android/Termux PTY testing reproduced the old Ctrl+C failure and confirmed that the application can finish handling interruption and continue to its menu.
- Keep fresh clones staged until dependency installation and imports succeed; interrupted or failed installation remains retryable. Preserve destinations created during setup and provide a separate recovery command for incomplete older installations without a managed runtime.
- Include the Termux execution helper among fresh-install package prerequisites. Its upstream fix addresses an argument-vector allocation defect reproduced by native package builds in the emulator's ADB test context; keep the crypto dependency unchanged.
- Fetch the pinned update commit explicitly into the local staging clone, fixing upgrades from the shallow repositories created by the one-line installer. Preserve rollback and personal data; handle read-only Windows Git pack cleanup only within the owned stage.
- Run Android emulator checks separately from physical-device, actual-account, Telegram WEB client and multi-day calibration gates. Version 4 remains a prerelease.

## 4.0.0-rc.2 — 2026-10-23 (prerelease)

- Recover an update even when its candidate runtime or pointer is broken; keep recovery usable through the launcher and with global CLI options. Serialize updates across different output configurations of one installation.
- Validate the complete proof time contract consistently across saved results, dashboard, exports and terminal recommendations; honour shorter current lifetimes and keep provisional staged evidence explicit. Sort direct top-N and HTTP/SOCKS exports consistently.
- Close failed media-DC senders, suppress updates during authorization imports, preserve cancellation and completed measurements, expire media rankings and refuse credential entry when the terminal cannot disable echo.
- Protect personal sources and favourites against concurrent writes from shared profiles; scope source toggles by proxy family and bind favourite actions to the actual displayed candidate.
- Reject malformed source endpoints before storing them. Distinguish collection deadlines from user interruption, accept the live HTTP testing stage, and remove misleading Resume hints after completion. Add regression coverage for the reproduced failures.
- Preserve the physical-device, real-account, real-WEB-client and multi-day ranking gates. This candidate is not a declaration that those checks passed.

## 4.0.0-rc.1 — 2026-10-23 (prerelease)

- Add OS-backed cross-process output ownership, crash recovery hints, redacted `doctor` diagnostics, personal settings and staged `update`/`update --rollback` with runtime validation and user-file collision protection.
- Version evidence and ranking policies; enforce expiry during selection, rendering, copying and export. Add experimental interleaved finalist rounds, within-session jitter/interconnection drift and a paired-calibration ledger. Keep v1 ranking the default pending field evidence.
- Retain all source memberships, detect identical feed content and distinguish known publisher accounts from unknown publishers. Add personal feeds/manual links, backups and network-scoped favourites with fresh strict rechecks.
- Add three Persian RTL dashboard groups, an MTProto share-format selector, dark/light themes, touch controls, validity explanations and read-only media reports. Fix stale library responses overwriting source mutations.
- Add the optional Telethon 1.45.0 media adapter: terminal-only credentials, MemorySession, pinned proxy routing across DCs, no history/dialog access or CDN/direct fallback, two bounded downloads and independent redacted ranking. Count cancelled partial reads and report logout confirmation.
- Validate the official WEB relay through real local TLS, four carriers at root/subpath, large transfers and forced reconnects. Preserve the experimental label.
- Physical Android, real account transfer, real WEB client and 18 paired trials across three days/two networks remain open stable-release gates.

## 3.4.0 — 2026-10-23

- Add the separate Telegram WEB relay mode, canonical raw/dd/base-path share links, manual import and bounded discovery. Implement the official HTTPS, HTTPS lanes, WebSocket and WebSocket lanes contract without executing downloaded bridge scripts. Run the existing authenticated Telegram proof through the relay; an HTTP response or WSS upgrade cannot qualify links. Document native TLS/WebView and client-link compatibility limits.
- Add adaptive attempt admission based on local event-loop lag, optional scan time budgets and reserved finalist time. Carry one absolute deadline across collection, checkpoint setup and all engines. Keep finished samples and candidate coverage honest when stopping, retaining the pending pool for Resume.
- Add Smart Resume with a seven-day candidate-pool retention bound, discard expired candidate evidence and reset stale screening decisions before retesting. Preserve fresh samples, frozen unfinished finalists, run identity and history accounting in JSON and large HTTP/SOCKS SQLite state.
- Add real loopback dashboard start/stop/resume/recheck actions with count/time/network inputs. Enforce single-flight jobs, strict input/Host/Origin/token checks, bounded JSON requests and read-only non-loopback/ASGI access. Show four separate modes and qualification explanations with touch-sized controls.
- Expand offline installed-runtime diagnostics to eleven checks including WEB vectors and actual authenticated local start/stop. Fix Markdown code-link extraction, ambiguous numeric/IDNA hosts, cancellation cleanup, WEB recheck restoration, coverage accounting and 32-column banner wrapping found during review.
- Replace the removed V2RAYCONFIGSPOOL feed with an actually retrieved shablin publisher list; the final host collection found all 51 MTProto feeds nonempty, with 2,462 deduplicated candidates. This is feed access evidence, not endpoint health.
- Physical Android execution remains unverified on this host; no ADB device is connected. Public endpoint observations and controlled reference-server interoperability are documented separately from tests.

## 3.3.0 — 2026-10-23

- Add default staged Telegram scans: transport prefilter, strict baseline, then up to twenty finalists with five additional sessions, ten pongs per session and reconnect spacing. Completed default scans require at least seven strict successes; interrupted baseline-qualified results are marked provisional.
- Persist finished evidence and resume recent matching scans across Ctrl+C/restarts. Isolate state by named network and mode, validate configuration/timestamps, and use transactional SQLite above 20,000 Web candidates rather than the small-JSON checkpoint limits. Force a stop-time flush; abrupt process termination can lose the last throttled batch.
- Add user-selected network profiles, bounded observation history and fresh rechecks of up to twenty saved qualified candidates. Historical scores never qualify a live recommendation; profiles do not automatically detect the internet connection.
- Temporarily cool down remote feeds after three consecutive network failures, then retry automatically. Preserve local/manual access, safe metadata, first-source deduplication attribution and collection cancellation semantics. The shipped source catalog remains unchanged.
- Show stage/progress, provisional evidence, source quality and history in the read-only dashboard, with copyable terminal commands. Add menu actions for resume, profile selection, history and recheck.
- Add an offline `selftest` command for installed dependencies, AES/IGE, parsing, atomic checkpoint roundtrip and a real loopback dashboard. Record a credential-free JSON report, with live Telegram and Android browser-intent checks explicitly outside its scope. Provide a separate manual Termux checklist; account-authorized media/download testing remains future work.
- Correct named-network saved-path messages, let menu Resume choose ordinary scans or saved-candidate rechecks, and clearly label unfinished finalist results as provisional baseline evidence.

## 3.2.0 — 2026-10-21

- Make MTProto and Telegram-link scans require a pinned-key RSA_PAD/DH exchange plus repeated encrypted MTProto 2.0 ping replies across independent reconnects/DCs. No account login or Telegram API credentials are used.
- Require at least three successful reconnects, configured DC coverage, observed pass rate and RTT/jitter limits before exporting usable Telegram links. Keep `transport` as an explicit diagnostic; old snapshots do not become strict results.
- Rank strict results using reconnect confidence, Telegram RTT p95 and ping jitter. Show sample counts and the Wilson lower bound; separate full probe duration from encrypted-ping RTT and avoid download-throughput or long-term uptime claims.
- Validate strict evidence/policy in dashboard APIs and client actions. Retain stopped-scan accounting and last-full snapshots; insufficient interrupted samples cannot populate the strict top ten. HTTP/SOCKS behavior is retained.
- Keep generated MAIN authorization keys in RAM and attempt bounded server cleanup; failed cleanup may leave an unused server key with no account association.

## 3.1.0 — 2026-10-08

- Add Telegram Web Link mode with real `https://t.me/proxy` links using the same MTProto sources/probe. Keep HTTP/SOCKS separate under the compatible CLI name `web`; expand the menu/dashboard to three clearly named groups.
- Replace the 54 blocked direct Telegram previews with 51 reachable, nonempty GitHub datasets. Validate every configured remote MTProto feed and retain the 64 HTTP/SOCKS feeds; record DNS/TCP diagnostics and dated source-only counts.
- On Ctrl+C during probing, retain finished attempt samples, show/export the best verified results so far and report interrupted/full/partial/skipped counts. Success rates use actual completed samples; unstarted attempts are excluded.
- Publish an interrupted current snapshot while retaining the last full `completed_snapshot.json`. Normal completion updates both; cancellation before probing preserves previous output. Return to the menu after showing partial results and stop scheduled loops.
- Add regression coverage for blocked-source recovery, real Telegram share-link exports, interrupted retries/history and three-mode dashboard states. Native Android and Docker execution remain unverified.

## 3.0.0 — 2026-10-08

- Add independent MTProto and Web scan modes, ALL/custom candidate selection, deterministic source interleaving and globally deduplicated testing. The menu retains the REVMAMAD ASCII banner and offers both modes directly.
- Add 60 remote MTProto sources and 64 Web feeds with an optional YAML catalog, independent explicit overrides, bounded reads and ordered source-health reports. See docs/SOURCES.md for provenance and host-specific availability.
- Verify HTTP CONNECT, HTTPS-to-proxy, SOCKS4a and SOCKS5 through a certificate-verified HTTPS origin response. Keep certificate checks enabled and exclude direct fallback and credentialed public entries.
- Use common composite-score ordering for console and saved top ten. Isolate exports under output/mtproto and output/web; publish atomic completed-scan snapshots with honest selected/tested/verified/eligible counts.
- Replace the dashboard with local assets, separate mode tabs, mobile result cards, source/failure details, search/sort/protocol filters, copy controls, refresh/pause and clear empty/stale/corrupt states. The stdlib server remains available in lightweight installs.
- Extend regression coverage for source catalogs, four Web transports/TLS failures, workers/cancellation, mode isolation, candidate counts, ranking consistency and dashboard APIs/client behavior. Record small dated live samples separately from deterministic tests in docs/TESTING.md.

## 2.0.0 — 2026-10-06

- Fix MTProxy encryption keys/AES counters and require a nonce-valid req_pq/resPQ response. Add raw/dd/ee FakeTLS support, strict parsing, IPv6/base64 handling, bounded workers, and cancellation cleanup.
- Make the phone dashboard work with lightweight dependencies, open the Android browser, and handle custom output folders, invalid data, search, sorting, and narrow screens.
- Add a REVMAMAD ASCII banner, version/help/config flags, clear verified/failure counts, and resilient menu errors. Up to ten real results are displayed; unsuccessful candidates are excluded.
- Validate configuration, resolve paths independently of the launch directory, score failed proxies as zero, and atomically replace filtered exports, including empty runs.
- Improve installer retry/path/clone handling and verify dependencies before launch. Replace dead default feeds and remove malformed example proxies.
- Add regression coverage across menu/CLI, config, collection, transport, workers, ranking, output, dashboard, scheduler, and installer. See docs/TESTING.md for evidence and platform limits.

## 1.0.0

Initial public release with an automatic Termux installer and CLI menu.
