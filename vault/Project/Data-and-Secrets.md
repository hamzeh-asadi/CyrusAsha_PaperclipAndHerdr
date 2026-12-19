---
title: "Data and Secrets — دادهٔ محلی، کلیدها و بازگشت"
aliases:
  - داده‌های محلی
  - DPAPI
tags:
  - project/security
updated: 2026-12-17
---

# 🔐 Data and Secrets — دادهٔ محلی، کلیدها و بازگشت

## جدول داده‌ها

| داده | محل | در Git؟ |
|---|---|---|
| تنظیمات غیرحساس (مسیرها، آدرس‌ها، مدل، سیاست اجرا) | `dashboard/state/settings.json` | ❌ (`dashboard/.gitignore` → `state/`) |
| نقشهٔ پوشه ↔ پروژهٔ Paperclip | `dashboard/state/projects.json` | ❌ |
| کلیدهای API (Paperclip، OpenClaw) | `dashboard/state/secrets.dpapi` — **DPAPI ویندوز** برای کاربر فعلی | ❌ |
| نسخهٔ قبلی برای بازگشت | `dashboard/state/settings.bak.json` + `dashboard/state/secrets.bak.dpapi` | ❌ |
| `.env` محلی | `dashboard/.env` | ❌ |
| دادهٔ نمایشی | `dashboard/demo/workspace.json` | ✅ (ثابت) |

## قواعد کلیدها

- کلیدها هرگز در JSON تنظیمات، فایل پروژه‌ها، پاسخ API، UI، عیب‌یابی یا خروجی نمی‌آیند؛ UI فقط «ذخیره شده / ذخیره نشده» را نشان می‌دهد.
- در شروع، خطوط متنی قدیمی `PAPERCLIP_API_KEY` / `OPENCLAW_API_KEY` در `dashboard/.env` با DPAPI رمز و به انبار منتقل و از `.env` حذف می‌شوند (کامنت‌ها و بقیهٔ تنظیمات می‌مانند). پشتیبان متنی قدیمی `state/.secrets.bak` پاک می‌شود.
- **بازگشت (Revert)** فقط نسخهٔ رمزنگاری‌شدهٔ قبلی را برمی‌گرداند و هیچ کپی متنی نمی‌سازد.
- در سیستم‌های بدون Windows DPAPI: فقط مجوز کاربر روی فایل، **بدون رمزنگاری**.
- `settings.json` بر `.env` اولویت دارد؛ `.env` بر متغیرهای محیط شل. فایل `.env` با `utf-8-sig` خوانده می‌شود و خطوط کامنت نادیده گرفته می‌شوند.

## ترتیب اولویت تنظیمات

```mermaid
flowchart LR
  A["تنظیمات ذخیره‌شده در UI<br/>state/settings.json"] -->|"بالاترین اولویت"| E["مقدار مؤثر"]
  B["dashboard/.env"] --> E
  C["متغیرهای محیط شل"] --> E
  D["پیش‌فرض‌های کد"] --> E
```

## بازگشت (Rollback)

1. **قبل از به‌روزرسانی:** از کد `dashboard/` و کل `dashboard/state/` (شامل `secrets.dpapi`، `secrets.bak.dpapi`، `settings.json`، `settings.bak.json`، `projects.json`) و در صورت وجود `dashboard/.env` نسخه بگیرید.
2. **کد:** از commit/tag قبلی یا پشتیبان برگردانید (`git restore --source=<old-commit> -- dashboard/`). ماژول‌های جدید (`project_scan.py`، `settings_store.py`، `theme-init.js`، `demo/`) می‌توانند بمانند.
3. **تنظیمات:** در UI «بازگشت تنظیمات» را بزنید یا `state/settings.json` را حذف کنید (فقط تنظیمات؛ Paperclip/پوشه‌ها/کارها دست‌نخورده).
4. **کلیدها هنگام بازگشت به نسخهٔ متنی قدیمی:** کد قدیمی کلید را از `dashboard/.env` می‌خواند؛ کلیدها را دوباره وارد کنید یا `state/secrets*.dpapi` را کنار بگذارید.
5. **نقشهٔ پوشه‌ها:** حذف `state/projects.json` فقط نقشهٔ محلی مسیرها را پاک می‌کند؛ پروژه‌ها و پوشه‌های واقعی تغییر نکرده‌اند.
6. داشبورد را دوباره اجرا کنید؛ نسخهٔ قدیمی به مهاجرت داده نیاز ندارد.

## ادامهٔ مطالعه

- [[Security]] · [[Setup-and-Run]] · [[Dashboard-Backend]] · [[docs/DESK_REDESIGN.fa|بازگشت و امنیت در راهنمای فارسی]]
