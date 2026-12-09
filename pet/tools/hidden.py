"""在独立的隐藏桌面里跑一个测试：不抢用户焦点，用户的键鼠也碰不到它。用法：hidden.py <脚本> [参数…]"""
import ctypes
import subprocess
import sys
from ctypes import wintypes

u = ctypes.WinDLL("user32", use_last_error=True)
k = ctypes.WinDLL("kernel32", use_last_error=True)
u.CreateDesktopW.restype = ctypes.c_void_p


class SI(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("r", wintypes.LPWSTR), ("desk", wintypes.LPWSTR), ("title", wintypes.LPWSTR)] + [
        (n, wintypes.DWORD) for n in ("x", "y", "w", "h", "cx", "cy", "fill", "flags")] + [
        ("show", wintypes.WORD), ("cb2", wintypes.WORD), ("r2", ctypes.c_void_p),
        ("i", wintypes.HANDLE), ("o", wintypes.HANDLE), ("e", wintypes.HANDLE)]


class PI(ctypes.Structure):
    _fields_ = [("p", wintypes.HANDLE), ("t", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


if not u.CreateDesktopW("BigBlueFishPetTest", None, None, 0, 0x1FF, None):
    sys.exit(f"建不了桌面 {ctypes.get_last_error()}")
si, pi = SI(), PI()
si.cb, si.desk, si.flags = ctypes.sizeof(SI), "BigBlueFishPetTest", 0x100
for n, f in (("i", -10), ("o", -11), ("e", -12)):
    k.GetStdHandle.restype = wintypes.HANDLE
    h = k.GetStdHandle(f)
    k.SetHandleInformation(wintypes.HANDLE(h), 1, 1)
    setattr(si, n, h)
cmd = ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, *sys.argv[1:]]))
if not k.CreateProcessW(None, cmd, None, None, True, 0, None, None, ctypes.byref(si), ctypes.byref(pi)):
    sys.exit(f"启动失败 {ctypes.get_last_error()}")
r = k.WaitForSingleObject(pi.p, 200_000)
if r:
    subprocess.run(["taskkill", "/PID", str(pi.pid), "/T", "/F"], capture_output=True)
    sys.exit("超时")
code = wintypes.DWORD()
k.GetExitCodeProcess(pi.p, ctypes.byref(code))
sys.exit(code.value)
