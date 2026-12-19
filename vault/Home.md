---
title: "Home — نقشهٔ دانش پروژه"
aliases:
  - نقشهٔ پروژه
  - MOC
tags:
  - moc
  - project/cyrusasha
updated: 2026-12-17
---

# 🏠 Cyrus Asha Tech Team Desk — نقشهٔ دانش

> [!abstract] در یک نگاه
> **Cyrus Asha Technology** (کوتاه: **Cyrus Asha Tech**) · مخزن `CyrusAsha_PaperclipAndHerdr`
> **نسخه:** `1.2.0` · **مجوز:** MIT · **وضعیت:** ابزار محلی تک‌کاربره روی `127.0.0.1` (بدون ورود، نه آمادهٔ شبکه)

میز کار تیمی محلی که هدف را به زیرکار تقسیم می‌کند و هر زیرکار را به یک مالک می‌سپارد: **Paperclip** شرکت/پروژه/ایجنت/تیکت/بازبینی را نگه می‌دارد، **Herdr** ترمینال ایجنت را فراهم می‌کند و **این داشبورد** فقط هماهنگ‌کننده است.

## 🚀 مسیر پیشنهادی مطالعه

1. [[Overview|این پروژه چیست و چه نمی‌کند]] — مرزها، برند، نسخه
2. [[2026-12-17-v1.2.0|چه چیزی در v1.2.0 اضافه شد]] — کشف زندهٔ Herdr، مهاجرت قدیمی، ویزارد، کارایی
3. [[2026-12-17-v1.1.0|چه چیزی در v1.1.0 عوض شد]] — بازنویسی کامل UI/UX و بک‌اند
4. [[Architecture|معماری کلان]] — مؤلفه‌ها و جریان داده
5. [[File-Map|نقشهٔ کامل فایل‌ها]] — هر پوشه و فایل چه کاری می‌کند

## 🧭 پروژه

- [[Overview]] — تعریف، دامنه، بایدها و نبایدها
- [[Architecture]] — سه لایه (مرورگر، داشبورد، Paperclip/Herdr) و نمودار
- [[Workflow]] — پروژه ← عضو ← طرح ← ارسال ← بازبینی انسانی
- [[Data-and-Secrets]] — `dashboard/state/`، DPAPI، مهاجرت و بازگشت

## 🧩 کامپوننت‌ها

- [[Dashboard-Backend]] — `app.py`، `team_desk.py`، `agent_discovery.py`، `project_scan.py`، `settings_store.py`، `paperclip_client.py`، `desk_text.py`
- [[Dashboard-Frontend]] — پنج نما، ۱۲ پالت، RTL/LTR، واکشی وابسته به صفحه
- [[HTTP-API]] — قرارداد کامل مسیرهای محلی
- [[Worker-and-Herdr]] — `herdr_worker.py`، تحویل به ایجنت متصل، نشانگر `PAPERCLIP_DONE_<run>`
- [[Demo-Mode]] — دادهٔ ساختگی و فقط‌خواندنی
- [[CLI-and-Scripts]] — `paperclip_pm.py`، راه‌اندازهای ویندوز، تشخیص PostgreSQL، پل قدیمی `bridge.sh`

## 🛠️ عملیات

- [[Setup-and-Run]] — پیش‌نیازها، نصب، اجرا، متغیرهای `.env`
- [[Testing]] — ۱۰۱ آزمون داشبورد + ۳ آزمون CLI، بنچمارک آفلاین، آزمون مرورگر، CI
- [[Troubleshooting]] — نشانه ← اقدام (Paperclip، Herdr، Hermes، عنوان ناخوانا)
- [[Security]] — مدل امنیتی، مدل تهدید، چک‌لیست انتشار

## 📚 مرجع

- [[File-Map]] — درخت کامل مخزن با مسئولیت هر فایل
- [[Glossary]] — واژه‌نامه (Paperclip، Herdr، `backlog`، `in_review`، DPAPI، NDJSON، OpenClaw…)
- [[Project-Canvas.canvas|Canvas معماری]] — نمودار قابل‌ویرایش Obsidian Canvas
- [[2026-12-17-v1.1.0|گزارش تغییرات v1.1.0]] · [[2026-12-17-v1.2.0|گزارش تغییرات v1.2.0]]

## 📄 مستندات رسمی مخزن (خارج از `vault/`)

- [README اصلی](../README.md) · [راهنمای داشبورد](../dashboard/README.md) · [اعتبار تصاویر](../assets/README.md)
- [[docs/SETUP.fa|راهنمای کامل نصب (فارسی)]] · [[docs/SETUP.en|Setup guide (English)]]
- [[docs/DESK_REDESIGN.fa|راهنمای میز کار (فارسی)]] · [[docs/DESK_REDESIGN.en|Workflow guide (English)]]
- [[dashboard/SERVER_ARCHITECTURE|قرارداد API]] · [[dashboard/CONSTRUCTION|یادداشت آزمون و ساخت]] · [[PROJECT_STATUS|وضعیت پروژه]]
- [[SECURITY]] · [[THREAT-MODEL|مدل تهدید]] · [[SECURITY-CHECKLIST|چک‌لیست امنیتی]] · [[CHANGELOG|تغییرات]] · [[CONTRIBUTING|مشارکت]]

## 🗺️ نحوهٔ استفاده در Obsidian

- **ریشهٔ مخزن را به‌عنوان Vault باز کنید** (`Open folder as vault`). تنظیمات در `.obsidian/` است و `node_modules/`، `test-tools/`، `.agents/`، `state/` و `__pycache__/` از نمای Vault کنار گذاشته شده‌اند.
- **نقطهٔ شروع:** همین یادداشت (`vault/Home.md`). یادداشت‌های دست‌ساز فقط داخل `vault/` هستند؛ بقیهٔ فایل‌های `.md` مخزن (README، docs، dashboard) هم به‌طور خودکار در گراف دیده می‌شوند.
- **لینک‌ها:** بین یادداشت‌های `vault/` از ویکی‌لینک استفاده شده و به مستندات مخزن با لینک نسبی Markdown ارجاع داده شده تا در GitHub هم کار کند.
- **قاعدهٔ به‌روزرسانی:** هر تغییر رفتاری/ساختاری در کد را در [[File-Map]]، [[HTTP-API]] یا [[2026-12-17-v1.2.0|گزارش تغییرات]] هم ثبت کنید تا Vault از کد عقب نماند.
- راهنمای خود پوشه: [[vault/README|vault/README]]
