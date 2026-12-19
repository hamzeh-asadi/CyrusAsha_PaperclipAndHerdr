---
title: "CLI and Scripts — ابزارهای خط فرمان و راه‌اندازها"
aliases:
  - اسکریپت‌ها
  - CLI
tags:
  - component/tooling
updated: 2026-12-17
---

# 🧰 CLI and Scripts — ابزارها و راه‌اندازها

## `scripts/paperclip_pm.py` (۳۱۴ خط) — CLI اختیاری مدیر پروژه

CLI محلی برای عامل مدیر یا اپراتور؛ با Paperclip صحبت می‌کند و هیچ وابستگی خارج از stdlib ندارد.

| زیرفرمان | کار | گزینه‌های مهم |
|---|---|---|
| `status` | نمایش شرکت، پروژه‌ها، ایجنت‌ها و تیکت‌های باز | `--json` |
| `plan` | ساخت والد + زیرکارهای تخصیص‌یافته در `backlog` | `--title` یا `--parent`، `--project`، `--step "Title::Assignee[::Description]"` یا `--steps-json` |
| `assign` | تخصیص تیکت به ایجنت | `--issue`، `--to`، `--project` |
| `release` | آزادسازی تیکت backlog به `todo` یا `in_progress` | `--issue` |
| `sheet` | چاپ برگهٔ کار یک تیکت | `--issue` |
| `review` | علامت‌گذاری تیکت دستی in-progress به‌عنوان آمادهٔ بازبینی | `--issue` |
| `comment` | افزودن کامنت به تیکت | `--issue`، `--body` |
| `wake` | بیدارکردن ایجنت متصل به Herdr | `--agent` |

نکته: `plan` مقدار `projectId` را در همان بدنهٔ ساخت می‌فرستد و بعد از ساخت PATCH نمی‌زند (آزمون `tests/test_paperclip_pm.py`).

## راه‌انداز ویندوز

| فایل | نقش |
|---|---|
| `setup-dashboard.cmd` | نقطهٔ ورود یک‌کلیکی PowerShell از ریشهٔ مخزن |
| `setup-dashboard.ps1` | منطق اصلی: پارامترها (`-PaperclipUrl`, `-CompanyId`, `-DashboardHost`, `-DashboardPort`, `-StartupTimeout` پیش‌فرض ۱۸۰، `-NoBrowser`, `-PythonExe`, `-PythonVersion`, `-ExistingOnly`, `-DiagnosePostgres`, `-ConfigPath`)، به‌روزرسانی انتخابی `.env` (حفظ کامنت‌ها/کلیدها)، `Wait-PaperclipReady`، اجرای `dashboard/app.py` |
| `scripts/windows-python.ps1` | `Resolve-DashboardPython` — یافتن مستقیم جدیدترین Python 3 سازگار (PATH، رجیستری، مسیرهای متداول) بدون نیاز به PyManager/py.exe |
| `scripts/windows-paperclip.ps1` | `Wait-PaperclipReady` — بررسی آمادگی Paperclip، راه‌اندازی فقط در صورت نبود سرور برای URL پیش‌فرض، بررسی overrideهای امنیتی نصب محلی |
| `scripts/windows-postgres-check.ps1` | `Get-PaperclipDbCheck` — تشخیص فقط‌خواندنی مالکیت کلاستر PostgreSQL جاسازی‌شده (`DB-CHECK: ...`) |
| `scripts/postgres-directory-check.mjs` | پروب Node برای پرسیدن مسیر داده از سرور PostgreSQL محلی (فقط با `node.exe` و وابستگی نصب‌شدهٔ `postgres`) |

## پل قدیمی

| فایل | نقش |
|---|---|
| `bridge.sh` | پل Bash قدیمی (Bash/curl/jq/Herdr) برای اعضای قدیمی؛ worker ثبت‌شده نیست. متغیرها: `HERDR_TARGET`, `HERDR_MODE` (`agent` یا `pane` آزمایشی), `WAIT_MS` (۱۸۰۰۰۰۰), `QUIET_SEC` (۴۵), `DONE_STATUS` (`in_review`). |

## ادامهٔ مطالعه

- [[Setup-and-Run]] · [[Troubleshooting]] · [[Testing]] · [[File-Map]]
