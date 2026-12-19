---
title: "Setup and Run — نصب، اجرا و پیکربندی"
aliases:
  - نصب و اجرا
tags:
  - operations/setup
updated: 2026-12-17
---

# ⚙️ Setup and Run — نصب، اجرا و پیکربندی

## پیش‌نیازها

| نیاز | برای چه کاری | بررسی |
|---|---|---|
| **Node.js 24.15+ (خط 24.x) یا 26+** و **npm 11.16+** | اجرای Paperclip قفل‌شدهٔ این مخزن | `node -v` · `npm -v` |
| **Python 3.10+** (فقط stdlib) | داشبورد و worker؛ بدون `pip install` و build | `python --version` |
| **Herdr** + ایجنت واردشده | فقط برای تحویل متصل و خواندن خروجی؛ برای برنامه‌ریزی و تحویل دستی لازم نیست | `herdr --version` |

## اجرا

**راه اول — ویندوز، یک دستور (PowerShell از ریشهٔ مخزن):**

```powershell
.\setup-dashboard.cmd
```

سرور سالم موجود را دوباره اجرا نمی‌کند؛ اگر نصب محلی آماده نباشد ابتدا `npm.cmd ci` اجرا می‌شود. مهلت آمادگی ۱۸۰ ثانیه است و **بعد از نصب** حساب می‌شود.

نمونه‌های پارامتر:

```powershell
.\setup-dashboard.cmd -PythonVersion 3.14
.\setup-dashboard.cmd -PythonExe "D:\Tools\Python315\python.exe"
.\setup-dashboard.cmd -PaperclipUrl http://localhost:3200 -DashboardPort 8080
.\setup-dashboard.cmd -ExistingOnly -PaperclipUrl "http://127.0.0.1:3100"
.\setup-dashboard.cmd -DiagnosePostgres -ConfigPath "<config path>"
```

**راه دوم — دو ترمینال:**

```sh
npm ci
npm start                                # Paperclip → http://localhost:3100
```

```sh
python dashboard/app.py --open-browser   # Team Desk → http://127.0.0.1:8000
```

در Paperclip یک شرکت بسازید/باز کنید. داشبورد تنها شرکت را خودکار انتخاب می‌کند؛ با چند شرکت `PAPERCLIP_COMPANY_ID` را در `dashboard/.env` یا صفحهٔ تنظیمات بگذارید و داشبورد را دوباره اجرا کنید.

## متغیرهای `dashboard/.env`

| کلید | پیش‌فرض | معنی |
|---|---|---|
| `PAPERCLIP_API_URL` | `http://localhost:3100` | آدرس پایهٔ Paperclip، بدون `/api` |
| `PAPERCLIP_COMPANY_ID` | خودکار | شرکت هدف در حالت چند شرکت |
| `PAPERCLIP_API_KEY` | خالی | کلید محدود سمت سرور؛ در ویندوز با DPAPI در `state/secrets.dpapi` |
| `DASHBOARD_HOST` | `127.0.0.1` | آدرس اتصال؛ غیر-loopback در شروع رد می‌شود |
| `DASHBOARD_PORT` | `8000` | پورت داشبورد |
| `HERDR_DESK_EXE` | خودکار | مسیر مطلق `herdr.exe`/`herdr`؛ بدون آرگومان یا `%VAR%` |
| `HERDR_AGENT_MAP` | خالی | نگاشت قدیمی فقط‌خواندنی خروجی (مثلاً `Antigravity=agy-worker`) |
| `HERDR_CACHE_TTL` | `10` | ثانیهٔ کش فهرست ایجنت‌های Herdr |
| `OPENCLAW_API_URL` | خالی | آدرس اختیاری OpenClaw/Gateway |
| `OPENCLAW_MODEL` | خالی | نام مدل برای آزمون تأییدشدهٔ OpenClaw |
| `OPENCLAW_API_KEY` | خالی | کلید اختیاری OpenClaw؛ با DPAPI ذخیره می‌شود |

برای غیرپیش‌فرض‌ها `dashboard/.env.example` را به `dashboard/.env` کپی کنید؛ برای پیش‌فرض‌ها فایل لازم نیست. پس از ویرایش دستی `.env` داشبورد را دوباره اجرا کنید. هرگز `.env` یا `state/` را commit نکنید.

## هشدار PostgreSQL در ویندوز

پیام «Refusing to reuse PostgreSQL: its data directory belongs to another instance» از خود Paperclip است (قبل از شروع داشبورد). ابتدا با `curl.exe --noproxy "*" http://127.0.0.1:3100/api/health` بررسی کنید برد اصلی باز است یا نه؛ اگر باز است با `-ExistingOnly` وصل شوید. در غیر این صورت `.\setup-dashboard.cmd -DiagnosePostgres -ConfigPath "<cfg>"` را اجرا کنید و جدول `DB-CHECK` را در [[docs/SETUP.en|Setup guide]] ببینید. **هرگز `postmaster.pid` را حذف نکنید، PID را نکشید یا home تازه نسازید.**

## ادامهٔ مطالعه

- [[Troubleshooting]] · [[Data-and-Secrets]] · [[CLI-and-Scripts]] · [[docs/SETUP.fa|راهنمای کامل نصب (فارسی)]]
