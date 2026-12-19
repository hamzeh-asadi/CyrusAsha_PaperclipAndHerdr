---
title: "Architecture — معماری کلان"
aliases:
  - معماری
tags:
  - project/architecture
updated: 2026-12-17
---

# 🏗️ Architecture — معماری کلان

## نمای سه‌لایه

```mermaid
flowchart LR
  subgraph Browser["مرورگر — بدون framework/build"]
    UI["index.html + desk.js + desk.css<br/>i18n.js + theme-init.js + strings.json"]
  end
  subgraph Desk["Team Desk — Python stdlib — 127.0.0.1:8000"]
    API["app.py — HTTP server / APIها"]
    TD["team_desk.py — عملیات شرکت"]
    PS["project_scan.py — اسکن و رجیستری"]
    SS["settings_store.py — تنظیمات/DPAPI"]
    PC["paperclip_client.py — کلاینت JSON"]
    TX["desk_text.py — کاتالوگ پیام"]
  end
  subgraph Local["Paperclip — localhost:3100"]
    PCS["paperclipai@2026.1106.0<br/>+ PostgreSQL embedded"]
    WK["herdr_worker.py — process adapter"]
  end
  subgraph External["Herdr + ایجنت"]
    HD["herdr.exe — session / agent list / prompt"]
    AG["ترمینال ایجنت (مثلاً agy)"]
  end
  UI -->|same-origin JSON| API
  API --> TD & PS & SS
  TD --> PC
  PS --> PC
  PC --> PCS
  PCS -->|run checkout| WK
  WK -->|"agent prompt --wait"| HD
  HD --> AG
  SS -.->|"OpenClaw test"| OC["OpenClaw / Gateway (اختیاری)"]
```

## مسئولیت مؤلفه‌ها

| مؤلفه | فایل‌ها | مسئولیت |
|---|---|---|
| سرور محلی | `dashboard/app.py` (۱۱۱۶ خط) | سرور HTTP استاندارد، دارایی‌های ثابت، APIهای JSON، بررسی آمادگی Paperclip، انتخاب شرکت، ACL محلی |
| منطق شرکت | `dashboard/team_desk.py` | roster، ثبت عضو (hire)، طرح و اعتبارسنجی، بررسی پروژه، آزادسازی/بازبینی |
| اسکن و پوشه‌ها | `dashboard/project_scan.py` (۵۰۸ خط) | اسکن محدود فقط‌خواندنی (جریانی NDJSON)، رد junction/symlink، رجیستری `state/projects.json`، ثبت و اصلاح مسیر |
| تنظیمات و رازها | `dashboard/settings_store.py` (۷۸۳ خط) | `state/settings.json`، انبار DPAPI، بازگشت رمزنگاری‌شده، مسیرهای اخیر، آزمون سه‌حالتهٔ OpenClaw |
| کلاینت Paperclip | `dashboard/paperclip_client.py` | انتقال JSON بدون وضعیت، محافظت loopback، بدون redirect، پروتکل `request_human_review` |
| worker تحویل | `dashboard/herdr_worker.py` (۳۹۹ خط) | adapter ثابت `process`؛ تحویل یک تیکت آماده به ایجنت متصل Herdr و درخواست بازبینی |
| متن دوزبانه | `dashboard/desk_text.py` + `strings.json` + `i18n.js` | کاتالوگ مشترک پیام، قالب‌بندی پارامتر، جهت/زبان سند، خطاهای ساختاریافته |
| رابط کاربری | `dashboard/index.html`، `desk.js` (۲۵۳۷)، `desk.css` (۱۹۲۹)، `theme-init.js` | پنج نما، ۱۲ پالت، RTL/LTR، واکشی وابسته به صفحه |
| دمو | `dashboard/demo/workspace.json` | دادهٔ ساختگی ثابت و فقط‌خواندنی |
| CLI اختیاری | `scripts/paperclip_pm.py` | `status`, `plan`, `assign`, `release`, `sheet`, `review`, `comment`, `wake` |
| راه‌انداز ویندوز | `setup-dashboard.cmd/.ps1`، `scripts/windows-*.ps1`، `scripts/postgres-directory-check.mjs` | یافتن Python، آمادگی Paperclip، تشخیص PostgreSQL، اجرای داشبورد |
| پل قدیمی | `bridge.sh` | پل Bash برای اعضای قدیمی (worker ثبت‌شده نیست) |

## اصول طراحی

1. **Paperclip تنها منبع حقیقت است** — داشبورد دیتابیس، زمان‌بند یا رابط دوم ندارد؛ فقط تنظیمات محلی، انبار کلید و نقشهٔ پوشه‌ها را نگه می‌دارد.
2. **برنامه‌ریزی جدا از اجراست** — ثبت طرح فقط `backlog` می‌سازد و هیچ پرامپتی نمی‌فرستد؛ فقط آزادسازی صریح می‌تواند اجرا شروع کند.
3. **بدون وابستگی سنگین** — پایتون فقط stdlib؛ مرورگر بدون bundler/CDN؛ فونت Vazirmatn (OFL) و تصاویر به‌صورت محلی.
4. **اعتمادمحور و محلی** — همهٔ مسیرهای تغییردهنده loopback + same-origin + whitelist فیلد + سقف بدنهٔ ۱۲۸KiB.
5. **شکست صادقانه** — دادهٔ قبلی با برچسب «قدیمی» می‌ماند؛ OpenClaw سه وضعیت جدا دارد؛ اجرای نامشخص دکمهٔ «بررسی وضعیت» دارد نه اجرای مجدد.

## ادامهٔ مطالعه

- [[Dashboard-Backend]] · [[Dashboard-Frontend]] · [[HTTP-API]] · [[Worker-and-Herdr]] · [[Data-and-Secrets]]
- [[Project-Canvas.canvas|Canvas معماری]] · [[dashboard/SERVER_ARCHITECTURE|قرارداد رسمی سرور]]
