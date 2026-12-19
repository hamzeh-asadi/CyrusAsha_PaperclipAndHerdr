"""Windows-only console shutdown regression; no production processes are queried or opened."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


REPO = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Windows Job/console test")
class DashboardOwnership(unittest.TestCase):
    def test_console_ctrl_c_closes_even_an_unresponsive_dashboard(self):
        self.exercise(control_c=True)

    def test_owner_termination_closes_dashboard_but_not_its_descendant(self):
        self.exercise(control_c=False)

    def exercise(self, control_c):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        SYNCHRONIZE = 0x100000
        PROCESS_TERMINATE = 1
        with tempfile.TemporaryDirectory(prefix="desk owner test ") as folder:
            root = Path(folder)
            launcher = root / "launcher.ps1"
            child_script = root / "fixture dashboard.py"
            ready = root / "fixture.json"
            cs = str(REPO / "scripts" / "windows-services.ps1").replace("'", "''")
            launcher.write_text(
                "$ErrorActionPreference='Stop'\n"
                f". '{cs}'\n"
                "exit (Invoke-DeskDashboardChild -Python $env:DESK_FIXTURE_PYTHON "
                "-AppFile $env:DESK_FIXTURE_APP)\n",
                encoding="utf-8-sig",
            )
            child_script.write_text(
                "import ctypes, json, os, subprocess, sys, time\n"
                "from pathlib import Path\n"
                "ctypes.windll.kernel32.SetConsoleCtrlHandler(None, True)\n"
                "descendant=subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(45)'], "
                "creationflags=subprocess.DETACHED_PROCESS|subprocess.CREATE_NEW_PROCESS_GROUP)\n"
                "p=Path(os.environ['DESK_FIXTURE_READY'])\n"
                "tmp=p.with_suffix('.tmp')\n"
                "tmp.write_text(json.dumps({'child':os.getpid(),'descendant':descendant.pid}))\n"
                "tmp.replace(p)\n"
                "time.sleep(45)\n",
                encoding="utf-8",
            )
            env = {**os.environ, "DESK_FIXTURE_APP": str(child_script),
                   "DESK_FIXTURE_PYTHON": sys.executable, "DESK_FIXTURE_READY": str(ready)}
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = subprocess.SW_HIDE
            ps = str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe")
            owner = subprocess.Popen([ps, "-NoProfile", "-NonInteractive", "-File", str(launcher)], env=env,
                                     cwd=REPO, creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup)
            child_handle = descendant_handle = None
            try:
                deadline = time.monotonic() + 25
                while not ready.is_file() and time.monotonic() < deadline and owner.poll() is None:
                    time.sleep(.05)
                self.assertTrue(ready.is_file(), "fixture dashboard did not finish startup")
                info = json.loads(ready.read_text(encoding="utf-8"))
                child_handle = k32.OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE, False, info["child"])
                descendant_handle = k32.OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE, False, info["descendant"])
                self.assertTrue(child_handle and descendant_handle)
                if control_c:
                    # A helper attaches only to the newly created fixture console.
                    # Refuse group-wide Ctrl+C unless every attached PID is ours.
                    sender = '''
import ctypes, os, sys
k=ctypes.WinDLL("kernel32", use_last_error=True)
k.FreeConsole()
owner=int(sys.argv[1]); child=int(sys.argv[2])
assert k.AttachConsole(owner), ("could not attach to the fixture console", ctypes.get_last_error())
try:
    ids=(ctypes.c_uint32*16)()
    count=k.GetConsoleProcessList(ids,16)
    actual=set(ids[:count])
    assert 0<count<=16 and owner in actual and child in actual
    assert actual<=set((owner,child,os.getpid())), actual
    assert k.SetConsoleCtrlHandler(None,True)
    assert k.GenerateConsoleCtrlEvent(0,0), "failed to signal fixture"
finally:
    k.FreeConsole()
'''
                    sent = subprocess.run([sys.executable, "-c", sender, str(owner.pid), str(info["child"])],
                                          creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True,
                                          text=True, timeout=8)
                    self.assertEqual(sent.returncode, 0, sent.stderr)
                    self.assertEqual(owner.wait(timeout=12), 130)
                else:
                    owner.terminate()
                    owner.wait(timeout=10)
                self.assertEqual(k32.WaitForSingleObject(child_handle, 6000), 0,
                                 "owner lost the exact guarded dashboard")
                self.assertEqual(k32.WaitForSingleObject(descendant_handle, 0), 258,
                                 "unrelated descendant was incorrectly killed")
            finally:
                if owner.poll() is None:
                    owner.terminate()
                    owner.wait(timeout=10)
                for handle in (child_handle, descendant_handle):
                    if handle:
                        if k32.WaitForSingleObject(handle, 0) == 258:
                            # Exact handles for synthetic processes created by this fixture only.
                            k32.TerminateProcess(handle, 1)
                            k32.WaitForSingleObject(handle, 3000)
                        k32.CloseHandle(handle)


if __name__ == "__main__":
    unittest.main()
