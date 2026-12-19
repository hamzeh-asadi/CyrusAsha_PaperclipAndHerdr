// Owns one dashboard process, not its descendants or any service it connects to.
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace TeamDesk.Windows
{
    public static class DashboardOwner
    {
        private const uint KillOnJobClose = 0x2000, SilentBreakawayOK = 0x1000;
        private const uint CreateSuspended = 0x4, WaitDone = 0, WaitTimeout = 258;
        private const uint CtrlC = 0, CtrlBreak = 1, Interrupted = 130;

        [StructLayout(LayoutKind.Sequential)]
        private struct BasicLimit
        {
            public long PerProcessUserTimeLimit, PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass, SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct IoCounters
        {
            public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount;
            public ulong ReadTransferCount, WriteTransferCount, OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct ExtendedLimit
        {
            public BasicLimit BasicLimitInformation;
            public IoCounters IoInfo;
            public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct StartupInfo
        {
            public uint cb;
            public string reserved, desktop, title;
            public uint x, y, xSize, ySize, xCountChars, yCountChars, fillAttribute, flags;
            public ushort showWindow, reservedBytes;
            public IntPtr reserved2, stdin, stdout, stderr;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct ProcessInformation
        {
            public IntPtr process, thread;
            public uint processId, threadId;
        }

        private delegate bool ConsoleHandler(uint signal);

        [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateJobObject(IntPtr attributes, string name);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool SetInformationJobObject(IntPtr job, int infoClass, ref ExtendedLimit info, uint length);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool TerminateJobObject(IntPtr job, uint code);
        [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool CreateProcess(string application, StringBuilder commandLine, IntPtr processSecurity,
            IntPtr threadSecurity, bool inheritHandles, uint flags, IntPtr environment, string workingDirectory,
            ref StartupInfo startupInfo, out ProcessInformation processInfo);
        [DllImport("kernel32", SetLastError = true)]
        private static extern uint ResumeThread(IntPtr thread);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool TerminateProcess(IntPtr process, uint code);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool GetExitCodeProcess(IntPtr process, out uint code);
        [DllImport("kernel32", SetLastError = true)]
        private static extern uint WaitForSingleObject(IntPtr handle, uint milliseconds);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr handle);
        [DllImport("kernel32", SetLastError = true)]
        private static extern bool SetConsoleCtrlHandler(ConsoleHandler handler, bool add);

        private static Exception Failed(string action)
        {
            return new Win32Exception(Marshal.GetLastWin32Error(), action);
        }

        private static string Quote(string value)
        {
            StringBuilder result = new StringBuilder("\"");
            int slashes = 0;
            foreach (char ch in value)
            {
                if (ch == '\\') { slashes++; continue; }
                if (ch == '"') result.Append('\\', slashes + 1);
                result.Append('\\', slashes);
                slashes = 0;
                result.Append(ch);
            }
            result.Append('\\', slashes * 2);
            return result.Append('"').ToString();
        }

        public static int Run(string executable, string appFile, string workingDirectory, bool openBrowser)
        {
            IntPtr job = CreateJobObject(IntPtr.Zero, null);
            if (job == IntPtr.Zero) throw Failed("Could not create dashboard process guard.");
            ProcessInformation child = new ProcessInformation();
            bool guarded = false;
            int interrupted = 0;
            // Child shares this console, so Python gets the original Ctrl+C as
            // well. If it cannot drain, the guard stops only the dashboard.
            ConsoleHandler handler = delegate(uint signal)
            {
                if (signal != CtrlC && signal != CtrlBreak) return false;
                Interlocked.Exchange(ref interrupted, 1);
                return true;
            };
            bool handlerSet = SetConsoleCtrlHandler(handler, true);
            try
            {
                ExtendedLimit limits = new ExtendedLimit();
                // Automatic breakaway applies to the dashboard's future descendants.
                // Browser and already-running services are never enrolled in this job.
                limits.BasicLimitInformation.LimitFlags = KillOnJobClose | SilentBreakawayOK;
                if (!SetInformationJobObject(job, 9, ref limits, (uint)Marshal.SizeOf(typeof(ExtendedLimit))))
                    throw Failed("Could not configure dashboard process guard.");
                if (Thread.VolatileRead(ref interrupted) != 0) return (int)Interrupted;
                StartupInfo si = new StartupInfo();
                si.cb = (uint)Marshal.SizeOf(typeof(StartupInfo));
                StringBuilder command = new StringBuilder(Quote(executable) + " " + Quote(appFile));
                if (openBrowser) command.Append(" --open-browser");
                if (!CreateProcess(executable, command, IntPtr.Zero, IntPtr.Zero, false, CreateSuspended, IntPtr.Zero,
                                   workingDirectory, ref si, out child))
                    throw Failed("Could not start the dashboard.");
                if (!AssignProcessToJobObject(job, child.process))
                    throw Failed("Dashboard could not be placed under the launcher guard. It was not started.");
                guarded = true;
                if (Thread.VolatileRead(ref interrupted) != 0) return (int)Interrupted;
                if (ResumeThread(child.thread) == UInt32.MaxValue)
                    throw Failed("Could not resume the dashboard process.");
                while (true)
                {
                    uint status = WaitForSingleObject(child.process, 150);
                    if (status != WaitDone && status != WaitTimeout) throw Failed("Dashboard process could not be monitored.");
                    if (Thread.VolatileRead(ref interrupted) != 0)
                    {
                        if (status != WaitDone && WaitForSingleObject(child.process, 3500) != WaitDone)
                        {
                            TerminateJobObject(job, Interrupted);
                            WaitForSingleObject(child.process, 1000);
                        }
                        return (int)Interrupted; // never treat a concurrent Ctrl+C as a restart request
                    }
                    if (status == WaitDone)
                    {
                        uint code;
                        if (!GetExitCodeProcess(child.process, out code)) throw Failed("Could not read dashboard exit code.");
                        return unchecked((int)code);
                    }
                }
            }
            finally
            {
                // Unassigned child is still suspended, and the handle belongs to this invocation.
                if (!guarded && child.process != IntPtr.Zero) TerminateProcess(child.process, 1);
                CloseHandle(job); // guaranteed kill of any still-running assigned dashboard on early exit
                if (child.thread != IntPtr.Zero) CloseHandle(child.thread);
                if (child.process != IntPtr.Zero) CloseHandle(child.process);
                if (handlerSet) SetConsoleCtrlHandler(handler, false);
                GC.KeepAlive(handler);
            }
        }
    }
}
