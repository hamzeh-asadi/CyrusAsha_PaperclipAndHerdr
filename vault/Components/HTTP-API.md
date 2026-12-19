---
title: "HTTP API — قرارداد مسیرهای محلی"
aliases:
  - API داشبورد
tags:
  - component/api
updated: 2026-12-17
---

# 🔌 HTTP API — قرارداد مسیرهای داشبورد

همهٔ مسیرها نسبت به داشبورد (`http://127.0.0.1:8000`) هستند، نه Paperclip. `GET /health` آمادگی سرویس است، نه تعداد شرکت‌های قابل دسترس. دادهٔ شرکت هر بار تازه واکشی می‌شود؛ شرکت تنها به‌صورت خودکار استنباط می‌شود، وگرنه `PAPERCLIP_COMPANY_ID` لازم است. شناسهٔ ناشناخته/نبود شرکت/ابهام = تعارض، نه roster خالی ساختگی.

## GET

| مسیر | ورودی / خروجی |
|---|---|
| `/health` | `{status, paperclip, version, loopback_only}` از پروب عمومی upstream |
| `/api/agents` | `{company, agents, paperclip_online, localControl}`؛ وضعیت چرخهٔ حیات و در صورت وجود پرچم `verificationFailed`؛ بدون خطای خام/محیط adapter/راز |
| `/api/tickets` | فیلتر اختیاری `assigneeAgentId`, `status`؛ پیش‌فرض وضعیت‌های باز (شامل backlog، review، blocked)؛ `tickets` با شناسه، عنوان، توضیح، پروژه، والد، مسئول؛ `titleWarning` اختیاری |
| `/api/projects` | فقط محلی؛ ادغام رجیستری پوشه‌ها با پروژه‌های Paperclip؛ وضعیت `linked`/`missing`/`unverified` |
| `/api/runs` | اجراهای اخیر با فیلدهای امن هویت/وضعیت/مصرف؛ `available:false` وقتی برد در دسترس نیست |
| `/api/settings` | فقط محلی؛ گروه‌های غیرراز (`paths`, `paperclip`, `herdr`, `openclaw`, `execution`) + پرچم‌های `apiKeyConfigured` |
| `/api/diagnostics` | فقط محلی؛ حقایق امن آمادگی (loopback، نسخهٔ Python، دسترسی state، حضور پیکربندی ماسک‌شده) |
| `/api/herdr/sessions` | فقط محلی؛ `herdr session list --json` → `sessions` با `name, running, unreachable` |
| `/api/herdr/targets?session=NAME` | فقط محلی؛ رکوردهای `{target, kind, terminal, status, ...}` از `agent list` همان سرور |
| `/api/herdr/discovery?refresh=1` | فقط محلی؛ کشف فقط‌خواندنی: `targets` (با `identity`, `readiness`, `adapterType`, `adapterKnown`, `detection`, `markerFallback`)، `bindings`، `unbound`، `legacy`، `counts`، `errors` هر نشست، `discoveredAt`, `cached`, `paperclip_online`, `company`, `paperclipError`؛ کش با `HERDR_CACHE_TTL` + single-flight؛ `refresh=1` کش را دور می‌زند؛ بدون ثبت عضو یا ارسال پرامپت |
| `/api/agents/<id>/output?lines=&source=` | فقط محلی؛ بررسی عضویت شرکت، اتصال، منبع مجاز و ۱ تا ۲۰۰ خط |

## POST (فقط JSON object، حداکثر ۱۲۸ KiB، فیلدهای whitelist)

| مسیر | ورودی / خروجی |
|---|---|
| `/api/team/enroll` | `companyId, name, mode` (`manual`/`agent`) + بازتاب `session, target, terminal, kind` برای `agent`؛ اعتبارسنجی مجدد با کشف زنده؛ `agent, existing, needsApproval`؛ کش کشف پاک می‌شود |
| `/api/herdr/migrate-legacy` | `companyId, agentId, session, target, terminal, kind`؛ فقط پس از تأیید صریح: عضو نباید اتصال ذخیره‌شده داشته باشد، نگاشت قدیمی باید هنوز به همان هدف اشاره کند و هدف دوباره زنده اعتبارسنجی می‌شود؛ فقط worker و `herdrDesk` همان عضو PATCH می‌شود؛ `.env` تغییر نمی‌کند؛ خروجی `agent, migrated, previousLegacyTarget` |
| `/api/plans` | `companyId, requestId (UUID), projectId, parentId یا title جدید, steps[{title, description?, assigneeAgentId}]` → `parent, children` |
| `/api/work/advance` | `companyId, issueId, assigneeAgentId, action` (`release` یا `review` دستی) → `issue` |
| `/api/agents/<id>/check` | بررسی صریح آمادگی یک عضو؛ ثبت زمان، آمادگی و دلیل |
| `/api/agents/<id>/heartbeat/invoke` | بیدارباش صریح کاربر با بررسی شرکت و آمادگی؛ برای عضو دستی نیست |
| `/api/projects/discover` | `{root, scanId?, stream?}`؛ با `stream:true` رویدادهای NDJSON `project`/`warning`/`done`؛ هرگز محتوای فایل باز نمی‌شود |
| `/api/projects/discover/cancel` | `{scanId}`؛ رویداد لغو را برای بررسی بین ورودی‌ها فعال می‌کند |
| `/api/projects/pick-folder` | فقط محلی؛ دیالوگ بومی ویندوز؛ مسیر انتخابی یا نتیجهٔ unsupported/cancelled |
| `/api/projects/register` | `{companyId, path, name?, paperclipProjectId?, createNew?}`؛ اتصال پوشه به پروژهٔ منطبق/جدید |
| `/api/projects/relocate` | `{companyId, id, path}`؛ فقط مسیر محلی را عوض می‌کند |
| `/api/settings` | فقط محلی؛ گروه‌های جزئی؛ اعتبارسنجی URL/مسیر/سیاست اجرا؛ رمزنگاری کلیدها با DPAPI |
| `/api/settings/revert` | فقط محلی؛ بازگردانی نسخهٔ رمزنگاری‌شدهٔ قبلی |
| `/api/settings/test` | `{service, runTest?}`؛ آزمون Paperclip، Herdr یا OpenClaw (با `runTest:true` یک chat completion حداقلی) |

## قواعد امنیتی و خطا

- همهٔ POSTها نیازمند peer و Host از loopback و درخواست same-origin مرورگرند؛ هدرهای forwarded هیچ امتیازی نمی‌دهند.
- سرور با `DASHBOARD_HOST` غیر-loopback بالا نمی‌آید. اتصال فقط‌خواندنی روی شبکه هم احراز هویت نیست.
- مسیرهای فقط محلی (`/api/projects*`, `/api/settings*`, `/api/diagnostics`, `/api/herdr/*`, `/api/agents/<id>/output`, `/check`, `/heartbeat/invoke`) علاوه بر bind، بافت اپراتور محلی را بررسی می‌کنند.
- خطاها فیلد سادهٔ `error` را حفظ می‌کنند؛ خطاهای متعلق به داشبورد می‌توانند `i18n: {key, vars}` داشته باشند. خطاهای پیش‌بینی‌نشده پیام عمومی محلی می‌دهند و متن استثنا/جزئیات داخلی را افشا نمی‌کنند.
- دارایی‌های ثابت (`/desk.js`, `/desk.css`, `/strings.json`, …) با `ETag` قوی و `Vary: Accept-Encoding` سرو می‌شوند؛ متن‌ها با `Accept-Encoding: gzip` فشرده می‌شوند و نمایش gzip اعتبارسنج جدا (`-gz`) دارد؛ `If-None-Match` → ۳۰۴.

## ادامهٔ مطالعه

- [[Dashboard-Backend]] · [[Workflow]] · [[dashboard/SERVER_ARCHITECTURE|قرارداد کامل سرور]]
