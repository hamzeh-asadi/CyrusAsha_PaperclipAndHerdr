# Mobile LAN board / تابلوی موبایل در شبکه محلی

Local Team Desk remains at `127.0.0.1`; Paperclip and Herdr are not exposed. The optional mobile board shows ticket titles, statuses and assignees on the selected subnet. It is **read-only**: no API proxy, agent dispatch, settings, local paths, terminal output, descriptions or secrets. Treat the password and displayed business titles as private; this is a single shared viewer account, not enterprise identity management.

1. Start Team Desk on the host with the usual launcher. Confirm the correct company in Team Desk first.
2. Choose the host's private IPv4 address and the subnet allowed to view it. Supply a TLS certificate and PEM key for that hostname/IP; the phone must trust the issuer. Don't ignore browser certificate warnings.
3. From the project directory run (replace every example value):

```powershell
python dashboard/mobile_board.py --bind 192.168.1.23 --lan 192.168.1.0/24 --host desk.example.test --cert 'PATH/chain.pem' --key 'PATH/key.pem'
```

The host name must resolve to the selected IP on the phone. A certificate with the IP in its SAN can use the IP as `--host` instead. Enter a unique password of at least 16 characters at the hidden prompts. On the same Wi-Fi, open the printed HTTPS URL as user `desk`. Use `--desk-port` if Team Desk does not use port 8000. Accept at most a Windows firewall rule for this gateway port on the private profile and selected subnet; do not port-forward it or open ports 3100/8000. Stop with Ctrl+C. No password is saved to the repo, environment or command line.

## فارسی

نسخهٔ اصلی روی خود رایانه می‌ماند. نمای موبایل اختیاری است و فقط عنوان، وضعیت و مسئول وظیفه را در شبکهٔ مشخص نشان می‌دهد. ساخت و اجرای ایجنت، تنظیمات، متن وظیفه، مسیرهای محلی و خروجی ترمینال از این نما در دسترس نیستند.

داشبورد را روی میزبان باز کنید و شرکت فعال را چک کنید. در دستور بالا IP خصوصی، محدودهٔ شبکه، نام معتبر گواهی، و فایل گواهی و کلید خودتان را بگذارید. موبایل باید گواهی را معتبر بداند. رمز مستقل دست‌کم ۱۶ کاراکتری را در ترمینال وارد کنید، سپس از همان وای‌فای با نام کاربری `desk` به نشانی HTTPS چاپ‌شده بروید. پورت‌های Paperclip و داشبورد را در فایروال باز نکنید و روی روتر انتقال پورت نگذارید. برای توقف Ctrl+C بزنید.
