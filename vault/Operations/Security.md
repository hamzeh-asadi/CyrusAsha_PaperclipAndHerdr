---
title: "Security — مدل امنیتی و تهدیدها"
aliases:
  - امنیت
tags:
  - operations/security
updated: 2026-12-17
---

# 🔒 Security — مدل امنیتی، تهدیدها و انتشار

## خلاصهٔ مدل امنیتی (نسخهٔ ۱.۱.۰)

- **تک‌کاربره و فقط loopback**؛ بدون ورود، نقش، آزمون مجوز یا سخت‌سازی شبکه. برای شبکهٔ عمومی/چندکاربره آماده نیست.
- سرور با `DASHBOARD_HOST` غیر-loopback (مثل `0.0.0.0`) **بالا نمی‌آید**؛ مسیرهای محلی علاوه بر bind، بافت اپراتور محلی را بررسی می‌کنند. reverse proxy جلوی آن نگذارید؛ هدرهای forwarded امتیازی نمی‌دهند.
- همهٔ POSTها: peer/Host از loopback + same-origin + whitelist فیلد + سقف ۱۲۸KiB.
- رازها: DPAPI ویندوز (`CryptProtectData`، کاربر فعلی) در `state/secrets.dpapi`؛ مهاجرت خودکار از `.env` و حذف خط متنی؛ بازگشت فقط رمزنگاری‌شده. بدون DPAPI: فقط مجوز کاربر، بدون رمزنگاری.
- **بدون راز در Git:** `.env`، `state/`، `test-tools/`، لاگ‌ها، دیتابیس‌ها و کش‌ها ignore شده‌اند.
- اسکن پوشه فقط **نام** فایل/پوشه را می‌خواند؛ junction/symlink/reparse رد می‌شوند.
- خطاهای پیش‌بینی‌نشدهٔ API پیام عمومی محلی می‌دهند؛ متن استثنا افشا نمی‌شود.
- کارگرها با اعتبارنامهٔ اجرای خود کار می‌کنند؛ فرزند Herdr هیچ `PAPERCLIP_*` نمی‌گیرد؛ اعضای دستی هرگز ورودی خودکار نمی‌گیرند.
- بازبینی انسانی از متن ترمینال استنباط نمی‌شود؛ هیچ `done` خودکار یا تأیید خودکار وجود ندارد.

## وابستگی‌ها و audit

`paperclipai@2026.1106.0` در lockfile پین است. overrideهای سازگار برای بستن advisories:

| override | نسخه | نقش |
|---|---|---|
| `@paperclipai/server@2026.1106.0` | `better-auth` 1.7.7، `ws` 8.23.3، `zod` 4.6.7 | وابستگی‌های وصله‌شدهٔ سرور |
| `@microsoft/signalr` | `ws` 8.23.3 | WebSocket وصله‌شده |
| `@vercel/oidc@3.8.9` | `@vercel/cli-config` 0.3.6 | وابستگی وصله‌شده |
| `cross-spawn` | 7.1.2 | وصله |
| `dompurify` | 3.5.1 | وصله |
| `ws` | 8.23.3 | وصله |
| `zod` | 4.6.7 | وصله |
| `uuid` | 11.1.1 | وابستگی transitive مورد استفادهٔ `svix` (فقط `v4` سازگار است) |

نتیجهٔ audit در ۱۷ دسامبر ۲۰۲۶: **۰ critical / ۰ high / ۰ moderate / ۰ low**. `npm audit fix --force` نزنید؛ فایل‌های `node_modules` را دستی ویرایش نکنید.

## STRIDE — خلاصه

| تهدید | نمونه | کاهش‌دهنده |
|---|---|---|
| Spoofing | POST بین‌سایتی به داشبورد محلی / DNS rebinding | peer/Host loopback + same-origin؛ رد میزبان غیرمحلی؛ بدون login مرز = loopback |
| Tampering | پوشهٔ junction/symlink؛ رجیستری خراب | رد link/reparse (با فالبک ۳.۱۰/۳.۱۱)؛ اعتبارسنجی تنظیمات؛ بازنویسی نکردن رجیستری خراب |
| Repudiation | معلوم نبودن آزادسازی/بازبینی | انتقال وضعیت با نسخهٔ Paperclip + `request_confirmation` انسانی؛ ثبت در Paperclip |
| Information disclosure | نشت کلید در پاسخ/لاگ/`.env`/Git | DPAPI، مهاجرت، حذف از پاسخ‌ها، خطای عمومی، اسکن نام‌محور، loopback |
| Denial of service | پوشهٔ عظیم؛ اجرای طولانی | سقف اسکن + NDJSON + لغو هر ورودی؛ توقف refresh پنهان؛ سقف ۳۰ دقیقه‌ای پرامپت |
| Elevation of privilege | انتخاب command/env/keystroke توسط مرورگر؛ نشت کلید برد به فرزند | hire عادی Paperclip؛ تولید سمت سرور command/args/cwd؛ اعتبارنامهٔ اجرا؛ بدون `PAPERCLIP_*` در Herdr |

## کارهای باز پیش از استفادهٔ شبکه‌ای

احراز هویت، مجوز/نقش، سخت‌سازی CSRF/origin فراتر از loopback، audit log، TLS/راهنمای reverse proxy، rate limit و بازبینی مدل تهدید برای استقرار مشترک — هیچ‌کدام در ۱.۱.۰ ادعا نمی‌شوند.

## ادامهٔ مطالعه

- [[SECURITY]] · [[THREAT-MODEL|مدل تهدید کامل]] · [[SECURITY-CHECKLIST|چک‌لیست پیش از انتشار]] · [[Data-and-Secrets]]
