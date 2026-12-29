# REVMAMAD 5.0.0-beta.4

این نسخه آزمایشی است. برای نصب همین ساخت از ZIP و راهنمای زیر استفاده کنید. دستورهای کوتاه [صفحهٔ اصلی](https://github.com/matinmt3/proxycl#readme) نسخهٔ عمومی معرفی‌شده در آن صفحه را نصب می‌کنند. با `python main.py --version` شمارهٔ نسخه را ببینید.

## مسیر سریع

۱. از گزینهٔ `8` شبکه را مشخص کنید. اتصال به اپراتور را خود برنامه تشخیص نمی‌دهد. برای ذخیرهٔ این انتخاب گزینهٔ `17` را بزنید.

۲. با `J` ابتدا حداکثر سه پیشنهاد تازهٔ MTProto روی همین شبکه دوباره آزمایش می‌شوند. اگر نتیجه‌ای نبود، برنامه در زمان و دادهٔ باقی‌مانده، چند منبع از ناشران متفاوت و حداکثر ۱۲ نامزد را امتحان می‌کند. سقف پیش‌فرض سه دقیقه و ۸ MiB است. توقف دستی، نتیجهٔ ناقص یا پایان بودجه باعث شروع جست‌وجوی دوم نمی‌شود. این جست‌وجو جای اسکن کامل و صف ذخیره‌شده را نمی‌گیرد.

۳. پس از نمایش نتایج، کلید Enter شما را از منوی کپی به انتخاب لینک می‌برد. با ۱، ۲ یا ۳ لینک همان رتبه را باز کنید. فعال‌کردن پروکسی در تلگرام با خودتان است. ثبت بازخورد اختیاری است. از منوی `M` با `F` برای نتیجهٔ ذخیره‌شده بازخورد بدهید و با `X` گزارش هفت و سی روز اخیر را ببینید.

۴. برای مقایسهٔ قابل تکرار از `19` استفاده کنید. نتیجهٔ پیام، برآورد ویدئو و سرعت دانلود کاربردهای متفاوت دارند. حالت ویدئو به دو نمونهٔ معتبر دانلود با حجم و هش برابر نیاز دارد و پخش واقعی ویدئو را آزمایش نمی‌کند. حالت پایداری از سابقهٔ بازآزمایی‌های مستقل برای اولویت‌بندی استفاده می‌کند. نمایش «تکرارشده» نیازمند دست‌کم سه موفقیت در بازه‌ای حداقل سی‌دقیقه‌ای است و به معنای اتصال پیوسته نیست. خبر موفقیت تلگرام فقط با مشاهدهٔ کاربر تأیید می‌شود.

```bash
python main.py connect --network wifi --open
python main.py connect --network wifi --goal lite
python main.py compare --network wifi --goal stability
python main.py insights --network wifi
python main.py monitor --network wifi --interval 15 --rounds 3 --data-mib 8 --alert
```

هدف‌های قابل انتخاب `message`، `download`، `video`، `balanced`، `stability` و `lite` هستند. حالت کم‌مصرف حداکثر ۱ MiB و یک پیشنهاد دارد. سوابق شبکه و بازخورد می‌توانند اولویت بازآزمایی را تغییر دهند. امتیاز رسمی همچنان با سیاست `v1` و شواهد تازه محاسبه می‌شود.

**پایش دوره‌ای** با `W` از سه گزینهٔ برتر اسکن ذخیره‌شدهٔ MTProto شروع می‌شود. در ترمینال باز، میان دورها ۵، ۱۵، ۳۰ یا ۶۰ دقیقه فاصله می‌گذارد. برای کل دوره سقف ۸ MiB یا مقدار کمتر تنظیم‌شده اعمال می‌شود. زمان مجاز هر دور حداکثر سه دقیقه است. با Ctrl+C متوقف می‌شود. زنگ ترمینال اختیاری است و به تنظیمات دستگاه بستگی دارد. اگر اسکن تازه‌ای جای نتایج اولیه ذخیره شود، پایش متوقف می‌شود. پایش شبکه و پروکسی را خودکار عوض نمی‌کند.

**حریم خصوصی** بازخورد در پوشهٔ خروجی همان شبکه و نوع آزمون ثبت می‌شود. فایل `experience-v1.json` فقط زمان، شناسهٔ هش‌شده و نوع مشاهده را دارد. تا ۳۰۰۰ رکورد نگه داشته می‌شود. داده‌های قدیمی‌تر از سی روز در گزارش نادیده گرفته می‌شوند و با ثبت بعدی حذف می‌شوند. فایل‌های خروجی را عمومی نکنید. دادهٔ آزمون واقعی انتشار با فرمان `field` جداگانه ثبت می‌شود. برای هر شبکه هم شناسه و هم نام پروفایل متفاوت انتخاب کنید.

**سایر گزینه‌ها**

- با `S` حداکثر ۳۰ مورد MTProto را در ۲ دقیقه و با سقف ۸ MiB امتحان کنید. سقف کوچک‌تر کاربر حفظ می‌شود. `L` نتایج ذخیره‌شده را بدون تست تازه نشان می‌دهد. `M` سایر گزینه‌ها را باز می‌کند و شماره‌های قبلی هم کار می‌کنند.
- با `7` صف متوقف‌شده را ادامه دهید. برای آزمون مجدد همان فهرست از گزینهٔ `10` استفاده کنید. شکست بازآزمایی سریع لینک قبلی را کنار می‌گذارد. برای سنجش دوباره از گزینهٔ `10` یا یک اسکن تازه استفاده کنید.
- رتبهٔ دانلود به دو دریافت هم‌اندازه با هش برابر و شواهد معتبر روی همان شبکه نیاز دارد. افزایش صدک ۹۵ به دست‌کم دو برابر و دست‌کم ۲۵۰ میلی‌ثانیه بیشتر از بررسی پیشین هشدار می‌دهد. این هشدار امتیاز را عوض نمی‌کند.
- تنظیمات ذخیره‌شدهٔ آلفا با فهرست‌های پیش‌فرض دست‌نخورده، منابع جدید را هنگام اجرا می‌خوانند. فهرست سفارشی و فایل دستی حفظ می‌شوند. اگر فهرست را تغییر داده‌اید، تغییرات [منابع](docs/SOURCES.md) را بررسی کنید.

## کپی فهرست برای تلگرام

`P` پیش‌نمایش، `T` تنظیم قالب و `R` بازآزمایی حداکثر سه مورد از فهرست ذخیره‌شده را باز می‌کند. بعد از بازآزمایی دوباره تأیید کنید. سقف ۳، ۵ یا ۱۰ لینک، عنوان، برچسب، نام کانال، تاریخ شمسی، تأخیر، نوع پروکسی و حذف موارد تکراری نسبت به کپی قبلی قابل تنظیم‌اند. فرمت ترمینال و مرورگر مستقل است. تاریخچهٔ حذف تکراری در مرورگر به همان زبانه محدود است.

۱. پیش از اسکن، از گزینهٔ `8` نام شبکه را انتخاب کنید. برای درج «همراه اول» بنویسید `mci`، برای «ایرانسل» `irancell` و برای «رایتل» `rightel`. گزینهٔ `17` انتخاب را ذخیره می‌کند. نام شبکه به انتخاب شما وابسته است و در حالت `default` عبارت «نامشخص» درج می‌شود.

۲. بعد از نمایش فهرست تأییدشده، وقتی راهنمای کپی را دیدید `Ctrl+S` یا `C` بزنید. `Enter` بدون کپی ادامه می‌دهد. برای کپی دوباره از `L` و سپس نوع همان آزمون استفاده کنید. در داشبورد هم می‌توانید از دکمهٔ «کپی فهرست تلگرام» یا `Ctrl+S` استفاده کنید.

۳. پیش از ارسال، متن را در تلگرام بچسبانید و بررسی کنید. متن شامل نام شبکه، ساعت محلی آخرین آزمون فهرست، تعداد واقعی، حداکثر ده لینک HTTPS به ترتیب نمایش، یادآوری پایداری و امضای `@SymexVPN` است. هرکس این متن را ببیند به لینک و کلید اتصال پروکسی دسترسی دارد. برنامه خودش چیزی ارسال نمی‌کند.

فقط نتایج کامل و تازهٔ MTProto و Telegram WEB کپی می‌شوند. برای نتایج موقت، ابتدا اسکن را با گزینهٔ `7` کامل کنید. اگر ترمینال کپی را پشتیبانی نکرد، از دکمهٔ داشبورد استفاده کنید. در صورت محدودیت مرورگر، متن آماده برای کپی دستی نمایش داده می‌شود.

## نصب ZIP بتا در ویندوز

در پوشهٔ بسته، کنار `install.ps1` و ZIP و `SHA256SUMS.txt`، این فرمان‌ها را در PowerShell اجرا کنید. فایل‌ها را فقط از مبدأ مورد اعتماد بگیرید. مقدار هش را با گزارش ساخت مقایسه کنید.

```powershell
$zip = Join-Path $PWD 'REVMAMAD-v5.0.0-beta.4.zip'
$hash = ((Get-Content .\SHA256SUMS.txt -First 1) -split '\s+')[0]
& .\install.ps1 -ArchivePath $zip -ArchiveSHA256 $hash -InstallDir (Join-Path $HOME 'Revmamad-v5-beta4-win')
```

پس از نصب، `Run-REVMAMAD.cmd` را در پوشهٔ نصب اجرا کنید. راه‌اندازی دوباره به GitHub وابسته نیست. اجرای `.\Run-REVMAMAD.cmd update --check` فایل‌های نصب را بررسی می‌کند. برای بررسی بستهٔ بعدی، `--file $zip --sha256 $hash` را هم اضافه کنید. برای نصب، `--check` را بردارید. پس از ارتقای موفق، `.\Run-REVMAMAD.cmd update --rollback` ساخت قبلی را برمی‌گرداند. برای ترمیم فایل حذف‌شده همان بسته را با همان مسیر نصب دوباره اجرا کنید. تغییر وابستگی‌ها نیاز به نصب در پوشهٔ جداگانه دارد.

## شروع کار

این شاخه برای آزمون نسخهٔ ۵ است. در ترموکس نام شبکه را خودتان انتخاب کنید. برای نمونه، پس از یک اسکن موفق روی وای‌فای می‌توانید سه پیشنهاد تازه را دوباره بسنجید و لینک گزینهٔ اول را باز کنید.

```bash
python main.py best10 --network wifi --count 30 --minutes 5 --data-mib 8
python main.py quick-open --network wifi --goal message --open
python main.py compare --network wifi --goal download
```

سقف مصرف برای هر اجرای اسکن تعیین می‌شود. برنامه بایت‌های خوانده‌شده و نوشتن‌های تحویل‌داده‌شده به جریان برنامه را می‌شمارد. DNS، سربار TCP/TLS و ارسال مجدد شبکه می‌توانند مصرف واقعی گوشی را بیشتر کنند. در هر اجرا حداکثر نیمی از سقف برای دریافت منابع در دسترس است. ادامهٔ اسکن بودجهٔ تازه‌ای می‌گیرد.

اگر اسکن وای‌فای را متوقف کرده‌اید، پس از تغییر اینترنت گوشی، فرمان زیر نامزدهای همان صف را روی دیتای موبایل از ابتدا می‌سنجد. برای توصیهٔ دانلود باید گزارش معتبر دو دور آزمون مدیا هم موجود باشد.

```bash
python main.py best10 --from-network wifi --network mobile --minutes 5 --data-mib 8
python main.py field --help
```

در RC3، اجرای واقعی روی شبیه‌ساز Android 14 و Termux بررسی شده است؛ مشکل Ctrl+C و بازیابی نصب ناقص اصلاح شده‌اند. جزئیات و محدودیت‌های آزمون در [گزارش شبیه‌ساز](docs/ANDROID-EMULATOR.md) آمده است.

راهنمای کامل فارسی: [نسخهٔ ۴](docs/V4-FA.md)، [شواهد آزمون](docs/TESTING.md)، [معیارهای انتشار](docs/RELEASE-GATES.json).

Test Telegram server identity, encrypted ping replies and independent reconnects through MTProto proxies. The default scan screens candidates, runs strict sessions, then retests up to twenty finalists for longer before recommending up to ten. Support Telegram WEB relays over certified HTTPS/WSS as an independent fourth mode. Export direct `tg://` links and Telegram HTTPS shares; test HTTP/SOCKS internet proxies separately. Adaptive workers, optional time budgets and local dashboard controls make long scans easier to manage. Stop with Ctrl+C, retain provisional evidence and resume a recent matching scan. Network profiles keep results and history separate.

## نصب آنلاین نسخهٔ دارای انتشار عمومی

پس از انتشار همین برچسب، اجرای مستقیم `install.ps1` در ویندوز فقط فایل همین نسخه و SHA-256 ثبت‌شده در گیت‌هاب را درخواست می‌کند. پیش از انتشار یا در حالت آفلاین، مسیر ZIP و هش تأییدشدهٔ آن را مانند مثال بالا بدهید. اجرای نصب‌کننده بدون مشخص‌کردن مسیر و هش به نسخه‌های پیشین برنمی‌گردد. شاخه و پوشهٔ پیش‌فرض نصب‌کنندهٔ ترموکس هم به بتای چهارم اختصاص دارد. در ترموکس پیش از انتشار شاخه، نصب از ZIP را انتخاب کنید.

## نصب بستهٔ ZIP روی Termux

فایل `REVMAMAD-v5.0.0-beta.4.zip` را به پوشهٔ Download گوشی منتقل کنید. اگر Termux هنوز به دانلودها دسترسی ندارد، یک‌بار `termux-setup-storage` را اجرا کنید و مجوز را روی گوشی بدهید. دستورات زیر آرشیو را در یک پوشهٔ تازه و جدا از نصب قبلی باز می‌کنند.

```bash
(
  set -e
  pkg install -y python python-pip libexpat git clang make pkg-config termux-exec
  python -I -c 'import pyexpat'
  cd "$(mktemp -d "$HOME/revmamad-v5.XXXXXX")"
  python -m zipfile -e "$HOME/storage/downloads/REVMAMAD-v5.0.0-beta.4.zip" .
  cd Revmamad-v5.0.0-beta.4
  sha256sum -c --quiet MANIFEST.sha256
  python -m pip install -r requirements-lite.txt
  python main.py selftest
  printf 'Next launch: cd %q && python launcher.py\n' "$PWD"
  python launcher.py
)
```

برای راه‌اندازی دوباره، فرمان چاپ‌شده در همان ترمینال را اجرا کنید. روش ثبت ساخت برنامه، شرایط گوشی و مشاهدهٔ مستقیم در تلگرام در [راهنمای آزمون میدانی](docs/V5-FIELD-FA.md) آمده است.

## آزمون اختیاری دانلود در ترمینال

ابتدا یک اسکن کامل و تازهٔ MTProto روی شبکهٔ موردنظر بگیرید. فرمان‌ها را در پوشهٔ برنامه اجرا کنید. اگر نسخهٔ ویندوز را با نصب‌کننده گرفته‌اید، در PowerShell از پایتون همان نصب استفاده کنید.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-media.txt
.\Run-REVMAMAD.cmd best10 --mode mtproto --network mobile --count 30
.\Run-REVMAMAD.cmd media-test --mode mtproto --network mobile --top 1 --budget-mib 24
```

در Termux فرمان‌های زیر را اجرا کنید.

```bash
python -m pip install -r requirements-media.txt
python launcher.py best10 --mode mtproto --network mobile --count 30
python launcher.py media-test --mode mtproto --network mobile --top 1 --budget-mib 24
```

در منوی ترمینال هم می‌توانید گزینهٔ `16` را انتخاب کنید. اگر اسکن کامل یا وابستگی لازم موجود نباشد، برنامه پیش از درخواست اطلاعات حساب راهنمایی می‌کند. لینک یک پیام دارای فایل در کانال عمومی را با قالب `https://t.me/CHANNEL/123` وارد کنید. لینک پروکسی، گروه خصوصی یا لینک دارای پارامتر پذیرفته نمی‌شود.

شناسه و هش API برنامهٔ شخصی، شمارهٔ بین‌المللی و کد ورود را فقط در ترمینال خودتان وارد کنید. هنگام تایپ این داده‌ها نمایش داده نمی‌شوند. Enter خالی آزمون را لغو می‌کند. خطای قالب ورودی تا سه بار روی همان فیلد قابل تصحیح است. در صورت نمایش `not_confirmed` وضعیت نشست را در بخش دستگاه‌های تلگرام بررسی کنید. [جزئیات محدودیت‌ها و حریم خصوصی](media_test/README.md)

## Menu and commands

| Menu | Action |
| --- | --- |
| S / L / M | Short MTProto scan / latest saved results / more actions |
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
| 14–17 | Diagnostics, personal sources, optional media test and settings |
| 18 | Recheck up to three recent Telegram candidates |
| 19 | Compare Telegram candidates for messages or downloads |
| 20 | Set the per-scan application data allowance |
| 21 | Test a stopped queue on the currently selected network |

Each scan offers **1 ALL / 2 Custom count / 0 Back**. A custom N limits unique candidates after deduplication and rotation across publisher accounts, then feeds; it does not request N successful results. ALL selects the whole collected pool. Default Telegram scans run a transport prefilter on that pool and full strict tests on its passing candidates; `--no-prefilter` applies full strict tests to every selected candidate. Large HTTP/SOCKS collections can take a long time, so start with a small N on a phone. The terminal shows stage, counts, approximate remaining time and failed attempts. Fewer than ten results means fewer passed verification and output filters.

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

The dashboard has three groups (MTProto, Telegram WEB Proxy and HTTP/SOCKS), an MTProto share-format selector, live stage/progress, provisional labels, source-quality counts, network history, filtering and copyable qualifying links. Strict cards show **Telegram RTT p95**, session passes as **n/N**, matched pong/DC counts and a labeled reliability lower bound. The separate **Probe duration** includes setup time. Old transport-only results are read-only evidence and request a new strict scan; malformed strict metadata cannot enable connection actions. Refresh/pause controls manage dashboard updates; polling pauses while hidden. The standard local dashboard provides real Start, Stop & save, Resume and Recheck controls, with one active job and explicit Scan/Recheck resume selection. It validates network/count/time inputs, an unpredictable per-server header token, exact Host/Origin and loopback peers. Controls bind to `127.0.0.1`; `--read-only` disables them. A non-loopback configured host and the optional ASGI adapter remain read-only. The standard server blocks cross-site embedding and cross-origin control requests. Commands remain available to copy. Assets are local, with no CDN dependency. Use `dashboard --network NAME` to view the intended profile.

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

All modes use a common ranking order across console, readable links and `top10.json`. Strict Telegram scores use reconnect confidence, encrypted-ping p95 RTT and ping jitter; ties use RTT and endpoint key. Even eight successful connections are a short, correlated sample, not proof of long-term uptime. HTTP/SOCKS retains its existing scoring. Failed or nonqualifying candidates are excluded. The optional media-test command records a separate sample from a public test file.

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
