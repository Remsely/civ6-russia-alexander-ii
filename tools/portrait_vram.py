"""Opt-in Windows DXGI local memory sampling for a single background Blender PID."""
import ctypes as c
import os
import sys
import threading
import time
import uuid

P = c.c_void_p
U = c.c_uint


def call(obj, index, args, *values):
    # COM vtable slots from dxgi.h and dxgi1_4.h. All calls use the Windows ABI.
    fn = c.cast(obj, c.POINTER(c.POINTER(P)))[0][index]
    result = c.WINFUNCTYPE(c.c_long, P, *args)(fn)(obj, *values)
    if result < 0:
        raise OSError(hex(result & 0xffffffff))


def guid(text):
    return c.create_string_buffer(uuid.UUID(text).bytes_le)


def adapters():
    factory = P()
    dxgi = c.WinDLL("dxgi.dll", winmode=0x800)
    result = dxgi.CreateDXGIFactory1(guid("770aae78-f26f-4dba-a829-253c83d1b387"), c.byref(factory))
    if result:
        raise OSError(hex(result & 0xffffffff))
    try:
        for i in range(16):
            raw = P()
            try:
                call(factory, 12, [U, P], i, c.byref(raw))  # EnumAdapters1
            except OSError as err:
                if str(err) == "0x887a0002":  # DXGI_ERROR_NOT_FOUND
                    break
                raise
            try:
                desc = c.create_string_buffer(512)
                call(raw, 10, [P], desc)  # GetDesc1
                name = c.wstring_at(desc, 128).split("\0")[0]
                if name.startswith("Microsoft"):
                    continue
                adapter = P()
                call(raw, 0, [P, P], guid("645967a4-1392-4310-a798-8053ce3e93fd"), c.byref(adapter))
                yield name, adapter
            finally:
                call(raw, 2, [])
    finally:
        call(factory, 2, [])


def usage(adapter):
    values = (c.c_uint64 * 4)()
    call(adapter, 14, [U, U, P], 0, 0, values)  # QueryVideoMemoryInfo, local segment
    return values[1]


def sample(stop, ready):
    # This thread owns the COM interfaces. It never calls Blender's Python API.
    devices = []
    try:
        devices.extend(adapters())
        if not devices:
            raise OSError("no hardware adapter")
        peaks = [0] * len(devices)
        count = gap = 0
        last = time.monotonic()
        while True:
            done = stop.is_set()
            now = time.monotonic()
            gap = max(gap, now-last)
            last = now
            for i, (_, adapter) in enumerate(devices):
                peaks[i] = max(peaks[i], usage(adapter))
            count += 1
            ready.set()
            if done:
                break
            stop.wait(.05)
        for (name, _), peak in zip(devices, peaks):
            print(f"DXGI pid={os.getpid()} {name} local peak={peak} bytes "
                  f"samples={count} max_gap_ms={gap*1000:.1f}", flush=True)
    except Exception as error:
        print(f"DXGI unavailable: {error}", flush=True)
    finally:
        ready.set()
        for _, adapter in devices:
            call(adapter, 2, [])


def instrument(cmd):
    # Only insert scripts before Blender's argument delimiter. Keep sys.argv[-1] intact.
    split = cmd.index("--")
    start = cmd.index("--disable-autoexec") + 1
    script = ["--python", os.path.abspath(__file__)]
    return [*cmd[:start], *script, *cmd[start:split], *script, *cmd[split:]]


if __name__ == "__main__":
    key = "_portrait_dxgi"
    if hasattr(sys, key):
        stop, thread = getattr(sys, key)
        stop.set()
        thread.join()
        delattr(sys, key)
    else:
        stop, ready = threading.Event(), threading.Event()
        thread = threading.Thread(target=sample, args=(stop, ready), daemon=True)
        setattr(sys, key, (stop, thread))
        thread.start()
        ready.wait(5)
