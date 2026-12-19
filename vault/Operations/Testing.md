---
title: "Testing — آزمون‌ها و تضمین کیفیت"
aliases:
  - آزمون‌ها
  - QA
tags:
  - operations/testing
updated: 2026-12-17
---

# ✅ Testing — آزمون‌ها و تضمین کیفیت

## دستورهای اصلی

```sh
python -m unittest discover -s dashboard -v    # آفلاین، بدون شبکه/npm/ایجنت
python -m unittest tests/test_paperclip_pm.py -v
python tests/perf/bench_dashboard.py           # بنچمارک آفلاین با آستانه
python dashboard/test_connectivity.py          # بررسی فقط‌خواندنی Paperclip خودتان
node --check dashboard/i18n.js && node --check dashboard/desk.js
```

## نتیجهٔ اجرای امروز (۱۷ دسامبر ۲۰۲۶، همین دستگاه)

| بررسی | نتیجه |
|---|---|
| `python -m unittest discover -s dashboard` | **PASS — ۱۰۱ آزمون OK** (شامل ۲۱ آزمون `test_discovery.py`) |
| `python -m unittest tests/test_paperclip_pm.py` | **PASS — ۳ آزمون OK** |
| `node --check` روی `i18n.js`، `desk.js`، `theme-init.js`، `tests/ui/desk.cjs` | **PASS** |
| آزمون مرورگر `tests/ui/desk.cjs` با Edge + `puppeteer-core` در `test-tools/` | **PASS** (fixture ثابت؛ کشف زنده، مهاجرت قدیمی، ویزارد، ۳۶۰/۱۴۴۰، FA/EN) |
| `python tests/perf/bench_dashboard.py` | **PASS** — p95 کشف کش‌شده ≈ ۴ms، ۶ خوانندهٔ هم‌زمان → ۱ فراخوانی Herdr، gzip ≈ ۲۴٪ حجم خام، اسکن ۱۵۵ پوشه ≈ ۴۳ms |
| Herdr واقعی / مدل واقعی / Paperclip واقعی | اجرا نشد؛ همهٔ آزمون‌ها با fixture آفلاین‌اند |

## آزمون‌های آفلاین داشبورد (`dashboard/test_*.py`)

| فایل | پوشش |
|---|---|
| `test_apis.py` | HTTP زندهٔ loopback: آمادگی، انتخاب شرکت، اعتبارنامه‌ها، سازگاری راه‌انداز |
| `test_team_desk.py` | ACLهای داشبورد، استخدام با حفظ تأییدیه، اعتبارسنجی طرح، ساخت جزئی/تکرار، تحویل دستی |
| `test_discovery.py` | قواعد کشف (آمادگی، هویت، اثرانگشت، legacy preview، علت stalled)، کش/refresh/single-flight، خطای هر نشست، Paperclip آفلاین، مسیر مهاجرت و ردهای آن، ETag/gzip دارایی‌ها |
| `test_herdr_worker.py` | هویت اجرا و محدودهٔ تیکت، تعارض checkout، هویت هدف، خطای CLI، ثبت بازبینی انسانی؛ کشف نشست/ایجنت |
| `test_locale.py` | پوشش کاتالوگ، تطابق آرگومان‌ها بین زبان‌ها، مسیرهای دارایی محلی، قرارداد خطای HTTP در هر دو زبان |
| `test_commercial.py` | سقف‌های اسکن، رد junction/symlink (شامل فالبک reparse در Python 3.10/3.11)، رجیستری، اسکن جریانی، اعتبارسنجی تنظیمات، مهاجرت/بازگشت DPAPI، سه‌حالتهٔ OpenClaw، طرح‌های محدود به پروژه، اجراها |

## آزمون‌های سایر پوشه‌ها

| فایل | پوشش |
|---|---|
| `tests/test_paperclip_pm.py` | `projectId` در بدنهٔ ساخت و نبود PATCH بعد از ساخت |
| `tests/test_bridge.py` | fixtureهای جدا و قدیمی پل Bash (POSIX؛ در ویندوز skip) |
| `tests/smoke_herdr_session.py` | سرور ایزولهٔ نام‌دار Herdr واقعی: تشخیص از سرور متوقف، فهرست خالی ایجنت‌ها، توقف سرور خودش |
| `tests/test_windows_launcher.ps1` | کشف Python و آمادگی در Windows PowerShell 5.1 |
| `tests/test_windows_readiness.ps1` | منطق `Wait-PaperclipReady` |
| `tests/test_windows_postgres.ps1` | تشخیص PostgreSQL (با `-WithLocalCluster` روی کلاستر موقت) |
| `tests/ui/desk.cjs` | آزمون پذیرش مرورگر با fixture ثابت: ۵ نما، ۱۲ پالت، FA/EN، عرض ۳۶۰/۱۴۴۰، اسکن با کلیک/کیبورد، `projectId` در تلاش دوباره، سه وضعیت OpenClaw، کشف زنده/ثبت سریع/مهاجرت قدیمی/ویزارد، دمو، بدون سرریز |
| `tests/perf/bench_dashboard.py` | بنچمارک آفلاین: p95 کشف کش‌شده (< ۳۰۰ms)، single-flight، نسبت gzip، اسکن درخت مصنوعی (< ۵s) |

## اجرای آزمون مرورگر (اختیاری)

```powershell
$tools = Join-Path $env:TEMP 'cyrusasha-desk-ui'
npm.cmd install --prefix $tools --ignore-scripts --no-audit --no-fund puppeteer-core@26.3.0
$env:NODE_PATH = Join-Path $tools 'node_modules'
$env:CHROME_BIN = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
node tests/ui/desk.cjs
$env:UI_SHOTS_DIR = Join-Path $env:TEMP 'cyrusasha-desk-shots'
node tests/ui/desk.cjs    # تصاویر اختیاری view-<tab>-<lang>-1440.png
```

`test-tools/` (Git-ignored) ابزارهای پرتابل توسعه است: `puppeteer-core`، Chromium headless shell و `herdr/herdr.exe` شبیه‌سازی‌شده برای E2E. این‌ها وابستگی داشبورد نیستند.

## CI

`.github/workflows/windows-launcher.yml` روی `windows-latest`:
1. `tests/test_windows_launcher.ps1` و `test_windows_readiness.ps1` در PowerShell 5.1
2. `tests/test_windows_postgres.ps1 -WithLocalCluster`
3. ماتریس Python 3.14 و 3.15 → `unittest discover -s dashboard -v`
4. دانلود Herdr v0.9.5 با SHA-256 پین‌شده → `tests/smoke_herdr_session.py` (بدون ایجنت/برد واقعی)

## قواعد هنگام تغییر رفتار

- برای هر تغییر رفتار یک آزمون آفلاین در مرز مربوطه اضافه کنید.
- در تست‌های worker کلید برد داشبورد تزریق نکنید.
- کلید جدید `strings.json` را در **هر دو** زبان با همان `{placeholder}` اضافه کنید.
- نتیجهٔ واقعی Herdr/مدل یا GUI دستی را «اجرا نشد» گزارش کنید، نه پاس.

## ادامهٔ مطالعه

- [[dashboard/CONSTRUCTION|یادداشت ساخت و آزمون]] · [[PROJECT_STATUS|گزارش وضعیت]] · [[Security]] · [[Home]]
