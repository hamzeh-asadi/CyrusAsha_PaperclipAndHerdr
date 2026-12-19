<div dir="rtl" lang="fa">

# گزارش وضعیت و بازبینی open source — ۱۷ دسامبر ۲۰۲۶

**نسخه:** `1.2.0` · **برند:** Cyrus Asha Technology / Cyrus Asha Tech · **مجوز:** MIT (`LICENSE`) · **وضعیت:** آمادهٔ انتشار روی GitHub به‌عنوان ابزار محلی loopback، **نه** آمادهٔ شبکه/چندکاربره.

این گزارش نتیجهٔ بازبینی کامل و مستقل کد، اسکریپت‌ها، CLI، پیکربندی، مستندات و آزمون‌هاست. تغییرات این دور همچنان **commit/push نشده‌اند**.

## چه چیزهایی بررسی و درست شد؟

| بخش | یافته | تغییر |
|---|---|---|
| مجوز و متادیتای مخزن | `LICENSE` در ریشه نبود؛ `package.json` مجوز/مخزن/نسخهٔ هم‌راستا نداشت. | `LICENSE` با MIT (© 2026 Hamzeh Asadi) اضافه شد؛ `package.json` و `package-lock.json` به `1.1.0` با `license: MIT`، `repository`، `bugs` و `homepage` به‌روز شدند. |
| امنیت وابستگی‌ها | ۴ هشدار moderate از زنجیرهٔ `uuid`/`svix` باقی مانده بود و بستن آن با کاهش major به `paperclipai 2026.831.1` پیشنهاد می‌شد. | بدون کاهش Paperclip، override سازگار `uuid: 11.1.1` اضافه شد (`svix` فقط `v4` را استفاده می‌کند). `npm audit` اکنون **۰ مورد** در همهٔ سطوح گزارش می‌کند و Paperclip روی همین نصب بالا آمد و E2E کامل را گذراند. `scripts/windows-paperclip.ps1` حالا همهٔ overrideهای امنیتی را بررسی می‌کند. |
| اسکن پوشه | تشخیص junction/reparse در Python 3.10/3.11 به `os.path.isjunction` (از 3.12) وابسته بود و مسیرهای پیوندی دایرکتوری ممکن بود در نسخه‌های قدیمی‌تر رد نشوند؛ یک شرط هشدار مرده هم وجود داشت. | تشخیص با `st_file_attributes` و `FILE_ATTRIBUTE_REPARSE_POINT` برای فایل/دایرکتوری و `entry.stat(follow_symlinks=False)` اصلاح شد؛ آزمون جدید برای نبود `isjunction` اضافه شد. |
| خطاهای API | بعضی هندلرها متن خام استثنا را به مرورگر برمی‌گرداندند. | `err.internal` دوزبانه اضافه شد؛ خطاهای پیش‌بینی‌نشده پیام عمومی محلی برمی‌گردانند و متن استثنا یا جزئیات داخلی افشا نمی‌شود. |
| تست UI شکننده | انتظار برای `#planFeedback:not([hidden])` می‌توانست متن بارگذاری «در حال ثبت…» را ببیند و پیش از رسیدن پاسخ شکست بخورد. | انتظار به متن واقعی خطای «از ۲» تغییر کرد؛ Edge و Chromium هر دو پس از اصلاح پاس شدند. |
| README و راهنماها | README اصلی و `dashboard/README.md` هنوز سه نمای قدیمی، `.env` قدیمی و تنظیمات ناقص را توصیف می‌کردند؛ `docs/SETUP.fa.md` و `SETUP.en.md` مسیر کار قدیمی داشتند. | README دوزبانه با پنج نمای Team Desk، تنظیمات فعلی، API، آزمون، عیب‌یابی، بازگشت، امنیت و مجوز بازنویسی شد. `dashboard/README.md`، `SERVER_ARCHITECTURE.md`، `CONSTRUCTION.md`، `docs/SETUP.fa.md` و `docs/SETUP.en.md` با کد فعلی هم‌راستا شدند. |
| مستندات امنیتی و مخزن | `SECURITY.md` ادعای قدیمی ۱ high/۴ moderate و `.env` داشت؛ `THREAT-MODEL.md` و `SECURITY-CHECKLIST.md` عمومی بودند؛ `CHANGELOG` و `CODE_OF_CONDUCT` نبودند؛ `CONTRIBUTING` کوتاه بود. | `SECURITY.md` با مدل امنیتی فعلی و audit صفر به‌روز شد؛ مدل تهدید و چک‌لیست اختصاصی پروژه نوشته شد؛ `CHANGELOG.md`، `CODE_OF_CONDUCT.md` و `CONTRIBUTING.md` کامل اضافه/به‌روز شدند. |
| پاکیزگی مخزن | `.gitignore` الگوهای کلیدی مثل `*.dpapi`، `*.log`، `*.key`، `*.db`، `dashboard/state/` و `.venv/` را نداشت؛ `setup-dashboard.cmd` لینک تلگرام شخصی داشت؛ `.env.example` ریشه فقط اشارهٔ کوتاه بود. | `.gitignore` و `.gitattributes` کامل شدند؛ لینک شخصی حذف شد؛ `.env.example` ریشه به `dashboard/.env.example` ارجاع می‌دهد و نمونهٔ داشبورد همهٔ کلیدها را توضیح می‌دهد. |
| تصاویر و نسخه | تصاویر `docs/screenshots/` مربوط به سه نمای قدیمی بودند؛ نسخهٔ README با `DASHBOARD_VERSION` یکی نبود. | ۱۰ تصویر نمونهٔ جدید (۵ نما × فارسی/انگلیسی) از fixture با دادهٔ ساختگی تولید و جایگزین شد؛ نسخه همه‌جا `1.1.0` شد. |
| گزارش‌های قدیمی | `PROJECT_STATUS.md` و بخش آزمون `DESK_REDESIGN` نتیجهٔ دور قبل را داشتند. | با نتیجهٔ این بازبینی به‌روز شدند. |

## نتیجهٔ آزمون‌ها

| آزمون | نتیجه | جزئیات |
|---|---|---|
| `python -m unittest discover -s dashboard -v` | **پاس** | ۸۰ آزمون OK روی Python 3.15.2؛ شامل اسکن جریانی/لغو، تشخیص junction/reparse، ثبت، مهاجرت/بازگشت DPAPI با کلید ساختگی، `projectId` محدود به شرکت، تلاش دوباره/قطعی، سه وضعیت OpenClaw، رد میزبان غیر-loopback و آزمون‌های HTTP/دوزبانه. |
| `python -m unittest tests/test_paperclip_pm.py -v` | **پاس** | ۳ آزمون OK؛ `projectId` در بدنهٔ ساخت و بدون PATCH بعد از ساخت. |
| `node --check dashboard/i18n.js && node --check dashboard/desk.js && node --check tests/ui/desk.cjs` | **پاس** | بدون خطای نحوی. |
| `node tests/ui/desk.cjs` (fixture ثابت، کلیک واقعی) | **پاس** | Microsoft Edge و Chromium headless shell پرتابل `159.0.8154.107`؛ پنج نما، ۱۲ پالت، فارسی/انگلیسی، عرض ۳۶۰/۱۴۴۰، اسکن با کلیک و کیبورد، `projectId` در تلاش دوباره، سه وضعیت OpenClaw، برچسب قدیمی و بدون سرریز. زمان اسکن fixture: ۴۸–۷۰ms؛ ۱۲ درخواست کشف؛ ۲۵۹–۲۶۲ درخواست کل. تصاویر جدید از همین اجرا تولید شد. |
| `python tests/test_bridge.py` | **اجرا نشد (skip)** | این محیط Bash/curl/jq لازم را برای آزمون پل قدیمی فراهم نکرد؛ تست با skip=1 خارج شد. کد پل تغییر نکرد. |
| Paperclip آزمایشی (`paperclipai test-drive`، داده در `%TEMP%`) | **پاس** | ثبت پوشه ← پروژهٔ واقعی؛ ثبت ایجنت متصل؛ رد پروژهٔ شرکت دیگر و پروژهٔ خالی با ۴۰۹؛ ساخت والد/زیرکار در `backlog` با `projectId`؛ تکرار کلیک بدون تکرار تیکت؛ قطع پاسخ TCP و تلاش دوباره ← یک والد؛ آزادسازی ← دقیقاً یک اجرا (`succeeded`) ← تیکت `in_review` در صف بازبینی؛ تأیید `projectId` و `parentId` از API Paperclip. این اجرا روی نصب دارای override `uuid 11.1.1` انجام شد. |
| قطع Gateway OpenClaw | **پاس** | نشانی بستهٔ `127.0.0.1:19999`: `ok:false`، `apiReachable:false`، `modelAccess:null`، `testRun:null`؛ بدون آمادگی دروغین. Gateway واقعی OpenClaw آزمون نشد. |
| `python dashboard/test_connectivity.py` روی نمونهٔ آزمایشی | **پاس** | `/api/health: ok`؛ شرکت در دسترس؛ ۱ ایجنت. |
| `npm audit` | **پاس** | ۰ critical، ۰ high، ۰ moderate، ۰ low. |
| `npm ls --depth=0` و بررسی overrideها | **پاس** | `paperclipai@2026.1106.0` بدون خطا؛ `uuid@11.1.1` و سایر overrideها نصب‌شده؛ Paperclip بالا آمد. |
| Herdr واقعی / ایجنت مدل واقعی | **اجرا نشد** | `herdr.exe` واقعی در این محیط نبود؛ E2E از Herdr شبیه‌سازی‌شدهٔ صریح (`test-tools/herdr/herdr.exe`) با worker واقعی Paperclip استفاده کرد. این اجرای ترمینال یا مدل واقعی نیست. |
| Edge GUI دستی / دستگاه واقعی | **اجرا نشد** | Edge به‌صورت خودکار headless آزمون شد و تصاویر آن بررسی شد؛ بازبینی چشمی تعاملی در پنجرهٔ Edge توسط کاربر انجام نشده است. |
| `setup-dashboard.cmd` / آزمون‌های PowerShell ویندوز | **اجرا نشد** | در این دور اجرا نشدند؛ تغییر در `setup-dashboard.cmd` فقط حذف لینک شخصی و به‌روزرسانی نسخه بود و تغییر `windows-paperclip.ps1` با `npm ls` مستقیم بررسی شد، نه با کل اجرای راه‌انداز. |

## محدودیت‌های باقی‌مانده

- میز کار **ورود کاربر ندارد** و فقط روی loopback کار می‌کند؛ میزبان غیرمحلی در شروع رد می‌شود. برای شبکه، چندکاربره یا اینترنت باید احراز هویت، مجوز، audit log، TLS و مدل تهدید مشترک اضافه و آزمون شود.
- در سیستم‌های بدون Windows DPAPI، انبار کلید فقط مجوز کاربر دارد و رمزنگاری نیست.
- Herdr واقعی، مدل واقعی و بازبینی دستی GUI در این محیط اجرا نشد؛ کاربر باید روی دستگاه خودش بررسی کند.
- پل Bash قدیمی (`bridge.sh`) جدا و اختیاری است و آزمون آن در این محیط skip شد.
- فایل‌های محلی واقعی (`dashboard/.env` و `dashboard/state/`) در این بازبینی خوانده یا تغییر داده نشدند؛ آزمون‌ها از کپی موقت استفاده کردند.

## آمادگی برای GitHub

از نظر این بازبینی، مخزن برای انتشار **open source** روی GitHub آماده است: مجوز MIT، README و راهنماهای دوزبانهٔ هم‌راستا، فایل‌های رایج مخزن، `.gitignore` کامل، اسکن بدون کلید/مسیر شخصی، audit صفر و آزمون‌های اصلی پاس هستند. محدودیت‌های بالا باید در توضیح انتشار صریح بمانند: **ابزار محلی loopback، بدون ورود کاربر و نه آمادهٔ شبکه**. پیش از انتشار، کاربر باید یک بار `git status`/`git diff` را تأیید و سپس خودش commit/push کند.

</div>
