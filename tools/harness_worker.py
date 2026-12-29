"""Windows-only job limits for the portrait harness. No external dependencies."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
import subprocess
import sys
import threading

LIMIT_GIB = 10
kernel = c.WinDLL("kernel32", use_last_error=True)
kernel.CreateJobObjectW.restype = w.HANDLE
kernel.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
kernel.CloseHandle.argtypes = [w.HANDLE]
kernel.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
kernel.QueryInformationJobObject.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD, w.LPVOID]
kernel.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]


class Limits(c.Structure):
    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, including BASIC_LIMIT and IO_COUNTERS.
    _fields_ = [
        ("time", c.c_int64 * 2), ("flags", w.DWORD), ("working_set", c.c_size_t * 2),
        ("active", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD * 2),
        ("io", c.c_uint64 * 6), ("process_limit", c.c_size_t), ("job_limit", c.c_size_t),
        ("peak_process", c.c_size_t), ("peak_job", c.c_size_t),
    ]


def require(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


@contextmanager
def job(name, limit=LIMIT_GIB << 30):
    """The named job itself reserves one slot across worktrees in this Windows session."""
    c.set_last_error(0)
    handle = kernel.CreateJobObjectW(None, name)
    require(handle)
    try:
        if c.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            raise ValueError("Blender worker busy")
        limits = Limits()
        limits.flags = 0x2000 | 0x200  # KILL_ON_JOB_CLOSE | JOB_MEMORY
        limits.job_limit = limit
        require(kernel.SetInformationJobObject(handle, 9, c.byref(limits), c.sizeof(limits)))
        yield handle
    finally:
        kernel.CloseHandle(handle)


def run(handle, cmd, log, cwd, timeout=900, *, label="Blender"):
    # Gate startup so even the first Blender allocation belongs to the job.
    with log.open("wb") as stream, subprocess.Popen(
            [sys.executable, "-I", "-B", __file__, *cmd], cwd=cwd,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            require(kernel.AssignProcessToJobObject(handle, int(proc._handle)))
        except BaseException:
            proc.kill()
            raise
        # The controller alone owns the log. Drain the pipe until the last writer exits.
        errors = []

        def drain():
            try:
                while chunk := proc.stderr.read1(65536):
                    stream.write(chunk)
                    stream.flush()
            except OSError as exc:
                errors.append(exc)
                proc.stderr.close()

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        try:
            proc.stdin.write(b"go")
            proc.stdin.close()
            proc.wait(timeout=timeout)
        finally:
            # Descendants can outlive the launcher, even after a successful return.
            require(kernel.TerminateJobObject(handle, 1))
            reader.join()
        if errors:
            raise errors[0]
        output = proc.stdout.read()
        info = Limits()
        require(kernel.QueryInformationJobObject(handle, 9, c.byref(info), c.sizeof(info), None))
        peak = round(info.peak_job / 2**20)
        limit = info.job_limit // 2**20
        stream.write(f"\nWindows reported peak job charge {peak} MiB / {limit} MiB\n".encode())
        if proc.returncode:
            raise ValueError(f"{label} failed ({proc.returncode}), reported peak/limit {peak}/{limit} MiB. See {log}")
        return int(output)


if __name__ == "__main__":
    if sys.stdin.buffer.read() != b"go":
        sys.exit(2)
    with subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, stdout=sys.stderr) as child:
        if code := child.wait():
            sys.exit(code)
        # PROCESS_MEMORY_COUNTERS starts with two DWORDs and PeakWorkingSetSize.
        memory = (c.c_uint64 * 10)()
        require(c.windll.psapi.GetProcessMemoryInfo(
            w.HANDLE(int(child._handle)), c.byref(memory), c.sizeof(memory)))
        print(round(memory[1] / 2**20))
