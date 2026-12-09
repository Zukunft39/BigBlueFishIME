"""开机自启：只写当前用户的启动项，不要管理员权限。"""
import winreg
from pathlib import Path

from .paths import AUTOSTART_NAME

ROOT = Path(__file__).parent.parent
KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = AUTOSTART_NAME


def command() -> str:
    """启动项没有工作目录，所以指向一个自己认得路的脚本。"""
    exe = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    return f'"{exe}" "{ROOT / "run_pet.pyw"}"'


def enabled(name=NAME) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return winreg.QueryValueEx(k, name)[0] == command()
    except OSError:
        return False


def set_enabled(on: bool, name=NAME) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(k, name)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False

