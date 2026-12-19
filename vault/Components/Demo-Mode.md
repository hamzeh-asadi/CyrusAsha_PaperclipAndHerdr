---
title: "Demo Mode — دادهٔ ساختگی و فقط‌خواندنی"
aliases:
  - دمو
tags:
  - component/demo
updated: 2026-12-17
---

# 🧪 Demo Mode — دادهٔ ساختگی و فقط‌خواندنی

فایل `dashboard/demo/workspace.json` (حدود ۵.۶KB) یک مجموعهٔ دادهٔ **ساختگی** برای نمایش میز کار بدون اتصال به Paperclip/Herdr واقعی است.

## محتوای دمو

| بخش | مقدار نمونه |
|---|---|
| شرکت | `Atlas Studio · Demo (sample data)` (`demo-company`) |
| پروژه | `Atlas Studio Demo` (`demo-p1`) با مسیر `D:\Demo\Sample Workspace\Atlas Studio` |
| اعضا | `Antigravity` (متصل، `agy-studio`/`studio`)، `Freebuff` (دستی)، `Hermes-CEO` (verification failed)، `Studio QA` (pending_approval) |
| تیکت‌ها | `DEMO-1` (`in_review`) و زیرکارهای `DEMO-2..4` + `DEMO-5` (`blocked`) |
| اجراها | `demo-run-0001` (running)، `0002` (failed با مصرف معلوم)، `0003` (unknown/uncertain) |
| تنظیمات | گروه‌های `paths`، `paperclip`، `herdr`، `openclaw`، `execution` با مقادیر نمایشی |
| مستندات | دو سند نمونه (`README.md`, `AGENTS.md`) |

## قواعد

- `demo: true` و `warning`: «Synthetic demo data. Not connected to Paperclip, Herdr or any real company.»
- **هیچ چیزی نمی‌نویسد** و هرگز با دادهٔ شرکت واقعی ترکیب نمی‌شود.
- در UI با برچسب جدا نمایش داده می‌شود؛ از آن برای آزمون مرورگر (`tests/ui/desk.cjs`) و تولید تصاویر نمونهٔ `docs/screenshots/` استفاده می‌شود.

## ادامهٔ مطالعه

- [[Dashboard-Frontend]] · [[Testing]] · [[HTTP-API]]
