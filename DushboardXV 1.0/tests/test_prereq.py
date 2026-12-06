from app import prereq
from app.prereq import WEBVIEW2_GUID


class Reg:
    def __init__(self, values):
        self.values = values

    def get(self, root, path, name):
        return self.values.get((root, path, name))


WV_KEY = ("HKLM", rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}", "pv")
NET_KEY = ("HKLM", r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release")
VC_KEY = ("HKLM", r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64", "Installed")
GOOD = {WV_KEY: "120.0.1", NET_KEY: 528040}


def keys(problems):
    return [p.key for p in problems]


def test_all_present():
    assert prereq.check(Reg(GOOD), build=22631, is_windows=True) == []


def test_missing_webview2_and_dotnet():
    assert keys(prereq.check(Reg({}), build=19045, is_windows=True)) == ["webview2", "dotnet"]


def test_webview2_zero_version_counts_as_missing():
    assert "webview2" in keys(prereq.check(Reg({**GOOD, WV_KEY: "0.0.0.0"}), build=19045, is_windows=True))


def test_per_user_webview2_is_found():
    user_key = ("HKCU", rf"Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}", "pv")
    assert prereq.check(Reg({user_key: "119.0", NET_KEY: 528040}), build=19045, is_windows=True) == []


def test_old_windows():
    assert keys(prereq.check(Reg(GOOD), build=9600, is_windows=True)) == ["os"]


def test_not_windows_skips_checks():
    assert prereq.check(is_windows=False) == [] and prereq.soft_problems(is_windows=False) == []


def test_vc_is_soft():
    assert keys(prereq.soft_problems(Reg({}), is_windows=True)) == ["vc"]
    assert prereq.soft_problems(Reg({VC_KEY: 1}), is_windows=True) == []


def test_diagnose():
    assert keys(prereq.diagnose_exception(OSError("VCRUNTIME140.dll not found"))) == ["vc"]
    assert keys(prereq.diagnose_exception(Exception("WebView2 runtime not found"))) == ["webview2"]
    assert keys(prereq.diagnose_exception(ImportError("DLL load failed while importing x"), [prereq.P_VC])) == ["vc"]
    assert keys(prereq.diagnose_exception(RuntimeError("Failed to resolve Python.Runtime.Loader"))) == ["dotnet"]
    assert prereq.diagnose_exception(ValueError("что-то своё")) == []


def test_message_contains_name_and_official_link():
    msg = prereq.format_message([prereq.P_VC], r"C:\logs\app.log")
    assert "Visual C++" in msg and "https://aka.ms/vc14/vc_redist.x64.exe" in msg and "app.log" in msg
    assert "Скачайте и установите" in msg and "запустите программу снова" in msg


def test_message_for_unknown_error_has_no_link():
    msg = prereq.format_message([], "log.txt", "ValueError: x")
    assert "http" not in msg and "разработчику" in msg and "ValueError" in msg
