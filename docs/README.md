# docs/ — راهنماها، تصاویر و یادداشت‌های میز کار

مستندات رسمی **Cyrus Asha Tech Team Desk** (نسخهٔ `1.2.0`). برای معرفی کلی و شروع سریع، [README اصلی](../README.md) را ببینید.

## راهنماها

| فایل | زبان | موضوع |
|---|---|---|
| [SETUP.fa.md](SETUP.fa.md) | فارسی | نصب، پیش‌نیازها، PostgreSQL ویندوز، انتخاب شرکت، ثبت تیم، پروژه‌ها، طرح/ارسال/بازبینی، تنظیمات و رازها، عیب‌یابی، بازگشت، آزمون‌ها، پل قدیمی |
| [SETUP.en.md](SETUP.en.md) | English | Setup, requirements, Windows PostgreSQL reuse, company/team, projects, plan/release/review, settings/secrets, diagnostics, rollback, tests, legacy bridge |
| [DESK_REDESIGN.fa.md](DESK_REDESIGN.fa.md) | فارسی | جریان روزمرهٔ میز کار، پنج نما، قالب‌ها، اتصال‌ها و OpenClaw، ظاهر، دادهٔ محلی، محدودیت‌ها، بازگشت و گزارش آزمون |
| [DESK_REDESIGN.en.md](DESK_REDESIGN.en.md) | English | Daily workflow, five views, templates, connections/OpenClaw, appearance, local data, limits, rollback, test report |

## تصاویر و نمودار

- [`figures/handoff.svg`](figures/handoff.svg) — نمودار واگذاری کار (Paperclip → Desk → Herdr).
- [`screenshots/`](screenshots/) — ۱۰ تصویر نمونه از **دادهٔ ساختگی** (۵ نما × فارسی/انگلیسی): `overview`, `projects`, `agents`, `tasks`, `settings` با پسوند `-fa.png` / `-en.png`. این‌ها برد واقعی یا مدرک اجرای ایجنت نیستند.

## مستندات مرتبط خارج از این پوشه

- [README داشبورد](../dashboard/README.md) · [معماری سرور](../dashboard/SERVER_ARCHITECTURE.md) · [یادداشت ساخت و آزمون](../dashboard/CONSTRUCTION.md)
- [گزارش وضعیت](../PROJECT_STATUS.md) · [امنیت](../SECURITY.md) · [مدل تهدید](../THREAT-MODEL.md) · [چک‌لیست امنیتی](../SECURITY-CHECKLIST.md) · [تغییرات](../CHANGELOG.md)
- خزانهٔ دانش Obsidian: [`vault/Home.md`](../vault/Home.md) — ریشهٔ مخزن را به‌عنوان Vault در Obsidian باز کنید.

## قاعدهٔ نگهداری

هر تغییر در رفتار، تنظیمات، مسیرها یا APIها باید در جفت فارسی/انگلیسی همین پوشه و در [README اصلی](../README.md) هم‌راستا شود. تصاویر `screenshots/` فقط از fixture ساختگی (`tests/ui/desk.cjs`) تولید می‌شوند؛ تصویر خصوصی یا دادهٔ شرکت واقعی اضافه نکنید.
