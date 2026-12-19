"""Local-only Windows UI for Team Desk data. No service is started here."""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import errno
import os
from pathlib import Path
from queue import Empty, Queue
import socket
import threading
from urllib.parse import urlsplit

import storage_root as storage


TEXT = {
    "en": {
        "eyebrow": "TEAM DESK  /  LOCAL STORAGE",
        "title": "Manage your data",
        "intro": "Choose where Team Desk keeps its settings, workspace files and local Paperclip data.",
        "current": "Current data folder", "unconfigured": "No folder selected yet",
        "move": "Change location", "backup": "Create backup", "restore": "Restore backup", "close": "Close",
        "offline": "Close the Team Desk and Paperclip terminal windows before continuing. Closing the browser tab is not enough.",
        "source": "Backup folder (the folder containing the backup manifest)",
        "target": "New or empty destination folder",
        "backup_to": "Parent folder for the new backup",
        "confirm": "Review and confirm", "start": "Continue only if the folders below are correct.",
        "source_label": "Source", "target_label": "Destination", "no_source": "New installation",
        "move_hint": "The original stays in place. Team Desk uses the new folder on its next launch.",
        "backup_hint": "A new private snapshot folder will be created. Team Desk keeps using its current location. Use a separate disk to protect against disk loss.",
        "restore_hint": "The current data stays in place. Team Desk uses the restored copy next time; re-enter credentials if needed.",
        "not_ready": "Choose a data folder before creating a backup.",
        "running": "Team Desk or Paperclip is still running (or its state could not be verified). Close both terminal windows and try again.",
        "busy": "Checking and copying data. Keep this window open.",
        "success": "Finished", "restart": "Open Team Desk again to use this location.",
        "failed": "Could not complete this operation",
        "unchanged": "The active path was not changed.",
        "activation": "The copy was created, but the active path could not be saved. The original remains available.",
        "broken": "The saved data folder is unavailable or was not prepared. Restore a backup or reconnect the original folder.",
        "operation_busy": "Another storage window is already open.",
        "different_root": "This session uses a different storage folder. Close this window and run manage-storage.cmd to manage the saved folder.",
        "language": "فارسی",
    },
    "fa": {
        "eyebrow": "میز کار  /  فضای ذخیره‌سازی محلی",
        "title": "مدیریت داده‌ها",
        "intro": "محل نگهداری تنظیمات میز کار، فایل‌های کاری و داده‌های محلی Paperclip را انتخاب کنید.",
        "current": "مسیر فعلی داده‌ها", "unconfigured": "هنوز مسیری انتخاب نشده",
        "move": "تغییر مسیر", "backup": "گرفتن پشتیبان", "restore": "بازیابی پشتیبان", "close": "بستن",
        "offline": "پیش از ادامه پنجره‌های ترمینال Team Desk و Paperclip را ببندید. بستن تب مرورگر کافی نیست.",
        "source": "انتخاب پوشهٔ پشتیبان (پوشهٔ حاوی فایل مشخصات پشتیبان)",
        "target": "انتخاب پوشهٔ مقصد جدید یا خالی",
        "backup_to": "انتخاب پوشه‌ای برای ساخت نسخهٔ پشتیبان",
        "confirm": "بررسی و تأیید", "start": "مسیرها را بررسی کنید و سپس ادامه دهید.",
        "source_label": "مبدأ", "target_label": "مقصد", "no_source": "نصب تازه",
        "move_hint": "داده‌های مبدأ حذف نمی‌شوند. میز کار در اجرای بعدی از مسیر تازه استفاده می‌کند.",
        "backup_hint": "یک پوشهٔ پشتیبان خصوصی ساخته می‌شود و مسیر فعال تغییر نمی‌کند. برای محافظت در برابر خرابی دیسک، دیسک دیگری انتخاب کنید.",
        "restore_hint": "داده‌های فعلی باقی می‌مانند. میز کار در اجرای بعدی نسخهٔ بازیابی‌شده را باز می‌کند؛ ممکن است لازم باشد کلیدها را دوباره وارد کنید.",
        "not_ready": "ابتدا یک پوشهٔ داده انتخاب کنید تا بتوانید پشتیبان بگیرید.",
        "running": "Team Desk یا Paperclip هنوز باز است یا بسته بودن آن تأیید نشد. هر دو پنجرهٔ ترمینال را ببندید و دوباره تلاش کنید.",
        "busy": "در حال بررسی و کپی داده‌ها. این پنجره را باز نگه دارید.",
        "success": "عملیات کامل شد", "restart": "برای استفاده از مسیر جدید، میز کار را دوباره باز کنید.",
        "failed": "عملیات کامل نشد",
        "unchanged": "مسیر فعال تغییر نکرد.",
        "activation": "کپی ساخته شد، ولی مسیر فعال ذخیره نشد. داده‌های قبلی همچنان در دسترس‌اند.",
        "broken": "پوشهٔ فعلی در دسترس یا آماده نیست. مسیر اصلی را دوباره وصل کنید یا پشتیبان را بازیابی کنید.",
        "operation_busy": "یک پنجرهٔ مدیریت داده از قبل باز است.",
        "different_root": "این نشست از پوشهٔ ذخیره‌سازی دیگری استفاده می‌کند. این پنجره را ببندید و برای مدیریت پوشهٔ ذخیره‌شده manage-storage.cmd را اجرا کنید.",
        "language": "English",
    },
}


class CloseApplications(RuntimeError):
    pass


class ActivationFailed(RuntimeError):
    pass


class DashboardProcess:
    """Retain the original process handle, avoiding PID-reuse ambiguity."""
    def __init__(self, pid=None):
        self.handle = None
        if pid is None:
            return
        if not 0 < pid <= 0xFFFFFFFF:
            raise ValueError("Invalid Team Desk process ID.")
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        self.kernel.OpenProcess.restype = wintypes.HANDLE
        self.kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        self.kernel.WaitForSingleObject.restype = wintypes.DWORD
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.handle = self.kernel.OpenProcess(0x00100000, False, pid)
        if not self.handle and ctypes.get_last_error() != 87:
            raise CloseApplications()

    def running(self):
        return bool(self.handle and self.kernel.WaitForSingleObject(self.handle, 0) != 0)

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def saved_path():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, kind = winreg.QueryValueEx(key, storage.VAR)
            return (os.path.expandvars(value) if kind == winreg.REG_EXPAND_SZ else value).strip()
    except FileNotFoundError:
        return os.getenv(storage.VAR, "").strip()


def matches_dashboard_root(expected):
    """Block browser sessions whose root differs from the native manager's target."""
    try:
        selected = saved_path()
        if not expected:
            return not selected
        return bool(selected and storage.physical_location(expected) == storage.physical_location(selected))
    except (ValueError, OSError, TypeError, AttributeError):
        return False


def save_path(path):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", access=winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as key:
        expected = os.fspath(path)
        winreg.SetValueEx(key, storage.VAR, 0, winreg.REG_SZ, expected)
        actual, kind = winreg.QueryValueEx(key, storage.VAR)
        if actual != expected or kind != winreg.REG_SZ:
            raise OSError("The saved data folder could not be confirmed.")
    # Registry persistence is sufficient. Explorer refresh is best effort.
    try:
        notify = ctypes.windll.user32.SendMessageTimeoutW
        notify.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR,
                           wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t))
        result = ctypes.c_size_t()
        notify(0xFFFF, 0x001A, 0, "Environment", 0x0002, 500, ctypes.byref(result))
    except (AttributeError, OSError):
        pass


def legacy_path():
    return Path(os.getenv("PAPERCLIP_HOME") or Path.home() / ".paperclip").resolve()


def legacy_available(home):
    return any((home / "instances").glob("*/config.json")) or (storage.DASHBOARD / "state").is_dir() or (
        storage.DASHBOARD / ".env").is_file()


def active_root(value):
    if not value:
        return None
    try:
        root = storage.physical_location(value)
        return root if (root / storage.MARKER).is_file() and not storage.is_link(root / storage.MARKER) else None
    except (ValueError, OSError):
        return None


def configured_values(root, name):
    env_path = (root / "dashboard" if root else storage.DASHBOARD) / ".env"
    if env_path.is_file() and not storage.is_link(env_path):
        with env_path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                key, eq, value = line.partition("=")
                if eq and key.strip() == name:
                    yield value.strip().strip('"').strip("'")
    yield os.getenv(name, "")


def configured_dashboard_ports(root):
    return {8000, *(int(port) for port in configured_values(root, "DASHBOARD_PORT")
                    if port.isascii() and port.isdigit() and len(port) <= 5 and 1 <= int(port) <= 65535)}


def configured_paperclip_ports(root):
    ports = {3100}
    for value in configured_values(root, "PAPERCLIP_API_URL"):
        try:
            url = urlsplit(value)
            if url.scheme in ("http", "https") and url.hostname in ("127.0.0.1", "::1", "localhost"):
                ports.add(url.port or (443 if url.scheme == "https" else 80))
        except ValueError:
            continue
    return ports


def windows_port_available(host, port):
    if os.name != "nt" or not hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        return False
    family = socket.AF_INET6 if host == "::1" else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as check:
            check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            check.bind((host, port))
            return True
    except OSError:
        return False


def probe_local_ports(ports):
    # Do not query arbitrary hosts or forward configuration/credentials.
    refused = {errno.ECONNREFUSED, 10061, errno.EAFNOSUPPORT, 10047, errno.EADDRNOTAVAIL, 10049}
    for port in ports:
        for host in ("127.0.0.1", "::1"):
            try:
                with socket.create_connection((host, port), timeout=.35):
                    return True
            except OSError as exc:
                if exc.errno not in refused and getattr(exc, "winerror", None) not in refused:
                    # A Windows network filter may drop loopback probes instead of refusing them.
                    # Only an exclusive bind can confirm availability in that ambiguous case.
                    if not windows_port_available(host, port):
                        return True
    return False


def probe_dashboard(root):
    return probe_local_ports(configured_dashboard_ports(root))


def probe_paperclip(root):
    return probe_local_ports(configured_paperclip_ports(root))


def check_restore_idle(current, legacy, pg_ctl):
    if probe_dashboard(current) or probe_paperclip(current):
        raise CloseApplications("Close Team Desk and Paperclip before restoring.")
    for home in {root for root in (current / "paperclip" if current else None, legacy) if root is not None}:
        storage.ensure_postgres_off(home, pg_ctl)


def perform(operation, source, destination, *, current, pg_ctl, guard, activate=save_path, legacy=None):
    """File work is staged by storage_root; switching never precedes validation."""
    if guard():
        raise CloseApplications()
    destination = storage.physical_location(destination)
    if operation == "backup":
        storage.backup(current, destination, pg_ctl)
        return destination
    if operation == "restore":
        if current:
            storage.ensure_postgres_off(current / "paperclip", pg_ctl)
        storage.restore(storage.physical_location(source), destination)
    elif operation == "move":
        if current:
            storage.relocate(current, destination, pg_ctl)
        else:
            storage.setup(destination, legacy_home=legacy, pg_ctl=pg_ctl)
    else:
        raise ValueError("Unknown storage operation.")
    if guard():
        raise CloseApplications()
    try:
        activate(destination)
    except OSError as exc:
        raise ActivationFailed() from exc
    return destination


class Manager:
    def __init__(self, root, process, language, expected_root=None):
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
        self.root, self.process, self.lang = root, process, language
        self.expected_root = expected_root
        self.tk, self.ttk, self.dialog, self.msg = tk, ttk, filedialog, messagebox
        self.events = Queue()
        self.root.geometry("660x365")
        self.root.minsize(500, 365)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Escape>", lambda _event: self.close())
        self.busy = False
        self.refresh()

    @property
    def s(self):
        return TEXT[self.lang]

    def refresh(self):
        self.saved = saved_path()
        self.current = active_root(self.saved)
        for child in self.root.winfo_children():
            child.destroy()
        self.root.title("Team Desk • " + self.s["title"])
        self.root.configure(background="#f4f7fc")
        style = self.ttk.Style(self.root)
        style.configure("Desk.TFrame", background="#ffffff")
        style.configure("Desk.TLabel", background="#ffffff", foreground="#0f162c")
        style.configure("DeskMeta.TLabel", background="#ffffff", foreground="#3b4466")
        style.configure("Desk.TButton", padding=(12, 8))
        card = self.ttk.Frame(self.root, padding=(22, 16), style="Desk.TFrame")
        card.pack(fill="both", expand=True, padx=13, pady=13)
        right = self.lang == "fa"
        anchor = "e" if right else "w"
        align = "right" if right else "left"
        card.columnconfigure(0, weight=1)
        for i, (key, style_name, font) in enumerate((
            ("eyebrow", "DeskMeta.TLabel", ("Segoe UI", 9, "bold")),
            ("title", "Desk.TLabel", ("Segoe UI", 18, "bold")),
            ("intro", "DeskMeta.TLabel", ("Segoe UI", 10)),
            ("current", "Desk.TLabel", ("Segoe UI", 10, "bold")),
        )):
            label = self.ttk.Label(card, text=self.s[key], style=style_name, font=font, anchor=anchor, justify=align)
            label.grid(row=i, column=0, sticky="ew", pady=(0 if i < 3 else 10, 3))
            if i == 2:
                card.bind("<Configure>", lambda e, widget=label: widget.configure(wraplength=max(220, e.width-44)), add="+")
        field = self.ttk.Entry(card, justify="left", font=("Segoe UI", 10))
        field.insert(0, self.saved or self.s["unconfigured"])
        field.configure(state="readonly")
        field.grid(row=4, column=0, sticky="ew", pady=(0, 10))
        row = self.ttk.Frame(card, style="Desk.TFrame")
        row.grid(row=5, column=0, sticky="ew")
        self.buttons = {}
        for n, name in enumerate(("move", "backup", "restore")):
            col = 2-n if right else n
            row.columnconfigure(col, weight=1, uniform="actions")
            b = self.ttk.Button(row, text=self.s[name], command=lambda key=name: self.choose(key), style="Desk.TButton")
            b.grid(row=0, column=col, sticky="ew", padx=3)
            self.buttons[name] = b
        self.status = self.ttk.Label(card, text=self.s["broken"] if self.saved and not self.current else self.s["offline"],
                                    anchor=anchor, justify=align, style="DeskMeta.TLabel")
        self.status.grid(row=6, column=0, sticky="ew", pady=(12, 4))
        card.bind("<Configure>", lambda e: self.status.configure(wraplength=max(220, e.width-44)), add="+")
        card.rowconfigure(7, weight=1)
        self.progress = self.ttk.Progressbar(card, mode="indeterminate", takefocus=False)
        self.progress.grid(row=7, column=0, sticky="ew", pady=3)
        self.progress.grid_remove()
        footer = self.ttk.Frame(card, style="Desk.TFrame")
        footer.grid(row=8, column=0, sticky="ew", pady=(5, 0))
        side = "left" if right else "right"
        self.buttons["close"] = self.ttk.Button(footer, text=self.s["close"], command=self.close)
        self.buttons["close"].pack(side=side)
        self.buttons["language"] = self.ttk.Button(footer, text=self.s["language"], command=self.switch)
        self.buttons["language"].pack(side=side, padx=6)
        self.buttons["move"].focus_set()

    def close(self):
        if not self.busy:
            self.root.destroy()

    def switch(self):
        self.lang = "fa" if self.lang == "en" else "en"
        self.refresh()

    def choose_directory(self, title, start=None, existing=False):
        chosen = self.dialog.askdirectory(title=self.s[title], parent=self.root, mustexist=existing,
                                         initialdir=os.fspath(start or Path.home()))
        return Path(chosen) if chosen else None

    def choose(self, operation):
        if self.expected_root is not None and not matches_dashboard_root(self.expected_root):
            self.msg.showwarning(self.s["title"], self.s["different_root"], parent=self.root)
            return
        if operation == "backup" and not self.current:
            self.msg.showinfo(self.s["title"], self.s["not_ready"], parent=self.root)
            return
        if operation == "move" and self.saved and not self.current:
            self.msg.showwarning(self.s["title"], self.s["broken"], parent=self.root)
            return
        if self.process.running():
            self.msg.showwarning(self.s["title"], self.s["running"], parent=self.root)
            return
        home = legacy_path()
        legacy = home if operation == "move" and not self.current and legacy_available(home) else None
        source = self.current or legacy
        if operation == "restore":
            source = self.choose_directory("source", existing=True)
            if source is None:
                return
        destination = self.choose_directory("backup_to" if operation == "backup" else "target",
                                            self.current.parent if self.current else None,
                                            existing=operation == "backup")
        if destination is None:
            return
        if operation == "backup":
            destination /= "TeamDesk-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        try:
            storage.physical_location(destination)
        except (OSError, ValueError) as exc:
            self.failed(exc)
            return
        detail = (self.s["start"] + "\n\n" + self.s["source_label"] + ":\n" + str(source or self.s["no_source"]) +
                  "\n\n" + self.s["target_label"] + ":\n" + str(destination) + "\n\n" + self.s[operation + "_hint"])
        if not self.msg.askokcancel(self.s["confirm"], detail, default="cancel", parent=self.root):
            return
        # Read the saved setting again before touching files, even if opened by the dashboard.
        prior = self.saved
        current = self.current
        guard = lambda: (self.process.running() or saved_path() != prior
                         or probe_dashboard(current) or probe_paperclip(current))
        self.busy = True
        for button in self.buttons.values():
            button.state(["disabled"])
        self.status.configure(text=self.s["busy"])
        self.progress.grid()
        self.progress.start()

        def work():
            try:
                pg_ctl = storage.REPO / "node_modules" / "@embedded-postgres" / "windows-x64" / "native" / "bin" / "pg_ctl.exe"
                result = perform(operation, source, destination, current=current, pg_ctl=pg_ctl, guard=guard, legacy=legacy)
            except Exception as exc:
                self.events.put((False, exc))
            else:
                self.events.put((True, result))
        threading.Thread(target=work, daemon=True).start()
        self.root.after(80, self.poll, operation)

    def failed(self, exc):
        if isinstance(exc, CloseApplications):
            error = self.s["running"]
        elif isinstance(exc, ActivationFailed):
            error = self.s["activation"]
        elif isinstance(exc, storage.IncompletePostgresLayout):
            error = str(exc)
        elif isinstance(exc, OSError):
            error = exc.strerror or type(exc).__name__
        elif isinstance(exc, ValueError) and type(exc) is ValueError:
            error = str(exc)
        else:
            error = type(exc).__name__
        self.msg.showerror(self.s["failed"], error + "\n\n" + self.s["unchanged"], parent=self.root)

    def poll(self, operation):
        try:
            ok, result = self.events.get_nowait()
        except Empty:
            self.root.after(80, self.poll, operation)
            return
        self.progress.stop()
        self.busy = False
        self.refresh()
        if ok:
            detail = str(result) + ("\n\n" + self.s["restart"] if operation != "backup" else "")
            self.msg.showinfo(self.s["success"], detail, parent=self.root)
        else:
            self.failed(result)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dashboard-pid", type=int)
    cli.add_argument("--expected-root", help=argparse.SUPPRESS)
    cli.add_argument("--lang", choices=("en", "fa"), default="en")
    args = cli.parse_args()
    if os.name != "nt":
        cli.error("The native storage manager is currently available on Windows.")
    import tkinter as tk
    from tkinter import messagebox
    app = tk.Tk()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    mutex = kernel.CreateMutexW(None, False, "Local\\CyrusAsha-TeamDesk-StorageManager")
    duplicate = ctypes.get_last_error() == 183
    process = None
    try:
        if duplicate or not mutex:
            app.withdraw()
            messagebox.showwarning(TEXT[args.lang]["title"], TEXT[args.lang]["operation_busy"], parent=app)
            app.destroy()
            return
        try:
            process = DashboardProcess(args.dashboard_pid)
        except (ValueError, CloseApplications):
            app.withdraw()
            messagebox.showwarning(TEXT[args.lang]["title"], TEXT[args.lang]["running"], parent=app)
            app.destroy()
            return
        if args.expected_root is not None and not matches_dashboard_root(args.expected_root):
            app.withdraw()
            messagebox.showwarning(TEXT[args.lang]["title"], TEXT[args.lang]["different_root"], parent=app)
            app.destroy()
            return
        Manager(app, process, args.lang, expected_root=args.expected_root)
        app.mainloop()
    finally:
        if process:
            process.close()
        if mutex:
            kernel.CloseHandle(mutex)


if __name__ == "__main__":
    main()
