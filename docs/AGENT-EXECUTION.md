# Agent execution routes / مسیر اجرای ایجنت

| Route | Configure and verify |
|---|---|
| Paperclip native | Configure a supported adapter in Paperclip's **Runtime** view and run its verification. Do not create a duplicate Herdr member for the same route. |
| Herdr linked | First open and sign in to the agent in a recognized Herdr pane. In Team Desk choose the session and exact agent. Keep the pane ready; a shell prompt, sign-in screen or permission dialog is not readiness. |
| Herdr managed | Create a local approved profile as described below. In Team Desk → Agents add the managed member, select the profile and check readiness. On an explicit queued release, Paperclip's process adapter starts a new Herdr terminal for that run. |
| Manual | Register a member without an executable route. Deliver the work sheet inside the agent app, then mark the result for review. This is the right choice for GUI-only or sign-in/interactive-only apps unless a dedicated adapter is verified. |

For **managed** Windows execution create `<selected DataRoot>/dashboard/herdr-profiles.json` **outside the repo**, with one or more approved profiles:

```json
{
  "my-agent": {
    "label": "My approved agent",
    "executable": "D:/absolute/path/to/agent.exe",
    "args": ["replace-with-verified-noninteractive-args"],
    "cwd": "D:/absolute/path/to/workspace"
  }
}
```

Replace the examples; forward slashes in Windows absolute JSON paths avoid escaping. Verify that the actual installed executable reads the task from UTF-8 standard input without interaction, and returns exit code 0 only on success. Do not put tokens in the file or args. Use a narrow, approved working directory and a low-risk test task before production. Agent stdout/stderr is capped at 64 KiB and written under `<DataRoot>/dashboard/herdr-runs/<run-id>/output.txt`; the board records the run ID, not the output text. Review the run and approve the work separately. A profile that requires login, prompts, or another unsupported transport is not auto-run ready.

## فارسی

اکیپ را اول در Paperclip ثبت کنید و مسیر هر عضو را مشخص کنید: **بومی Paperclip** برای Adapterهای پشتیبانی‌شده، **متصل به Herdr** برای یک نشست باز و آماده، **مدیریت‌شده** برای CLI تأییدشده‌ای که بدون تعامل از ورودی استاندارد UTF-8 می‌خواند، یا **دستی** برای برنامه‌ای که راه اجرای تأییدشده ندارد.

در حالت مدیریت‌شده، فایل بالا را کنار داده‌های انتخاب‌شده و بیرون مخزن بسازید. مسیر کامل فایل EXE و پوشهٔ کاری محدود، و پارامترهای واقعی CLI خودتان را وارد کنید. کلید، توکن یا دستور نصب داخل فایل نگذارید. سپس در تب ایجنت‌ها پروفایل را انتخاب و آماده‌بودن را بررسی کنید. ثبت عضویت و ذخیرهٔ طرح هیچ کاری اجرا نمی‌کنند. پس از ارسال صریح وظیفه به صف، Paperclip آداپتور را اجرا می‌کند و آداپتور یک نشست تازهٔ Herdr برای همان اجرا می‌سازد. هیچ برنامهٔ گرافیکی یا نشست درگیر ورود/اجازه‌ای را خودکار فرض نکنید.

### Give the lead a planning assignment / واگذاری تقسیم کار به مدیر

1. Set the project lead and confirm they have a working execution route.
2. Create one project task assigned to the lead: “Review the objective. Propose the smallest set of subtasks, an owner and acceptance criterion for each. Don't run the proposed work or send anything outside this workspace.”
3. Release only that planning task, review the result, and then enter or release the approved subtasks. Changing the lead does not automatically launch any of these steps.

**نمونهٔ اولین وظیفهٔ مدیر:** «هدف پروژه را بررسی کن. کوچک‌ترین فهرست زیرکارها را با مسئول پیشنهادی و معیار قبولی هرکدام بده. هنوز هیچ زیرکاری را اجرا نکن و چیزی بیرون از این محیط ارسال نکن.» اول فقط همین کار را آزاد کنید؛ زیرکارها را بعد از تأیید جداگانه وارد یا ارسال کنید.

Managed run outputs remain on disk until the operator archives or removes them. They may contain sensitive project content. Keep the data folder and its backups private.

## Service health and recovery / سلامت و ترمیم سرویس‌ها

Run from the repository directory. If you are testing a recovery copy, pass its actual `-DataRoot` to **each** command instead of letting the launcher use an old saved folder.

```powershell
.\setup-dashboard.cmd -DiagnoseServices
.\setup-dashboard.cmd -DiagnoseServices -ServiceJson
.\setup-dashboard.cmd -RepairDependencies
.\setup-dashboard.cmd -OpenHerdr
```

- **Diagnose** reports the runtimes, local service responses and Herdr session readiness without launching anything. JSON mode is for support and automation.
- **Repair dependencies** verifies/reuses the installed Paperclip and Herdr runtimes or performs a guarded repair when needed. It does not start or stop a service or change your saved data root. It refuses a Paperclip reinstall while its service is active.
- **Open Herdr** starts the interactive terminal runtime, not an AI agent. Inside Herdr, launch a recognized agent, finish sign-in if necessary, and keep its pane open. Then return to Team Desk → Agents → Linked → Find sessions. A stopped session is not a live one; a live session with only a shell is not a ready agent.
- **Restart dashboard only** in Settings is offered when the Windows launcher owns the current dashboard. It restarts that child after outstanding requests drain, not Paperclip, PostgreSQL, or Herdr. A dashboard started outside the launcher must be restarted through its own terminal.

<div dir="rtl" lang="fa">

از پوشهٔ پروژه اجرا کنید. اگر روی نسخهٔ بازیابی کار می‌کنید، مسیر واقعی آن را در همهٔ فرمان‌ها با `-DataRoot` بدهید. `-DiagnoseServices` گزارش خواندنی می‌دهد و هیچ سرویسی را روشن نمی‌کند. `-RepairDependencies` نصب‌ها را بررسی یا در صورت نیاز ترمیم می‌کند و سرویس فعال را قطع نمی‌کند. `-OpenHerdr` فقط محیط Herdr را باز می‌کند: ایجنت پشتیبانی‌شده را داخل یکی از پنجره‌هایش باز کنید، ورود و اجازه‌ها را کامل کنید، سپس برگردید و «یافتن نشست‌ها» را بزنید. دکمهٔ «ری‌استارت فقط داشبورد» فقط وقتی ظاهر می‌شود که نصب‌کنندهٔ ویندوز مالک همان داشبورد باشد. ری‌استارت، Paperclip، پایگاه داده و نشست‌های Herdr را متوقف نمی‌کند.

</div>

### Header status / وضعیت سربرگ

Paperclip and Herdr have independent badges. A running Herdr session means the terminal server is reachable, not that a CLI agent is ready for a prompt. The Herdr badge distinguishes no running session, no detected agent, and detected-agent readiness. Use Agents → Find sessions when you need to see the individual session and select its exact agent.

نشان‌های Paperclip و Herdr مستقل‌اند. فعال‌بودن نشست Herdr فقط یعنی محیط ترمینال در دسترس است؛ آماده‌بودن ایجنت جدا نمایش داده می‌شود. برای انتخاب نشست و ایجنت مشخص، به **ایجنت‌ها ← یافتن نشست‌ها** بروید.

### Stop Team Desk without stopping Paperclip / توقف فقط داشبورد

Run Team Desk through `setup-dashboard.cmd`. Press Ctrl+C in the same launcher console to close the dashboard and release its port; closing the browser tab alone does not stop the server. The launcher owns the dashboard process, not Paperclip, PostgreSQL or Herdr. For a restart that keeps the console open, use **Restart dashboard only** in Settings when available.

Team Desk را از `setup-dashboard.cmd` اجرا کنید و برای بستن آن، در همان پنجرهٔ اجرا Ctrl+C بزنید. بستن تب مرورگر سرویس را متوقف نمی‌کند. اگر می‌خواهید پنجرهٔ اجرا باز بماند، از «ری‌استارت فقط داشبورد» در تنظیمات استفاده کنید.
