# dashboard/demo/ — دادهٔ ساختگی و فقط‌خواندنی

[`workspace.json`](workspace.json) مجموعهٔ دادهٔ **ساختگی** برای نمایش میز کار بدون اتصال به Paperclip، Herdr یا هر شرکت واقعی است.

- `demo: true` و `warning` صریح در ابتدای فایل؛ هیچ دادهٔ مشتری یا برد واقعی ندارد.
- **هیچ چیزی نمی‌نویسد** و هرگز با دادهٔ شرکت واقعی ترکیب نمی‌شود.
- محتوا: شرکت `Atlas Studio · Demo (sample data)`، پروژهٔ `Atlas Studio Demo`، چهار عضو نمونه (متصل، دستی، verification failed، pending_approval)، پنج تیکت (`in_review`، `backlog`، `in_progress`، `todo`، `blocked`)، سه اجرا (running، failed با مصرف معلوم، unknown/uncertain)، تنظیمات نمایشی و دو سند نمونه.
- مصرف‌کننده‌ها: نمای دموی UI، آزمون مرورگر [`tests/ui/desk.cjs`](../../tests/ui/desk.cjs) و تولید تصاویر نمونهٔ `docs/screenshots/`.

این فایل **ثابت و نسخه‌بندی‌شده** است؛ برای تغییر ساختار آن، هم‌زمان `dashboard/desk.js` و آزمون مرورگر را بررسی کنید. توضیح کامل: [`vault/Components/Demo-Mode.md`](../../vault/Components/Demo-Mode.md).
