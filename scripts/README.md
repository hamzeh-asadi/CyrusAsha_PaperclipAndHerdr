# scripts/ — ابزارهای خط فرمان و راه‌اندازها

اسکریپت‌های کمکی مخزن. دستورها از **ریشهٔ مخزن** اجرا می‌شوند و به Python 3.10+ (فقط stdlib) یا Windows PowerShell 5.1+ نیاز دارند.

| فایل | زبان | نقش |
|---|---|---|
| [`paperclip_pm.py`](paperclip_pm.py) | Python | CLI اختیاری مدیر پروژه برای Paperclip: `status`, `plan`, `assign`, `release`, `sheet`, `review`, `comment`, `wake` |
| [`windows-python.ps1`](windows-python.ps1) | PowerShell | `Resolve-DashboardPython` — یافتن مستقیم جدیدترین Python 3 سازگار (PATH، رجیستری، مسیرهای متداول) بدون نیاز به PyManager/py.exe |
| [`windows-paperclip.ps1`](windows-paperclip.ps1) | PowerShell | `Wait-PaperclipReady` — بررسی آمادگی Paperclip، شروع سرور محلی در صورت نبود، بررسی overrideهای امنیتی نصب |
| [`windows-postgres-check.ps1`](windows-postgres-check.ps1) | PowerShell | `Get-PaperclipDbCheck` — تشخیص فقط‌خواندنی مالکیت کلاستر PostgreSQL جاسازی‌شده (`DB-CHECK: ...`) |
| [`postgres-directory-check.mjs`](postgres-directory-check.mjs) | Node | پروب Node برای پرسیدن مسیر داده از سرور PostgreSQL محلی (فقط با `node.exe` و وابستگی نصب‌شدهٔ `postgres`) |

## `paperclip_pm.py`

```sh
python scripts/paperclip_pm.py --help
python scripts/paperclip_pm.py status --json
python scripts/paperclip_pm.py plan --title "هدف" --project "Cyrus Asha Technology" \
  --step "زیرکار::Antigravity::توضیح اختیاری"
python scripts/paperclip_pm.py sheet --issue CYR-2
python scripts/paperclip_pm.py review --issue CYR-2
```

- `plan` مقدار `projectId` را در همان بدنهٔ ساخت می‌فرستد و بعد از ساخت PATCH نمی‌زند.
- این CLI جایگزین میز کار نیست؛ ابزار محلی مدیر پروژه (Antigravity) است. جزئیات در [README اصلی](../README.md) و [`docs/SETUP.en.md`](../docs/SETUP.en.md#daily).

## اسکریپت‌های ویندوز

این فایل‌ها توسط [`setup-dashboard.ps1`](../setup-dashboard.ps1) (که [`setup-dashboard.cmd`](../setup-dashboard.cmd) آن را صدا می‌زند) بارگذاری می‌شوند:

```powershell
.\setup-dashboard.cmd                      # راه‌انداز کامل
.\setup-dashboard.cmd -DiagnosePostgres    # تشخیص PostgreSQL (فقط‌خواندنی)
```

- `-DiagnosePostgres` فقط `Get-PaperclipDbCheck` را اجرا می‌کند؛ چیزی نصب/شروع/متوقف/تغییر نمی‌دهد.
- هرگز `postmaster.pid` را حذف نکنید یا سرور دوم برای همان نمونه اجرا نکنید؛ جدول `DB-CHECK` در [راهنمای نصب](../docs/SETUP.fa.md#postgres-reuse) آمده است.
- آزمون‌های این اسکریپت‌ها در [`tests/`](../tests/README.md) هستند.

## پل قدیمی

[`../bridge.sh`](../bridge.sh) در ریشهٔ مخزن است، نه اینجا؛ پل Bash قدیمی برای اعضای قدیمی است و worker ثبت‌شدهٔ داشبورد نیست.
