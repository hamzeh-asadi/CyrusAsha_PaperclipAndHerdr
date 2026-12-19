---
title: "Dashboard Backend — ماژول‌های پایتون"
aliases:
  - بک‌اند داشبورد
tags:
  - component/backend
updated: 2026-12-17
---

# 🐍 Dashboard Backend — ماژول‌های پایتون

همهٔ ماژول‌ها فقط از کتابخانهٔ استاندارد پایتون (۳.۱۰+) استفاده می‌کنند؛ `pip install` لازم نیست.

## `dashboard/app.py` (۱۲۴۸ خط)

سرور HTTP محلی (`ThreadingHTTPServer`-گونه روی `BaseHTTPRequestHandler`)، دارایی‌های ثابت با مسیرهای ثابت (gzip + ETag)، APIهای JSON و پروب آمادگی Paperclip.

نقاط کلیدی:

| بخش | کار |
|---|---|
| `load_env_file` | خواندن `dashboard/.env` با `utf-8-sig`، نادیده‌گرفتن کامنت؛ اولویت بر محیط شل |
| `resolve_company` / `resolve_company_id` | انتخاب خودکار تنها شرکت، یا `PAPERCLIP_COMPANY_ID`؛ ابهام/نبود شرکت = تعارض (نه roster خالی ساختگی) |
| `paperclip_health_state` | `/health` مستقل از تعداد شرکت‌ها و ایجنت‌ها |
| `list_herdr_agents` | کش فهرست ایجنت‌های Herdr با `HERDR_CACHE_TTL` (پیش‌فرض ۱۰ ثانیه) |
| `collect_herdr_discovery` / `herdr_discovery` / `reset_discovery_cache` | گردآوری فقط‌خواندنی نشست‌ها و اهداف هر نشست در حال اجرا؛ کش با TTL + قفل single-flight؛ پاک‌کردن کش پس از ثبت/مهاجرت/تنظیمات |
| `handle_discovery` | مسیر `GET /api/herdr/discovery`؛ تطبیق با roster از طریق `agent_discovery.overview`؛ خطای هر نشست جدا گزارش می‌شود؛ Paperclip آفلاین مانع فهرست اهداف نمی‌شود |
| `output_target` / `mapped_output` | نگاشت قدیمی خروجی با `HERDR_AGENT_MAP`؛ پرچم `legacyBridge` برای اعضای فقط‌نگاشت‌شده |
| `send_asset` | سرو دارایی ثابت با CSP سخت‌گیرانه، gzip برای متن‌ها، ETag مخصوص هر نمایش و پاسخ ۳۰۴ |
| `safe_run_summary` | فقط فیلدهای امن هویت/وضعیت/مصرف اجراها |
| `DashboardHandler` | مسیریابی GET/POST، ACL محلی، same-origin، whitelist فیلد، سقف بدنه ۱۲۸KiB |
| `pick_local_folder` | دیالوگ بومی انتخاب پوشه در ویندوز |
| `sync_runtime_from_settings` | اعمال تنظیمات ذخیره‌شده روی متغیرهای runtime |
| `main` | بررسی loopback بودن `DASHBOARD_HOST` و رد میزبان غیرمحلی در شروع |

## `dashboard/team_desk.py` (۴۴۳ خط)

عملیات محدود به شرکت با کلاینت تزریق‌شده (`api`):

- `roster`, `connection`, `eligible`, `agent_summary` — خلاصهٔ امن اعضا و وضعیت اتصال.
- `worker_config` / `_require_live_target` — ساخت یکجای پیکربندی worker داشبورد (فرمان/آرگومان/محیط سمت سرور) و اعتبارسنجی دوبارهٔ هدف زنده؛ مشترک بین ثبت و مهاجرت.
- `enroll` — ثبت عضو `manual` یا `agent` از مسیر عادی `agent-hires`؛ اعتبارسنجی دوبارهٔ هدف در برابر کشف زنده؛ بدون تأیید خودکار؛ خروجی `agent, existing, needsApproval`.
- `migrate_legacy` — تبدیل یک عضو قدیمی `HERDR_AGENT_MAP` به worker متصل: عضو نباید اتصال ذخیره‌شده داشته باشد، نگاشت قدیمی باید هنوز به همان هدف اشاره کند، هدف دوباره زنده اعتبارسنجی می‌شود؛ فقط `adapterConfig`/`runtimeConfig`/`metadata.herdrDesk` همان عضو PATCH می‌شود و `.env` دست‌نخورده می‌ماند.
- `save_plan` — اعتبارسنجی همهٔ ردیف‌ها، پروژه و شرکت قبل از اولین POST؛ ساخت والد + زیرکارها در `backlog` با `parentId`/`projectId`؛ idempotency هر ردیف؛ در خطای جزئی تعداد تأییدشده‌ها را گزارش می‌دهد.
- `title_marker` / `plan_title` — رد عنوان‌های ناخوانا (`???` یا `�`) برای عنوان‌های **جدید**.
- `require_ready_target` / `advance` — آزادسازی (`release`) یا بازبینی دستی (`review`)؛ بررسی مجدد شرکت، مسئول و وضعیت؛ بررسی هدف Herdr برای عضو متصل.

## `dashboard/agent_discovery.py` (۲۵۸ خط)

منطق خالص و بدون I/O برای کشف فقط‌خواندنی:

- `normalize_key` / `name_candidates` — نرمال‌سازی نام و حذف پسوند نقش (`worker`, `coder`, `agent`, `bot`).
- `adapter_for_kind` / `fingerprint` — نگاشت نوع ایجنت Herdr به آداپتور Paperclip (`process` یا `hermes_local`) + `adapterKnown`، `detection` (`native`/`fallback`) و `markerFallback`؛ نوع ناشناخته با `process` و پرچم ناشناخته ثبت می‌شود.
- `readiness` — هم‌ارز `herdr_worker.prompt_ready`: `blocked`، `idle/done` → `ready` (یا `onboarding` فقط اگر `interactive_ready is False`)، `running/busy/working` → `busy`، بقیه `unknown`.
- `identity` / `enrich_targets` — هویت پایدار `session:terminal` (یا `session:target`) و افزودن آمادگی/آداپتور/تشخیص به هر ردیف.
- `legacy_preview` — پیش‌نمایش `HERDR_AGENT_MAP` با وضعیت‌های `ready`, `matched`, `missing`, `ambiguous`, `no_member` و جزئیات هدف برای مهاجرت.
- `overview` — تطبیق roster با اهداف زنده: `bindings` (`ok`, `missing`, `session_stopped`, `session_unknown`, `ambiguous`)، `unbound`، `legacy` و `counts`؛ اتصال بدون نشست هرگز هدف مبهم را خودکار نمی‌پذیرد.
- `stalled_cause` — علت محتمل `agent_prompt_stalled`: `blocked`, `onboarding`, `target_missing`, `unknown_kind`, `marker_missing`, `unknown`.

## `dashboard/project_scan.py` (۵۰۸ خط)

- `validate_directory` — بررسی ریشه (وجود، دایرکتوری، رد link/junction/reparse).
- `scan_stream` / `scan` — پیمایش `os.scandir` ورودی‌به‌ورودی؛ سقف‌ها: `MAX_DEPTH=4`، `MAX_DIRS=2000`، `MAX_RESULTS=100`، `MAX_WARNINGS=50`؛ بررسی لغو بین ورودی‌ها؛ فقط نام نشانگرها.
- `_is_reparse_point` / `_is_link_path` / `_entry_is_link` — تشخیص junction/symlink در ویندوز؛ برای Python 3.10/3.11 از `st_file_attributes` + `FILE_ATTRIBUTE_REPARSE_POINT` استفاده می‌کند چون `os.path.isjunction` از ۳.۱۲ است.
- `load_registry` / `_save_registry` / `public_record` — رجیستری `state/projects.json`؛ رجیستری خراب گزارش می‌شود و هرگز بازنویسی نمی‌شود.
- `register_project` / `relocate_project` — اتصال پوشه به پروژهٔ Paperclip یا ساخت پروژهٔ جدید؛ اصلاح مسیر با حفظ پروژه/کارها.

## `dashboard/settings_store.py` (۷۸۳ خط)

- `effective` / `public_snapshot` / `update_settings` — تنظیمات غیرراز در گروه‌های `paths`، `paperclip`، `herdr`، `openclaw`، `execution`.
- `_dpapi_call` / `_encode_store` / `_decode_store` — رمزنگاری با `CryptProtectData` (کاربر فعلی ویندوز)؛ قالب فایل با پیشوند `DPAPI1`؛ فالبک غیرویندوزی فقط مجوز کاربر.
- `migrate_legacy_secrets` — انتقال خطوط متنی `.env` به انبار و حذف آن‌ها از `.env`.
- `revert_settings` — بازگشت از `settings.bak.json` + `secrets.bak.dpapi`.
- `record_recent_path` — تاریخچهٔ کوتاه مسیرها.
- `test_openclaw(run_test)` — سه وضعیت جدا: `apiReachable`، `modelAccess`، `testRun`؛ آزمون تأییدشده یک درخواست حداقلی chat completion می‌فرستد.
- `secrets_backend_name` — نام بک‌اند (`dpapi` یا فالبک).

## `dashboard/paperclip_client.py` (۱۴۵ خط)

- `request_json` — کلاینت JSON بدون وضعیت؛ کلید را فراخواننده می‌دهد؛ بدون bearer روی `/health`؛ بدون redirect (`_NoRedirect`)؛ بدون پراکسی سیستمی برای loopback.
- `is_loopback` — بررسی loopback.
- `request_human_review` — پروتکل مشترک درخواست `request_confirmation` برای `human_only` با continuation `none`.

## `dashboard/desk_text.py` (۷۳ خط)

کاتالوگ پیام دوزبانه و رندر پارامترها؛ خطاهای متعلق به داشبورد می‌توانند `i18n: {key, vars}` داشته باشند تا پس از تغییر زبان دوباره رندر شوند.

## `dashboard/herdr_worker.py` (۳۹۹ خط)

worker adapter نوع `process` — جزئیات در [[Worker-and-Herdr]].

## ادامهٔ مطالعه

- [[HTTP-API]] · [[Worker-and-Herdr]] · [[Dashboard-Frontend]] · [[dashboard/SERVER_ARCHITECTURE|قرارداد معماری]]
