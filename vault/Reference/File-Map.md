---
title: "File Map — نقشهٔ کامل فایل‌ها"
aliases:
  - نقشهٔ فایل‌ها
  - ساختار پروژه
tags:
  - reference/structure
updated: 2026-12-17
---

# 🗂️ File Map — نقشهٔ کامل ساختار پروژه

## درخت خلاصه

```text
CyrusAsha_PaperclipAndHerdr/
├── README.md                  # معرفی دوزبانه + شروع سریع + API + عیب‌یابی (۲۹KB)
├── LICENSE · CHANGELOG.md · CONTRIBUTING.md · CODE_OF_CONDUCT.md
├── SECURITY.md · THREAT-MODEL.md · SECURITY-CHECKLIST.md
├── PROJECT_STATUS.md          # گزارش بازبینی و آزمون ۱۷ دسامبر ۲۰۲۶
├── AGENTS.md · CLAUDE.md · GEMINI.md · knowledge.md   # راهنمای عامل‌های AI
├── package.json · package-lock.json · .nvmrc · .npmrc · .gitignore · .gitattributes · .env.example
├── setup-dashboard.cmd · setup-dashboard.ps1          # راه‌انداز ویندوز
├── bridge.sh                  # پل قدیمی Bash (اختیاری)
├── .obsidian/                 # تنظیمات Vault (ریشهٔ مخزن = Vault)
├── vault/                     # یادداشت‌های Obsidian (همین نقشهٔ دانش)
│   ├── Home.md · README.md
│   ├── Project/    Overview · Architecture · Workflow · Data-and-Secrets
│   ├── Components/ Dashboard-Backend · Dashboard-Frontend · HTTP-API · Worker-and-Herdr · Demo-Mode · CLI-and-Scripts
│   ├── Operations/ Setup-and-Run · Testing · Troubleshooting · Security
│   ├── Changes/    2026-12-17-v1.1.0.md · 2026-12-17-v1.2.0.md
│   ├── Reference/  File-Map · Glossary
│   └── Maps/       Project-Canvas.canvas
├── dashboard/                 # Team Desk (پایتون stdlib + UI بدون build)
│   ├── app.py (1248) · team_desk.py (443) · agent_discovery.py (258) · project_scan.py (508) · settings_store.py (783)
│   ├── paperclip_client.py (145) · herdr_worker.py (401) · desk_text.py (73)
│   ├── index.html (885) · desk.js (3020) · desk.css (2073) · i18n.js (64) · theme-init.js (28) · strings.json (2918)
│   ├── brand/desk-mark.png · fonts/vazirmatn-arabic.woff2 + OFL.txt
│   ├── demo/workspace.json (+ README.md)              # دادهٔ ساختگی فقط‌خواندنی
│   ├── test_apis.py · test_commercial.py · test_discovery.py · test_herdr_worker.py · test_locale.py · test_team_desk.py · test_connectivity.py
│   ├── README.md · SERVER_ARCHITECTURE.md · CONSTRUCTION.md
│   ├── .env.example · .gitignore                      # .env و state/ محلی و ignore
│   └── state/ (محلی، در Git نیست): settings.json · projects.json · secrets.dpapi · *.bak.*
├── docs/
│   ├── README.md
│   ├── SETUP.fa.md · SETUP.en.md                      # نصب، پیکربندی، عیب‌یابی، بازگشت
│   ├── DESK_REDESIGN.fa.md · DESK_REDESIGN.en.md      # جریان کار میز کار + گزارش آزمون
│   ├── figures/handoff.svg
│   └── screenshots/  (۵ نما × fa/en = ۱۰ تصویر نمونه)
├── assets/            # بنر، لوگو، SVGها، README.md (اعتبار آثار)
├── scripts/
│   ├── paperclip_pm.py (314)                          # CLI اختیاری مدیر پروژه
│   ├── windows-python.ps1 · windows-paperclip.ps1 · windows-postgres-check.ps1
│   ├── postgres-directory-check.mjs
│   └── README.md
├── tests/
│   ├── test_paperclip_pm.py · test_bridge.py · smoke_herdr_session.py
│   ├── test_windows_launcher.ps1 · test_windows_readiness.ps1 · test_windows_postgres.ps1
│   ├── ui/desk.cjs                                    # آزمون مرورگر با fixture ثابت
│   ├── perf/bench_dashboard.py                        # بنچمارک آفلاین (کشف، single-flight، gzip، اسکن)
│   └── README.md
├── .github/workflows/windows-launcher.yml             # CI ویندوز
├── test-tools/ (Git-ignored)                          # puppeteer-core، Chromium پرتابل، herdr شبیه‌سازی‌شده
└── node_modules/ (Git-ignored)                        # paperclipai و وابستگی‌ها
```

## مسئولیت هر فایل مهم

| مسیر | مسئولیت | یادداشت |
|---|---|---|
| `dashboard/app.py` | سرور HTTP محلی و همهٔ APIها | [[Dashboard-Backend]] · [[HTTP-API]] |
| `dashboard/team_desk.py` | roster، ثبت عضو، مهاجرت تأییدشدهٔ نقشهٔ قدیمی، طرح، آزادسازی/بازبینی | [[Dashboard-Backend]] |
| `dashboard/agent_discovery.py` | قواعد خالص کشف: آمادگی، هویت، اثرانگشت آداپتور، پیش‌نمایش legacy، علت stalled | [[Dashboard-Backend]] |
| `dashboard/project_scan.py` | اسکن محدود + رجیستری پوشه‌ها | [[Dashboard-Backend]] |
| `dashboard/settings_store.py` | تنظیمات، DPAPI، بازگشت، OpenClaw | [[Data-and-Secrets]] |
| `dashboard/paperclip_client.py` | کلاینت JSON و پروتکل بازبینی انسانی | [[Dashboard-Backend]] |
| `dashboard/herdr_worker.py` | adapter `process` برای تحویل به Herdr | [[Worker-and-Herdr]] |
| `dashboard/desk_text.py` | کاتالوگ/رندر پیام دوزبانه سمت سرور | [[Dashboard-Frontend]] |
| `dashboard/index.html` · `desk.js` · `desk.css` · `i18n.js` · `theme-init.js` · `strings.json` | UI پنج‌نما، ۱۲ پالت، RTL/LTR | [[Dashboard-Frontend]] |
| `dashboard/demo/workspace.json` | دادهٔ ساختگی دمو | [[Demo-Mode]] |
| `dashboard/test_*.py` | آزمون‌های آفلاین (۱۰۱ آزمون) | [[Testing]] |
| `scripts/paperclip_pm.py` | CLI مدیر پروژه (۸ زیرفرمان) | [[CLI-and-Scripts]] |
| `scripts/windows-*.ps1` · `postgres-directory-check.mjs` | راه‌انداز و تشخیص ویندوز/PostgreSQL | [[CLI-and-Scripts]] |
| `setup-dashboard.cmd` · `.ps1` | ورود یک‌کلیکی ویندوز | [[Setup-and-Run]] |
| `bridge.sh` | پل قدیمی Bash (worker نیست) | [[Worker-and-Herdr]] |
| `docs/SETUP.*` | راهنمای کامل نصب/عیب‌یابی/بازگشت | [docs/README.md](../../docs/README.md) |
| `docs/DESK_REDESIGN.*` | جریان کار میز کار + گزارش آزمون | [docs/README.md](../../docs/README.md) |
| `dashboard/SERVER_ARCHITECTURE.md` | قرارداد دقیق API و انتقال وضعیت | [[HTTP-API]] |
| `dashboard/CONSTRUCTION.md` | یادداشت توسعه، fixture مرورگر، آزمون کامل | [[Testing]] |
| `PROJECT_STATUS.md` | گزارش بازبینی ۱۷ دسامبر ۲۰۲۶ | [[2026-12-17-v1.1.0|تغییرات v1.1.0]] · [[2026-12-17-v1.2.0|تغییرات v1.2.0]] |
| `SECURITY.md` · `THREAT-MODEL.md` · `SECURITY-CHECKLIST.md` | مدل امنیتی، STRIDE، چک‌لیست انتشار | [[Security]] |
| `knowledge.md` · `AGENTS.md` · `CLAUDE.md` · `GEMINI.md` · `.cursor/` · `.github/copilot-instructions.md` | راهنمای عامل‌های AI و قواعد پروژه | — |
| `.github/workflows/windows-launcher.yml` | CI ویندوز (PowerShell، PostgreSQL، Python 3.14/3.15، Herdr 0.9.5) | [[Testing]] |
| `vault/` · `.obsidian/` | همین خزانهٔ دانش Obsidian | [[Home]] |
| `assets/` | بنر/لوگو/SVG + `assets/README.md` (اعتبار MIT آثار) | [assets/README.md](../../assets/README.md) |

## فایل‌های محلی که هرگز در Git نیستند

`dashboard/.env` · `dashboard/state/` (شامل `settings.json`, `projects.json`, `secrets.dpapi`, `settings.bak.json`, `secrets.bak.dpapi`) · `node_modules/` · `test-tools/` · `.agents/` (junction) · `__pycache__/` · `.obsidian/workspace.json`

## ادامهٔ مطالعه

- [[Architecture]] · [[Glossary]] · [[Home]]
