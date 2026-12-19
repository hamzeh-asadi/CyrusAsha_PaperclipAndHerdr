# tests/ — آزمون‌ها و بررسی‌های یکپارچگی

آزمون‌های این پوشه مکمل آزمون‌های آفلاین داشبورد (`dashboard/test_*.py`) هستند. همهٔ دستورها از **ریشهٔ مخزن** اجرا می‌شوند.

| فایل | نیاز | پوشش |
|---|---|---|
| [`test_paperclip_pm.py`](test_paperclip_pm.py) | Python | CLI `scripts/paperclip_pm.py`: ارسال `projectId` در بدنهٔ ساخت و نبود PATCH بعد از ساخت (۳ آزمون) |
| [`test_bridge.py`](test_bridge.py) | Bash/curl/jq (POSIX) | fixtureهای پل قدیمی `bridge.sh`؛ در ویندوز skip می‌شود |
| [`smoke_herdr_session.py`](smoke_herdr_session.py) | `herdr.exe` واقعی (مسیر به‌عنوان آرگومان) | سرور ایزولهٔ نام‌دار: تشخیص از سرور متوقف، فهرست خالی ایجنت‌ها، توقف سرور خودش؛ بدون برد/ایجنت |
| [`test_windows_launcher.ps1`](test_windows_launcher.ps1) | Windows PowerShell 5.1 | کشف Python و آمادگی راه‌انداز |
| [`test_windows_readiness.ps1`](test_windows_readiness.ps1) | Windows PowerShell 5.1 | منطق `Wait-PaperclipReady` |
| [`test_windows_postgres.ps1`](test_windows_postgres.ps1) | Windows PowerShell 5.1 | تشخیص PostgreSQL؛ با `-WithLocalCluster` روی کلاستر موقت |
| [`ui/desk.cjs`](ui/desk.cjs) | Node 24+، Chrome/Edge، `puppeteer-core` (اختیاری) | آزمون پذیرش مرورگر با fixture ثابت: ۵ نما، ۱۲ پالت، FA/EN، ۳۶۰/۱۴۴۰، اسکن کلیک/کیبورد، `projectId` در تلاش دوباره، سه وضعیت OpenClaw، برچسب «قدیمی»، کشف زنده/مهاجرت قدیمی/ویزارد، دمو |
| [`perf/bench_dashboard.py`](perf/bench_dashboard.py) | Python (فقط stdlib) | بنچمارک آفلاین: p95 کشف کش‌شده، single-flight، نسبت gzip و اسکن درخت مصنوعی؛ با آستانه و خروج غیرصفر در شکست |

## دستورهای متداول

```sh
python -m unittest tests/test_paperclip_pm.py -v
python -m unittest tests/test_bridge.py -v          # POSIX
python tests/smoke_herdr_session.py /path/to/herdr.exe
python -m unittest discover -s dashboard -v         # آزمون‌های اصلی داشبورد
python tests/perf/bench_dashboard.py                # بنچمارک آفلاین (p95 کشف، single-flight، gzip، اسکن)
```

آزمون مرورگر (ابزارها در `test-tools/` که Git-ignored است):

```powershell
$env:NODE_PATH = (Resolve-Path test-tools/node_modules)
$env:CHROME_BIN = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node tests/ui/desk.cjs
```

بدون `UI_SHOTS_DIR` تصویری نوشته نمی‌شود؛ برای تولید تصاویر نمونه: `$env:UI_SHOTS_DIR = '<dir>'`. آزمون‌ها هرگز به `.env`، برد واقعی، Herdr واقعی یا ایجنت واقعی وصل نمی‌شوند.

## CI

[`.github/workflows/windows-launcher.yml`](../.github/workflows/windows-launcher.yml) روی `windows-latest` آزمون‌های PowerShell، PostgreSQL موقت، `unittest` روی Python 3.14 و 3.15 و smoke تست Herdr v0.9.5 (با SHA-256 پین‌شده) را اجرا می‌کند. جزئیات بیشتر در [`dashboard/CONSTRUCTION.md`](../dashboard/CONSTRUCTION.md) و [`vault/Operations/Testing.md`](../vault/Operations/Testing.md).
