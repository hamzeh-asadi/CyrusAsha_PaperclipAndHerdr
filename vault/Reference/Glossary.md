---
title: "Glossary — واژه‌نامه"
aliases:
  - واژه‌نامه
tags:
  - reference/glossary
updated: 2026-12-17
---

# 📖 Glossary — واژه‌نامه

| اصطلاح | معنی در این پروژه |
|---|---|
| **Team Desk / میز کار** | داشبورد محلی `dashboard/` روی `127.0.0.1:8000`؛ هماهنگ‌کننده، نه ذخیره‌ساز کار |
| **Paperclip** | `paperclipai@2026.1106.0` روی `http://localhost:3100` با PostgreSQL جاسازی‌شده؛ تنها مرجع شرکت/پروژه/عضو/تیکت/اجرا/بازبینی |
| **Herdr** | ابزار ترمینال چندپنجره‌ای؛ سرور (`session`)، پنجره، و ایجنت شناسایی‌شده (`agent list`) |
| **عضو دستی (`manual`)** | عضو Paperclip بدون اتصال اجرایی؛ تحویل با برگهٔ کار و اقدام انسانی |
| **عضو متصل (`agent`)** | عضو Paperclip متصل به یک هدف زندهٔ Herdr (`session` + `target` + `terminal`) |
| **هدف (target)** | ایجنت شناسایی‌شده در `herdr --session NAME agent list`؛ پنجرهٔ خالی یا شل ساده هدف نیست |
| **`backlog`** | وضعیت اولیهٔ تیکت‌های ساخته‌شده توسط طرح؛ هیچ اجرایی ندارد |
| **`todo` / `in_progress`** | وضعیت پس از آزادسازی: `todo` برای متصل (می‌تواند اجرا صف کند)، `in_progress` برای دستی |
| **`in_review`** | «آمادهٔ بازبینی انسانی»، نه `done`؛ تصمیم نهایی در Paperclip |
| **`request_confirmation` / `reviewInteractionId`** | پروتکل ثبت بازبینی انسانی در Paperclip (`human_only`، continuation `none`) |
| **`projectId`** | شناسهٔ پروژهٔ Paperclip؛ باید متعلق به شرکت فعلی باشد و در همان ساخت روی والد و فرزندان ثبت می‌شود |
| **`requestId` / idempotency** | کلیدهای تکرار طرح؛ تلاش دوباره همان تیکت‌ها را برمی‌گرداند |
| **`PAPERCLIP_DONE_<run>`** | نشانگر پایان کار در خروجی خود ایجنت وقتی Herdr `agent_prompt_stalled` می‌دهد |
| **`interactive_ready`** | پرچم آمادگی تعاملی ایجنت در Herdr؛ نبودنش در 0.9.5 = قابل تحویل، فقط `false` صریح مسدود می‌کند |
| **`providerStopped`** | تأیید آداپتور برای توقف موفق اجرا؛ بدون آن وضعیت نامشخص می‌ماند |
| **OpenClaw** | Gateway/مدل اختیاری؛ سه وضعیت جدا: دسترسی API، دسترسی مدل، اجرای آزمایشی تأییدشده |
| **DPAPI** | Data Protection API ویندوز (`CryptProtectData`، کاربر فعلی) برای رمزنگاری کلیدها در `state/secrets.dpapi` |
| **`state/`** | پوشهٔ محلی و ignore‌شدهٔ `dashboard/state/`: تنظیمات، نقشهٔ پوشه‌ها، انبار کلید و نسخهٔ بازگشت |
| **NDJSON** | جریان خط‌به‌خط JSON برای اسکن جریانی (`project`/`warning`/`done`) |
| **junction / reparse point** | پیوند دایرکتوری ویندوز؛ در اسکن و ثبت پوشه رد می‌شود |
| **نشانگر (marker)** | نام‌هایی که اسکن می‌بیند: `.git`, `package.json`, `pyproject.toml`, `*.sln`, `*.csproj`, `AGENTS.md` |
| **Stale / قدیمی** | برچسب دادهٔ قبلی هنگام خطای واکشی؛ جدول بی‌دلیل خالی نمی‌شود |
| **`cyrus-gold`** | پالت پیش‌فرض از ۱۲ پالت ظاهری |
| **`bridge.sh`** | پل Bash قدیمی و اختیاری؛ worker ثبت‌شدهٔ داشبورد نیست |
| **`test-tools/`** | ابزارهای پرتابل توسعه (Git-ignored): puppeteer-core، Chromium، Herdr شبیه‌سازی‌شده |
| **CAT / Context Mode** | قواعد کاری عامل‌های AI در `.agents/`؛ در این پروژه با برش/شمارش محدود اعمال شد |

## ادامهٔ مطالعه

- [[Home]] · [[Overview]] · [[File-Map]]
