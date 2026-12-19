---
title: "Worker and Herdr — تحویل کار به ایجنت متصل"
aliases:
  - worker
  - Herdr
tags:
  - component/worker
updated: 2026-12-17
---

# 🤖 Worker and Herdr — تحویل کار به ایجنت متصل

`dashboard/herdr_worker.py` (۳۹۹ خط) نقطهٔ ورود adapter ثابت **`process`** Paperclip است. **هیچ پیکربندی داشبوردی import نمی‌کند** و وابستگی شخص ثالث ندارد. worker با اعتبارنامهٔ اجرای خودش کار می‌کند، نه با `dashboard/.env`.

## وظیفهٔ worker

1. تیکت آمادهٔ تخصیص‌یافته به خودش را برمی‌دارد (`select_work`) و هویت/محدودهٔ اجرا و مالکیت تیکت را بررسی می‌کند.
2. ایجنت متصل و آماده را در هدف انتخاب‌شده پیدا می‌کند (`bound_agent`، `live_targets`، `prompt_ready`).
3. یک پرامپت را با `agent prompt --wait` (سقف ۳۰ دقیقه) به همان ایجنت idle و آماده می‌فرستد. هرگز تیکت قدیمی in-progress را دوباره claim نمی‌کند، به پنجرهٔ خالی نمی‌فرستد و ارسال مبهم CLI را دوباره تلاش نمی‌کند.
4. اگر Herdr پاسخ `agent_prompt_stalled` داد (چون قاعدهٔ تشخیص با UI آن ایجنت تطبیق نداشت و Herdr از fallback وضعیت `idle` گزارش می‌دهد)، worker همان یک پرامپت تحویل‌شده را نگه می‌دارد و منتظر نشانگر `PAPERCLIP_DONE_<run>` در خروجی اخیر خود ایجنت می‌ماند (`wait_for_marker`, `marker_code`, `with_marker`). پنجرهٔ مسدود همچنان مسدود گزارش می‌شود و نبود نشانگر تیکت را باز می‌گذارد.
5. بازگشت موفق باید روی **همان ترمینال** وضعیت idle/done باشد. هدف بدون نام به شناسهٔ ترمینال پین می‌شود.
6. پس از بازگشت تأییدشده (یا اقدام بازبینی دستی اپراتور)، `request_confirmation` در انتظار برای `human_only` با continuation `none` می‌سازد و سپس با همان `reviewInteractionId` تیکت را `in_review` می‌کند. **هیچ `done` خودکار و هیچ ارسال خروجی خام ترمینال به تیکت وجود ندارد.**

## تعامل با Herdr

| کار | دستور / تابع |
|---|---|
| یافتن فایل اجرایی | `herdr_binary` — `HERDR_DESK_EXE` یا PATH یا مسیر سازگاری ویندوز |
| فهرست سرورها | `live_sessions` → `herdr session list --json` |
| فهرست ایجنت‌های شناسایی‌شده | `live_targets(session)` → `herdr --session NAME agent list` (بدون `--json`) |
| بررسی آمادگی | `prompt_ready(info)` — نبودن `interactive_ready` در Herdr 0.9.5 قابل تحویل است؛ فقط `false` صریح مسدود می‌کند |
| ارسال پرامپت | `agent prompt --wait` روی ایجنت idle/آماده |
| خطاهای CLI | `_cli_failure`, `_cli_error_code` — پیام‌های قابل‌فهم مثل نام‌بردن تأیید در انتظار Herdr |

- `safe_session` / `safe_target` ورودی‌ها را اعتبارسنجی می‌کنند؛ بایندینگ جدید `--session` صریح و اعتبارسنجی‌شده را به list/get/read/prompt می‌دهد (شامل `default`).
- workerهای قدیمی بدون scope، رفتار مبتنی بر محیط قبلی خود را حفظ می‌کنند.
- تایمر خاموش است؛ بیدارباش فقط on-demand برای عضو متصل و حداکثر یک اجرای هم‌زمان برای عضو جدید.
- فرزند Herdr هیچ متغیر `PAPERCLIP_*` نمی‌گیرد.

## رفتار «دیالوگ در انتظار تأیید»

اگر پنجرهٔ Herdr روی دیالوگ اجازه/سؤال/اعتماد باشد، Herdr پنجره را `blocked` گزارش می‌کند و اجرای متصل با پیام «Agent did not finish on the same terminal» پایان می‌یابد. کاربر باید همان دیالوگ را در پنجرهٔ Herdr پاسخ دهد (تأیید یا رد) و کار را دوباره آزاد کند. پرامپت دوم فرستاده نمی‌شود و داشبورد هرگز تیکت را بازبینی‌شده یا تمام‌شده علامت نمی‌زند.

## تفاوت با `bridge.sh`

`bridge.sh` پل قدیمی Bash (curl/jq/Herdr) برای اعضای قدیمی است، **worker ثبت‌شدهٔ داشبورد نیست** و می‌تواند خروجی ترمینال را در کامنت تیکت بگذارد. دو worker/پل را هرگز به یک ترمینال تعاملی ندهید.

## ادامهٔ مطالعه

- [[Workflow]] · [[Dashboard-Backend]] · [[Troubleshooting]] · [[docs/SETUP.en|Setup guide — بخش Hermes/Herdr]]
