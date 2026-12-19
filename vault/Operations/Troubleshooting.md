---
title: "Troubleshooting — رفع اشکال"
aliases:
  - عیب‌یابی
tags:
  - operations/troubleshooting
updated: 2026-12-17
---

# 🛠️ Troubleshooting — نشانه ← اقدام

| نشانه | اقدام |
|---|---|
| **شرکت پیدا نشد** | در Paperclip شرکت بسازید؛ با چند شرکت `PAPERCLIP_COMPANY_ID` را در تنظیمات یا `dashboard/.env` بگذارید. |
| **هدف Herdr پیدا نشد** | `herdr session list --json` سپس `herdr --session NAME agent list`. پنجرهٔ باز یا شل ساده ایجنت نیست. برای جزئیات [[docs/SETUP.en#desk-diagnostics|بخش تشخیص ویندوز]]. |
| **Agent verification failed** | در Paperclip: **Harness / Runtime → Run test → Test details**؛ اولین خطا یا هشدار را رفع کنید. راهنما: [[docs/SETUP.en#verification|Verification]]. |
| **پنجرهٔ Herdr در انتظار تأیید** | ایجنت روی دیالوگ اجازه/سؤال است. در همان پنجره پاسخ دهید و کار را دوباره آزاد کنید؛ تیکت باز می‌ماند. |
| **`EBUSY … .install.lock` (HTTP 500)** | آزمون محیط Hermes: هر بار یک آزمون، ۳۰–۶۰ ثانیه صبر، پاک‌سازی `%TEMP%\paperclip-ai-*`. |
| **عنوان ناخوانای تیکت (`???`/`�`)** | عنوان را روی همان تیکت در Paperclip اصلاح کنید؛ تیکت جدید نسازید. جزئیات: [[docs/SETUP.en#issue-title|Issue title]]. |
| **تحویل نامشخص** | پیش از ارسال دوباره، تیکت، گزارش اجرا و پنجرهٔ ترمینال را ببینید؛ «بررسی وضعیت» را بزنید، نه اجرای مجدد. |
| **پورت ۳۱۰۰ در ویندوز آماده نیست** | با `curl.exe --noproxy "*" http://127.0.0.1:3100/api/health` بررسی کنید؛ کنسول Paperclip را ببینید؛ برای رد PostgreSQL: `.\setup-dashboard.cmd -DiagnosePostgres`. |
| **`localhost` کار می‌کند ولی `127.0.0.1` نه (یا برعکس)** | `.\setup-dashboard.cmd -PaperclipUrl http://127.0.0.1:3100` |
| **Herdr 0.9.5 و نبود `interactive_ready`** | نبودن پرچم = قابل تحویل؛ فقط `false` صریح مسدود می‌کند. |
| **مدل در OpenClaw «آماده» نیست** | `/v1/models` به‌تنهایی کافی نیست؛ سه وضعیت API، مدل و اجرای تأییدشده جدا هستند؛ «اجرای آزمایشی» را بزنید. |
| **توقف اجرا نامشخص است** | «توقف» فقط با `providerStopped: true` از آداپتور موفق نشان داده می‌شود؛ در غیر این صورت خودکار دوباره اجرا نمی‌شود. |

## نکات تشخیصی

- `python dashboard/test_connectivity.py` — بررسی فقط‌خواندنی Paperclip خودتان.
- `npm run doctor` — سلامت Paperclip (با همان `--data-dir` شروع).
- در PowerShell:

```powershell
curl.exe --noproxy "*" --max-time 8 http://127.0.0.1:3100/api/health
Get-NetTCPConnection -State Listen -LocalPort 3100 -ErrorAction SilentlyContinue | Select-Object LocalAddress, OwningProcess
```

- اگر بعد از خط `Using Python ...:` پیام `timeout` برای `/api/health` دیدید، پایتون پیدا شده و مشکل Paperclip است؛ `-StartupTimeout 300` برای نصب سرد.
- خطای HTTP یا پاسخ غیرمنتظره نشانهٔ آمادگی نیست؛ سرور دوم اجرا نکنید.

## ادامهٔ مطالعه

- [[Setup-and-Run]] · [[Worker-and-Herdr]] · [[docs/SETUP.fa|راهنمای کامل فارسی]] · [[docs/SETUP.en|Setup guide]]
