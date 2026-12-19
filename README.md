<div align="center">
  <img src="assets/CyrusAsha_PaperclipAndHerdr-logo.png" alt="Cyrus Asha Tech · Paperclip × Herdr Team Desk" width="960" />
</div>

# 📎 Cyrus Asha Tech Team Desk

**Cyrus Asha Technology** (short name **Cyrus Asha Tech**) · workspace/repository `CyrusAsha_PaperclipAndHerdr`

![Paperclip 2026.1106.0 · Python 3.10+ · فارسی و English](assets/desk-badges.svg)

**Team Desk / میز کار تیم** · **Version / نسخه: `1.2.0`** · **License / مجوز: [MIT](LICENSE)**

[فارسی](#persian) · [English](#english) · [Screenshots](#screenshots) · [Knowledge vault](#vault) · [Configuration](#configuration) · [Project map](#project-map) · [Tests](#tests) · [Troubleshooting](#troubleshooting) · [Security](#security)

---

## این پروژه چیست؟ / What is this?

<div dir="rtl" lang="fa">

یک **میز کار محلی** برای تقسیم یک هدف به چند زیرکار و سپردن هر زیرکار به یک ایجنت مشخص.

- **[Paperclip](https://github.com/paperclipai/paperclip)** شرکت، پروژه‌ها، اعضای تیم، تیکت‌ها، وضعیت‌ها و تصمیم بازبینی را نگه می‌دارد.
- **[Herdr](https://github.com/herdrdev/herdr)** پنجرهٔ ترمینال ایجنت را فراهم می‌کند (نشست، پنجره، ایجنت).
- **میز کار** (این مخزن) فقط واسط و هماهنگ‌کننده است: عضو ثبت می‌کند، پوشهٔ پروژه را به پروژهٔ Paperclip وصل می‌کند، طرح می‌سازد، کار آماده را به صف می‌فرستد و خروجی را نشان می‌دهد.

**فقط برای همین دستگاه است.** میز کار ورود کاربر ندارد، به‌طور پیش‌فرض فقط روی `127.0.0.1` گوش می‌دهد و شروع با میزبان غیرمحلی را رد می‌کند. این نسخه برای استفادهٔ شبکه‌ای، چندکاربره یا اینترنت آماده نیست.

</div>

A **local team desk** that splits one goal into small deliverables and gives each deliverable one owner.
**Paperclip** stores the company, projects, members, issues, statuses and review decisions. **Herdr** provides the running agent terminal. **This desk** is only the coordinator: it registers members, links project folders, creates plans, releases ready work and shows terminal output.

**Local only.** The desk has no login, listens on `127.0.0.1` by default, and rejects a non-loopback bind address at startup. This version is **not** ready for network, multi-user or internet use.

| ✅ Does / انجام می‌دهد | ❌ Does not / انجام نمی‌دهد |
|---|---|
| Creates a parent issue plus 1–20 assigned subtasks in `backlog` | Install or sign in to arbitrary agent CLIs / نصب یا ورود خودکار به هر ایجنت |
| Registers a member as **manual**, **linked** to a live Herdr target, or **managed** using a local approved noninteractive profile | Approve a hire or a review for you / تأیید استخدام یا بازبینی |
| Links a local folder to a Paperclip project and helps find projects read-only | Read file contents, keys, logs or edit files during scan / خواندن محتوای فایل‌ها در اسکن |
| Releases a ready issue to Paperclip's queue; a managed adapter starts an isolated Herdr session on demand | Automatically accept an agent result or mark it done |
| Reads a member's recent terminal output (local only) | Send keystrokes to an arbitrary shell / فرستادن کلید به شل دلخواه |
| Keeps a bilingual UI (فارسی RTL / English LTR) and a read-only demo | Translate your issue text or terminal output |

---

<a id="persian"></a>

## 🚀 فارسی — شروع سریع

### ۱) پیش‌نیازها

| نیاز | برای چه کاری | بررسی |
|---|---|---|
| **Node.js سری ۲۴ از 24.15 به بعد یا ۲۶ به بالا** و **npm 11.16+** | اجرای همان نسخهٔ قفل‌شدهٔ Paperclip در این مخزن | `node -v` · `npm -v` |
| **Python 3.10 یا بالاتر** (فقط کتابخانهٔ استاندارد) | میز کار و worker؛ نیازی به `pip install` نیست | `python --version` |
| **Herdr** و یک ایجنت که ورودش کامل شده باشد | فقط برای تحویل متصل و خواندن خروجی؛ برای برنامه‌ریزی و تحویل دستی لازم نیست | `herdr --version` |

### ۲) نصب و اجرا

**راه اول (ویندوز، یک دستور):** در PowerShell از ریشهٔ مخزن:

**Windows:** Double-click `setup-dashboard.cmd` and click **Open Dashboard**. The same window opens from `Start-Here.cmd` or `manage-services.cmd`. Team Desk starts if needed; the first run asks where to keep your data. Use **فارسی / English** to switch languages. [English guide](docs/SETUP.en.md) | [راهنمای فارسی](docs/SETUP.fa.md)

```powershell
.\setup-dashboard.cmd
```

اگر یک Paperclip سالم از قبل در حال اجراست، همان استفاده می‌شود؛ در غیر این صورت نمونهٔ محلی پیش‌فرض بالا می‌آید. اگر نصب محلی آماده نباشد، ابتدا `npm.cmd ci` اجرا می‌شود. مهلت آمادگی پیش‌فرض ۱۸۰ ثانیه است و **بعد از نصب** حساب می‌شود.

**راه دوم (دو ترمینال):**

```sh
npm ci
npm start                 # Paperclip → http://localhost:3100
```

```sh
python dashboard/app.py --open-browser   # میز کار → http://localhost:8000
```

- در **Paperclip** (`http://localhost:3100`) شرکت را بسازید یا شرکت موجود را باز کنید.
- در **میز کار** (`http://localhost:8000`) یک شرکت خودکار انتخاب می‌شود؛ اگر چند شرکت دارید، `PAPERCLIP_COMPANY_ID` را در `dashboard/.env` بگذارید یا از صفحهٔ تنظیمات وارد کنید و میز را دوباره اجرا کنید.

### ۳) پنج نما

| نما | کاربرد |
|---|---|
| **نمای کلی** | ویزارد اولین اجرا (Paperclip ← شرکت ← Herdr ← نشست ← هدف ← ثبت)، کارت‌های «شناسایی‌شدهٔ ثبت‌نشده» و «اتصال شکسته»، و «الان چه کار کنم؟» در سه گروه: **در انتظار بازبینی من**، **ایجنت یا اتصال مسدود**، **آمادهٔ ارسال**. هر ردیف یک اقدام اصلی و دلیل دارد. |
| **پروژه‌ها** | انتخاب پوشه، مسیرهای اخیر، اسکن فقط‌خواندنی و جریانی، ثبت اتصال پوشه به پروژهٔ Paperclip، اصلاح مسیر، و «کار جدید» برای همان پروژه. |
| **ایجنت‌ها** | پنل **کشف زندهٔ Herdr**: اهداف شناسایی‌شده، آمادگی، اتصال‌های شکسته، ثبت سریع، مهاجرت تأییدشدهٔ `HERDR_AGENT_MAP`؛ ثبت عضو **دستی** یا **متصل**، بررسی آمادگی، مشاهدهٔ خروجی محلی. |
| **وظایف و بازبینی** | طرح‌ریزی ۱ تا ۲۰ زیرکار با مسئول، سه قالب پیش‌نویس، صف بازبینی، برگهٔ کار دستی، و جزئیات فنی. |
| **تنظیمات و عیب‌یابی** | آزمون اتصال Paperclip/Herdr/OpenClaw، سه وضعیت OpenClaw، اجرای تشخیص، پشتیبان و بازگشت تنظیمات. |

### ۴) مسیر کار

1. **پروژه:** در **پروژه‌ها** پوشه را انتخاب یا وارد کنید، اسکن کنید و پوشه را به پروژهٔ Paperclip وصل کنید (یا پروژهٔ جدید بسازید). اسکن فقط نام فایل‌ها و پوشه‌ها را بررسی می‌کند؛ محتوای فایل‌ها، کلیدها و لاگ‌ها خوانده نمی‌شود. junction، symlink، `node_modules` و پوشه‌های build رد می‌شوند.
2. **عضو:** در **ایجنت‌ها** عضو بسازید. **دستی** فقط نام و نوع است. برای **متصل**، ابتدا ایجنت را داخل Herdr باز کنید (مثلاً `agy`)، سپس «یافتن نشست‌ها» را بزنید و **اول نشست سرور، بعد ایجنت همان نشست** را انتخاب کنید. اگر شرکت تأیید استخدام می‌خواهد، در **Approvals** بررسی کنید.
3. **طرح:** در **وظایف و بازبینی** یک کار اصلی بسازید یا انتخاب کنید و ۱ تا ۲۰ زیرکار با مسئول مشخص اضافه کنید. **ثبت طرح در Paperclip** تیکت‌ها را در `backlog` می‌سازد و **هیچ پرامپتی نمی‌فرستد**. قالب‌های سه‌گانه فقط پیش‌نویس‌اند.
4. **ارسال و بازبینی:** فقط کار آماده را بفرستید. برای **متصل**، میز ابتدا آماده‌بودن همان هدف Herdr را بررسی می‌کند؛ اگر ایجنت روی صفحهٔ onboarding، ورود یا دیالوگ اجازه باشد، جلوی کار را می‌گیرد و تیکت را تغییر نمی‌دهد. برای **دستی**، «شروع دستی» را بزنید و **برگهٔ کار** را در خودِ برنامهٔ ایجنت (نه در شل) بچسبانید و پس از پایان «آمادهٔ بازبینی» را بزنید. `in_review` یعنی «آمادهٔ بازبینی»، نه `done`؛ تصمیم نهایی را در Paperclip بگیرید.

> **دمو:** دموی ساختگی و فقط‌خواندنی از `dashboard/demo/workspace.json` در همان میز در دسترس است. هیچ داده‌ای از شرکت واقعی نشان نمی‌دهد و چیزی نمی‌نویسد.

### ۵) زبان، دادهٔ محلی و بازگشت

از بالای صفحه **فارسی / English** را عوض کنید. جهت صفحه، برچسب‌ها، وضعیت‌ها و پیام‌های میز ترجمه می‌شوند، اما متن تیکت، نام شرکت، پیش‌نویس شما و خروجی ترمینال دست‌نخورده می‌مانند. مرورگر فقط **ترجیح زبان** و تنظیمات ظاهر را ذخیره می‌کند.

تنظیمات غیرحساس، نقشهٔ پوشه‌ها و تنظیمات قبلی در `dashboard/state/` هستند. کلیدهای API در ویندوز با **DPAPI** در `dashboard/state/secrets.dpapi` رمز می‌شوند و خط قدیمی آن‌ها از `dashboard/.env` مهاجرت و حذف می‌شود. در سیستم‌های بدون DPAPI، این فایل فقط با مجوز کاربر محافظت می‌شود و رمزنگاری نیست. هیچ‌کدام از این فایل‌ها در Git نیستند.

**بازگشت:** دکمهٔ **بازگشت تنظیمات** فقط از نسخهٔ رمزنگاری‌شدهٔ قبلی استفاده می‌کند و کپی متنی کلید نمی‌سازد. برای بازگشت کامل کد، نسخهٔ قبلی `dashboard/` را برگردانید و `dashboard/state/` را از پشتیبان خودتان بازگردانید. راهنمای گام‌به‌گام در [docs/DESK_REDESIGN.fa.md](docs/DESK_REDESIGN.fa.md) است.

---

<a id="english"></a>

## 🚀 English — quick start

### 1) Requirements

| Requirement | When you need it | Check |
|---|---|---|
| **Node.js 24.15+ on the 24.x line, or 26+** and **npm 11.16+** | Running this repository's pinned Paperclip server | `node -v` · `npm -v` |
| **Python 3.10+** (standard library only) | The desk and its worker; no `pip install`, no build step | `python --version` |
| **Herdr** and a signed-in coding agent | Only for linked delivery and terminal output; planning and manual handoff work without it | `herdr --version` |

### 2) Install and run

**Windows, one command** from the repository root:

```powershell
.\setup-dashboard.cmd
```

It starts the default local Paperclip only when the port is free. To reuse a verified running board, explicitly pass -ExistingOnly. If the local install is not ready, it runs `npm.cmd ci` first. The readiness timeout is 180 seconds and starts **after** installation.

**Two terminals:**

```sh
npm ci
npm start                                # Paperclip → http://localhost:3100
```

```sh
python dashboard/app.py --open-browser    # Team Desk → http://localhost:8000
```

Create or open your company in **Paperclip** (`http://localhost:3100`). **Team Desk** (`http://localhost:8000`) selects the only company automatically; with several companies set `PAPERCLIP_COMPANY_ID` in `dashboard/.env` or use the Settings view, then restart the desk.

### 3) Five views

| View | Purpose |
|---|---|
| **Overview** | First-run wizard (Paperclip → company → Herdr → session → target → enroll), **detected but not enrolled** and **broken binding** cards, and “What do I do now?” in three groups: **Waiting for my review**, **Agent or connection blocked**, **Ready to send**. Each row has one primary action and a reason. |
| **Projects** | Folder picker, recent paths, read-only streaming scan, link a folder to a Paperclip project, fix a moved path, and **New task** for that project. |
| **Agents** | **Herdr live discovery** panel: detected targets, readiness, broken bindings, Quick enroll and confirmed migration of `HERDR_AGENT_MAP`; register a **manual** member or a **linked** member on a live Herdr target, check readiness, read local terminal output. |
| **Tasks & review** | Plan 1–20 subtasks with owners, three draft-only templates, review queue, manual work sheet, technical details. |
| **Settings & diagnostics** | Connection tests for Paperclip/Herdr/OpenClaw, three OpenClaw states, diagnostics, settings backup and revert. |

### 4) The workflow

1. **Project:** in **Projects**, choose or type a folder, scan it, and link it to a Paperclip project (or create a new project). The scan reads marker names only; it never opens file contents, keys or logs. Junctions, symlinks, `node_modules` and build folders are skipped.
2. **Member:** in **Agents**, register a member. **Manual** needs only a name and kind. For **linked**, start the agent inside Herdr first (for example `agy`), then use **Find sessions** and pick **the server session, then the agent inside it**. If the company requires approval, review the hire in **Approvals**.
3. **Plan:** in **Tasks & review**, choose or create a parent issue and add 1–20 subtasks with an owner on each row. **Save plan to Paperclip** creates the issues in `backlog` and **sends no prompt**. The three templates only fill a draft.
4. **Release and review:** release only a ready item. For a **linked** member the desk checks the Herdr target first: an agent that is still onboarding, signing in, or waiting on a permission dialog is reported and the ticket is left unchanged. For a **manual** member, use **Start manually**, paste the **work sheet** into the agent application (never into a shell), then mark **ready for review** when the work is done. `in_review` is not `done`; accept or reject the result in Paperclip.

> **Demo:** static synthetic data in `dashboard/demo/workspace.json` is available in the desk. It shows no real company data and writes nothing.

### 5) Language, local data and rollback

Switch **فارسی / English** in the header at any time. Layout, labels, statuses and desk messages follow the language; issue text, company names, your draft and terminal output are never translated. Only the language preference and appearance settings are stored in the browser.

Non-secret settings, the folder map and the previous settings snapshot live in `dashboard/state/`. On Windows, API keys are encrypted with **DPAPI** in `dashboard/state/secrets.dpapi`; legacy plaintext key lines in `dashboard/.env` are migrated and removed. On systems without Windows DPAPI, that file has user-only file permissions, not encryption. None of these files are in Git.

**Rollback:** the **Revert settings** button restores only the encrypted previous snapshot and never writes a plaintext key copy. To roll back the whole desk, restore the previous `dashboard/` code and your own backup of `dashboard/state/`. Step-by-step instructions are in [docs/DESK_REDESIGN.en.md](docs/DESK_REDESIGN.en.md).

---

<a id="screenshots"></a>

## 🖼️ Screenshots / تصاویر

Actual Team Desk screens with **sample data** — not a live board and not evidence of agent execution. / تصاویر واقعی میز کار با **دادهٔ نمونه**؛ نه برد واقعی و نه مدرک اجرای ایجنت.

| View / نما | English · LTR | فارسی · RTL |
|---|---|---|
| Overview / نمای کلی | [![English overview](docs/screenshots/overview-en.png)](docs/screenshots/overview-en.png) | [![نمای کلی](docs/screenshots/overview-fa.png)](docs/screenshots/overview-fa.png) |
| Projects / پروژه‌ها | [![English projects](docs/screenshots/projects-en.png)](docs/screenshots/projects-en.png) | [![پروژه‌ها](docs/screenshots/projects-fa.png)](docs/screenshots/projects-fa.png) |
| Agents / ایجنت‌ها | [![English agents](docs/screenshots/agents-en.png)](docs/screenshots/agents-en.png) | [![ایجنت‌ها](docs/screenshots/agents-fa.png)](docs/screenshots/agents-fa.png) |
| Tasks & review / وظایف و بازبینی | [![English tasks](docs/screenshots/tasks-en.png)](docs/screenshots/tasks-en.png) | [![وظایف و بازبینی](docs/screenshots/tasks-fa.png)](docs/screenshots/tasks-fa.png) |
| Settings & diagnostics / تنظیمات و عیب‌یابی | [![English settings](docs/screenshots/settings-en.png)](docs/screenshots/settings-en.png) | [![تنظیمات و عیب‌یابی](docs/screenshots/settings-fa.png)](docs/screenshots/settings-fa.png) |

---

<a id="vault"></a>

## 🧠 Knowledge vault (Obsidian) / خزانهٔ دانش Obsidian

<div dir="rtl" lang="fa">

**ریشهٔ همین مخزن یک Vault آمادهٔ Obsidian است** (پوشهٔ `.obsidian/` در ریشه). برای مطالعه یا ویرایش نقشهٔ دانش، پوشهٔ پروژه را در Obsidian با **Open folder as vault** باز کنید و از [`vault/Home.md`](vault/Home.md) شروع کنید.

- `vault/Home.md` — نقشهٔ اصلی (MOC): پروژه، کامپوننت‌ها، عملیات، مرجع.
- `vault/Project/` — معرفی، معماری، جریان کار، داده و کلیدها.
- `vault/Components/` — بک‌اند، فرانت‌اند، HTTP API، worker و Herdr، دمو، CLI و اسکریپت‌ها.
- `vault/Operations/` — نصب و اجرا، آزمون‌ها، عیب‌یابی، امنیت.
- `vault/Changes/` — گزارش تغییرات `v1.1.0` (بازنویسی UI/UX و بک‌اند) و `v1.2.0` (کشف زندهٔ Herdr، مهاجرت قدیمی، ویزارد، کارایی).
- `vault/Reference/` — نقشهٔ کامل فایل‌ها و واژه‌نامه.
- `vault/Maps/Project-Canvas.canvas` — نمودار معماری قابل‌ویرایش در Obsidian Canvas.
- تنظیمات Vault: `node_modules/`، `test-tools/`، `.agents/`، `state/` و `__pycache__/` از نمای Vault کنار گذاشته شده‌اند؛ گراف بر اساس مسیر رنگ‌بندی می‌شود. `vault/README.md` قواعد را توضیح می‌دهد.

</div>

The **repository root is a ready-to-use Obsidian vault** (`.obsidian/` lives at the root). Open the project folder with **Open folder as vault** in Obsidian and start at [`vault/Home.md`](vault/Home.md) — the MOC that links the project overview, architecture, workflow, components, operations, the `v1.1.0` and `v1.2.0` change reports, the full file map, the glossary and an editable Canvas diagram (`vault/Maps/Project-Canvas.canvas`). Notes live only under `vault/`; the existing repo Markdown (README, docs, dashboard) is indexed automatically. Vault settings ignore `node_modules/`, `test-tools/`, `.agents/`, `state/` and `__pycache__/`; conventions are in [`vault/README.md`](vault/README.md).

---

<a id="configuration"></a>

## ⚙️ Configuration / تنظیمات

The desk reads `dashboard/.env`; keys in that file win over shell variables. Settings saved in the UI live in `dashboard/state/settings.json` and win over `.env`; use **Revert settings** or delete that file to return to `.env`/default values. Copy [dashboard/.env.example](dashboard/.env.example) to `dashboard/.env` only if you need non-default settings. Never commit `dashboard/.env` or `dashboard/state/`.

میز کار `dashboard/.env` را می‌خواند؛ مقدار فایل بر متغیرهای محیطی اولویت دارد. تنظیمات ذخیره‌شده در رابط کاربری در `dashboard/state/settings.json` هستند و بر `.env` اولویت دارند؛ برای بازگشت به مقادیر `.env`/پیش‌فرض، **بازگشت تنظیمات** را بزنید یا آن فایل را حذف کنید. برای تنظیمات غیرپیش‌فرض، `dashboard/.env.example` را به `dashboard/.env` کپی کنید. هرگز `dashboard/.env` یا `dashboard/state/` را در Git نگذارید.

| Key | Default | Meaning / معنی |
|---|---|---|
| `PAPERCLIP_API_URL` | `http://localhost:3100` | Paperclip base URL, no `/api` suffix / نشانی پایهٔ Paperclip |
| `PAPERCLIP_COMPANY_ID` | *(auto)* | Company to use when more than one exists / شرکت هدف در حالت چند شرکت |
| `PAPERCLIP_API_KEY` | *(empty)* | Scoped credential authorized for the intended company; server-side only, stored with DPAPI / کلید محدود و سمت سرور |
| `DASHBOARD_HOST` | `127.0.0.1` | Bind address; non-loopback values are rejected at startup / آدرس اتصال، فقط محلی |
| `DASHBOARD_PORT` | `8000` | Desk port / پورت میز کار |
| `HERDR_DESK_EXE` | *(auto)* | Absolute path to the trusted `herdr.exe` (or `herdr`); no arguments or `%VAR%` expansion / مسیر فایل اجرایی Herdr |
| `HERDR_AGENT_MAP` | *(empty)* | Legacy read-output mapping, e.g. `Antigravity=agy-worker`; it does not register or route work / نگاشت فقط‌خواندنی قدیمی |
| `HERDR_CACHE_TTL` | `10` | Seconds to cache the Herdr agent list / مدت کش فهرست ایجنت‌ها |
| `OPENCLAW_API_URL` | *(empty)* | Optional OpenClaw/Gateway base URL, e.g. `http://127.0.0.1:18789` / نشانی OpenClaw |
| `OPENCLAW_MODEL` | *(empty)* | Optional model name for the OpenClaw verified test / نام مدل OpenClaw |
| `OPENCLAW_API_KEY` | *(empty)* | Optional OpenClaw key; stored with DPAPI / کلید OpenClaw |

Paperclip's own settings (port, database, agent keys) live in its instance directory, not in this repository. The Settings view can save the same desk settings and encrypt keys without editing `.env`; restart the desk after editing `.env` by hand.

---

<a id="project-map"></a>

## 🗂️ Project map / نقشهٔ پروژه

| Path | Responsibility / مسئولیت |
|---|---|
| `dashboard/app.py` | Local stdlib HTTP server, static assets, JSON APIs, Paperclip readiness probe / سرور محلی و APIها |
| `dashboard/team_desk.py` | Company-scoped operations: roster, enrolment, plans, project checks, release, review / عملیات شرکت |
| `dashboard/project_scan.py` | Bounded read-only folder scan and local project-folder registry / اسکن پوشه و نقشهٔ محلی |
| `dashboard/settings_store.py` | Local settings, DPAPI secret store, migration, revert and OpenClaw three-state probe / تنظیمات و کلیدها |
| `dashboard/herdr_worker.py` | Paperclip `process` worker: delivers one ready issue to a bound Herdr agent, requests review / worker تحویل |
| `dashboard/paperclip_client.py` | Small JSON client with loopback protection and no redirects / کلاینت JSON |
| `dashboard/desk_text.py` | Bilingual message catalog and rendering / کاتالوگ پیام دوزبانه |
| `dashboard/desk.js` · `i18n.js` · `theme-init.js` · `desk.css` · `index.html` · `strings.json` | Bilingual browser UI, no framework, no build / رابط دوزبانه بدون build |
| `dashboard/demo/workspace.json` | Static synthetic demo data / دادهٔ نمونهٔ ساختگی |
| `dashboard/test_*.py` | Offline tests (HTTP, desk logic, worker, locale, scan, settings) / آزمون‌های آفلاین |
| `scripts/paperclip_pm.py` | Optional CLI for status, plans, assign, release, sheet, review, comment and wake / CLI اختیاری |
| `scripts/`, `setup-dashboard.*` | Windows launchers, Python discovery, PostgreSQL diagnostics / راه‌اندازهای ویندوز ([`scripts/README.md`](scripts/README.md)) |
| `bridge.sh` | Legacy Bash bridge for older members (not the enrolled worker) / پل قدیمی |
| `docs/` | Setup, workflow and troubleshooting guides in FA/EN, figures and sample screenshots / راهنماها و تصاویر ([`docs/README.md`](docs/README.md)) |
| `dashboard/SERVER_ARCHITECTURE.md` · `PROJECT_STATUS.md` · `SECURITY.md` | API contract, verification limits, security notes / قرارداد API و محدودیت‌ها |
| `tests/` | CLI, legacy bridge, Windows launcher/PostgreSQL, Herdr smoke and browser acceptance checks / آزمون‌ها ([`tests/README.md`](tests/README.md)) |
| `.github/workflows/windows-launcher.yml` | Windows CI: PowerShell tests, disposable PostgreSQL, Python 3.14/3.15, pinned Herdr smoke / CI ویندوز |
| `vault/` · `.obsidian/` | Obsidian knowledge vault (MOCs, Canvas, file map, glossary) / خزانهٔ دانش Obsidian |
| `test-tools/` | Optional Git-ignored dev tools (puppeteer-core, portable Chromium, simulated Herdr) / ابزار توسعهٔ اختیاری |

### HTTP API (loopback only / فقط محلی)

| Method & path | Purpose / کاربرد |
|---|---|
| `GET /health` | Desk status and Paperclip readiness / سلامت میز و Paperclip |
| `GET /api/agents` | Company roster with handoff mode and lifecycle state / فهرست اعضا |
| `GET /api/tickets` | Open issues, optionally filtered by assignee/status / تیکت‌های باز |
| `GET /api/projects` · `GET /api/runs` | Local project links with Paperclip choices; safe recent run summary / پروژه‌های محلی و اجراها |
| `GET /api/settings` · `POST /api/settings` · `POST /api/settings/revert` | Local settings snapshot; save; encrypted one-step revert / تنظیمات و بازگشت |
| `GET /api/diagnostics` | Local-only diagnostics without secrets / تشخیص محلی |
| `POST /api/projects/discover` · `POST /api/projects/discover/cancel` | Streaming (NDJSON) bounded scan; cancel by scan ID / اسکن جریانی و لغو |
| `POST /api/projects/pick-folder` · `POST /api/projects/register` · `POST /api/projects/relocate` | Native folder picker (Windows); link or move a local project path / انتخاب و ثبت پوشه |
| `GET /api/herdr/sessions` · `GET /api/herdr/targets?session=NAME` | Live Herdr sessions and detected agents / نشست و ایجنت‌های Herdr |
| `GET /api/agents/<id>/output?lines=&source=` | Recent terminal output of a linked target (local only) / خروجی ترمینال |
| `POST /api/team/enroll` | Register or reuse a manual/linked member / ثبت عضو |
| `POST /api/plans` | Create a parent issue and its assigned subtasks in backlog / ثبت طرح |
| `POST /api/work/advance` | Release a backlog issue, or park a manual one for review / ارسال یا بازبینی |
| `POST /api/agents/<id>/check` | Explicit readiness check for one member / بررسی آمادگی |
| `POST /api/agents/<id>/heartbeat/invoke` | Explicit wake of a ready member / بیدارباش عضو آماده |
| `POST /api/settings/test` | Paperclip/Herdr/OpenClaw connection test; optional OpenClaw verified run / آزمون اتصال |

Detailed request and response rules are in [dashboard/SERVER_ARCHITECTURE.md](dashboard/SERVER_ARCHITECTURE.md).

---

<a id="tests"></a>

## ✅ Tests / آزمون

```sh
python -m unittest discover -s dashboard -v    # offline, no network, npm or agents
python -m unittest tests/test_paperclip_pm.py -v
python dashboard/test_connectivity.py          # read-only check of your own Paperclip
node --check dashboard/i18n.js && node --check dashboard/desk.js
```

The browser acceptance check uses a fixed fixture and optional portable `puppeteer-core` (not a dashboard dependency):

```sh
NODE_PATH=test-tools/node_modules CHROME_BIN=/path/to/chrome node tests/ui/desk.cjs
```

See [dashboard/CONSTRUCTION.md](dashboard/CONSTRUCTION.md) for the fixture scope, disposable Paperclip test-drive steps and screenshot notes. Offline tests simulate Herdr; they do not prove a real agent session or model run on your machine.

---

<a id="troubleshooting"></a>

## 🛠️ Troubleshooting / رفع اشکال

| Symptom / نشانه | Next step / اقدام |
|---|---|
| **Company not found / شرکت پیدا نشد** | Create a company in Paperclip; with several companies set `PAPERCLIP_COMPANY_ID` in Settings or `dashboard/.env`. |
| **No Herdr target / ایجنت پیدا نشد** | Run `herdr session list --json`, then `herdr --session NAME agent list`. An open pane or a plain shell is not an agent. [Details](docs/SETUP.en.md#desk-diagnostics) |
| **Agent verification failed** | In Paperclip open **Harness / Runtime → Run test → Test details**; fix the first error or warning. [Guide](docs/SETUP.fa.md#verification) |
| **Herdr pane waiting for an approval** | The agent is on a permission or question dialog. Answer it in the Herdr pane and release the work again. The ticket stays open. |
| **`EBUSY … .install.lock` (HTTP 500)** | Hermes environment test: run one test at a time, wait 30–60 seconds, clear `%TEMP%\paperclip-ai-*`. [Details](docs/SETUP.en.md#verification) |
| **Unreadable issue title** | Fix the title on that same issue in Paperclip. [Guide](docs/SETUP.en.md#issue-title) |
| **Delivery uncertain / تحویل نامشخص** | Before sending again, check the issue, the run report and the terminal pane. Use **Check status**, not a re-run button. |
| **Port 3100 not ready on Windows** | Check `http://127.0.0.1:3100/api/health` with `curl.exe --noproxy "*"`; inspect the Paperclip console. For the PostgreSQL reuse refusal, run `.\setup-dashboard.cmd -DiagnosePostgres`. [Details](docs/SETUP.en.md#postgres-reuse) |

---

<a id="security"></a>

## 🔒 Security and local use / امنیت و استفادهٔ محلی

The desk has **no login** and is **not network-ready**. It binds only to loopback and rejects non-loopback `DASHBOARD_HOST` values. Keep the `127.0.0.1` default: even a read-only network view could disclose issue text. Credentials belong in the DPAPI store or `dashboard/.env` only while migrating, never in screenshots, issues or Git. The desk does not install agents, approve hires, merge work or push branches.

میز کار **ورود کاربر ندارد** و برای شبکه آماده نیست. فقط روی loopback گوش می‌دهد و مقدار غیرمحلی `DASHBOARD_HOST` را رد می‌کند. کلیدها فقط در انبار DPAPI یا موقتاً در `dashboard/.env` بمانند و در تصویر، تیکت یا Git قرار نگیرند.

Report security issues privately as described in [SECURITY.md](SECURITY.md). Do not open a public issue with secrets, `.env`, raw logs or terminal output.

---

## 📚 Guides and repository files / راهنما و فایل‌های مخزن

- [Detailed setup (English)](docs/SETUP.en.md) · [راهنمای کامل نصب و عیب‌یابی (فارسی)](docs/SETUP.fa.md)
- **Optional Windows storage:** open Settings / Storage & backup, or run `manage-storage.cmd`. [English instructions](docs/SETUP.en.md#optional-windows-storage-manager) | [راهنمای فارسی](docs/SETUP.fa.md#مدیر-اختیاری-ذخیرهسازی-در-ویندوز).
- [Team Desk workflow (English)](docs/DESK_REDESIGN.en.md) · [راهنمای میز کار (فارسی)](docs/DESK_REDESIGN.fa.md) · [Docs index](docs/README.md)
- [Obsidian vault home](vault/Home.md) · [Vault conventions](vault/README.md) · [Project canvas](vault/Maps/Project-Canvas.canvas) · [v1.1.0 change report](vault/Changes/2026-12-17-v1.1.0.md) · [v1.2.0 change report](vault/Changes/2026-12-17-v1.2.0.md)
- [Dashboard guide](dashboard/README.md) · [Demo data](dashboard/demo/README.md) · [API architecture](dashboard/SERVER_ARCHITECTURE.md) · [Test & screenshot notes](dashboard/CONSTRUCTION.md)
- [Scripts index](scripts/README.md) · [Tests index](tests/README.md) · [Project status](PROJECT_STATUS.md) · [Security policy](SECURITY.md) · [Threat model](THREAT-MODEL.md) · [Security checklist](SECURITY-CHECKLIST.md)
- [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [Changelog](CHANGELOG.md) · [License](LICENSE) · [Artwork credits](assets/README.md)

**License / مجوز:** [MIT](LICENSE) © 2026 Hamzeh Asadi. Artwork credits and the separate MIT notice for the Cyrus Asha brand artwork are in [assets/README.md](assets/README.md); the bundled Vazirmatn Arabic subset is under SIL OFL in [dashboard/fonts/OFL.txt](dashboard/fonts/OFL.txt).

**Cyrus Asha family:** [GUI for OpenDataLoader PDF](https://github.com/hamzeh-asadi/CyrusAsha_GuiForOpenDataLoaderPDF) · [Setup Global Agents](https://github.com/hamzeh-asadi/CyrusAsha_SetupGlobalAgents) · [Universal RTL](https://github.com/hamzeh-asadi/CyrusAsha_UniversalRTL)

On Windows, the normal launcher installs or verifies both native runtimes before the dashboard opens. For dependency-only verification or deliberate Paperclip-only use, see the [Windows dependency guide](docs/SETUP.en.md#windows-dependency-setup).

## How the pieces fit / اجزای میز کار چطور با هم کار می‌کنند؟

- **Paperclip** is the record of agents, projects, assignments, run status and human review. A saved plan is not an execution: it creates a backlog of issues for review and release. The configured project lead or reporting relationship is not, on its own, a command to start an agent.
- **Herdr** provides terminal execution. A label in Team Desk, an installed executable, and an authenticated, runnable agent are three different things. Verify the execution route before assigning live work. For an agent without a supported, verified route, use manual handoff. Don't paste prompts into an ordinary shell.
- **Team Desk** is the operator's interface. Change appearance through the single header menu. It keeps separate System/Light/Dark and palette preferences. **Mobile** is an optional read-only view over HTTPS on a selected private subnet; see [mobile LAN setup](docs/MOBILE-LAN.md). Nothing is exposed by the normal launcher.

<div dir="rtl" lang="fa">

- **Paperclip** مرجع پروژه، ایجنت، وظیفه، گزارش اجرا و بازبینی انسانی است. ذخیرهٔ طرح فقط وظیفه‌ها را در صف انتظار می‌گذارد و چیزی اجرا نمی‌کند. انتخاب مدیر یا تغییر رابطهٔ گزارش‌دهی به‌تنهایی فرمان اجرای ایجنت نیست.
- **Herdr** محیط اجرای ترمینالی است. ثبت نام ایجنت، نصب برنامه و آماده‌بودن ایجنت برای انجام کار سه وضعیت متفاوت‌اند. قبل از واگذاری کار واقعی، مسیر اجرا را تأیید کنید. اگر مسیر پشتیبانی‌شده‌ای ندارید از تحویل دستی استفاده کنید؛ متن وظیفه را در شل عادی نچسبانید.
- **میز کار** رابط کنترل است. از یک منوی بالای صفحه حالت سیستم، روشن یا تاریک و پالت را انتخاب کنید. **نمای موبایل** فقط‌خواندنی و اختیاری است؛ [راهنمای شبکهٔ محلی](docs/MOBILE-LAN.md) را ببینید. اجرای عادی هیچ پورتی را روی شبکه باز نمی‌کند.

</div>

### Operating workflow / مسیر عملی استفاده

1. **Projects:** choose the project lead. This changes that project, not the company CEO. Choosing a lead does not wake them or grant new system permissions.
2. **Agents:** open **Agent settings** to change title or reporting line; open **Runtime** for Paperclip's adapter or model settings. A paused/terminated agent without related work, staff or project responsibility can be deleted after confirmation; pause is the safer default.
3. **Plan and tasks:** save a project-linked plan to Backlog. Assign an owner, or use the suggested project lead. Release is a separate operation. Cancel queued work rather than deleting it; permanent deletion is offered only for eligible finished/cancelled leaf tasks. A running task goes to human review only when the relevant execution path has evidence of completion.

<div dir="rtl" lang="fa">

۱. در **پروژه‌ها** مدیر همان پروژه را تعیین کنید؛ این گزینه مدیرعامل کل شرکت را عوض نمی‌کند، مجوز جدید نمی‌دهد و ایجنت را اجرا نمی‌کند.

۲. در **ایجنت‌ها ← تنظیمات ایجنت** عنوان و مدیر مستقیم را عوض کنید. **تنظیمات اجرا** شما را به تنظیمات Adapter یا مدل در Paperclip می‌برد. ابتدا غیرفعال کنید؛ حذف قطعی فقط بعد از تأیید و برای ایجنت غیرفعال یا خاتمه‌یافته‌ای است که وظیفه، زیردست یا مسئولیت پروژه ندارد.

۳. طرح مرتبط با پروژه را در صف انتظار ذخیره کنید، برای هر وظیفه مسئول مشخص کنید و فقط وقتی آماده است آن را به صف اجرا بفرستید. برای کار در صف، «لغو» انتخاب امن‌تری است؛ حذف قطعی فقط برای کار واجد شرایطِ انجام‌شده یا لغوشده و بدون زیرکار است.

</div>

- [Agent execution and Herdr profiles / مسیر اجرا و پروفایل Herdr](docs/AGENT-EXECUTION.md)
