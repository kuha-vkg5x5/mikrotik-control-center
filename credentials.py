"""Збережені підключення до роутерів: адреса, логін і (за бажанням) пароль.

Пароль шифрується засобами Windows (DPAPI): розшифрувати його може лише той самий обліковий запис Windows
на цьому ж комп'ютері. У файлі пароль у відкритому вигляді ніколи не лежить. Поза Windows шифрування
недоступне, тоді запам'ятовуються тільки адреса й логін (без пароля).
"""
import base64
import json
import os
import time

MAX_PROFILES = 50
_ENTROPY = b"MikroTikControlCenter"


# ---------- шифрування Windows (DPAPI) ----------

def dpapi_available():
    return os.name == "nt"


def _blob(data):
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf, DATA_BLOB


def _crypt(data, protect):
    import ctypes
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    src, keep1, Blob = _blob(data)
    ent, keep2, _ = _blob(_ENTROPY)
    out = Blob()
    func = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # CryptProtectData(in, descr, entropy, reserved, prompt, flags, out) / CryptUnprotectData(in, descr_out, ...)
    args = (ctypes.byref(src), None, ctypes.byref(ent), None, None, 0, ctypes.byref(out))
    if not func(*args):
        raise OSError("Не вдалося зашифрувати/розшифрувати дані (DPAPI)")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)
        del keep1, keep2


def dpapi_protect(data: bytes) -> bytes:
    return _crypt(data, True)


def dpapi_unprotect(data: bytes) -> bytes:
    return _crypt(data, False)


# ---------- сховище ----------

def _key(host, username):
    return (str(host).strip().lower(), str(username).strip())


class CredentialStore:
    def __init__(self, path, protect=None, unprotect=None):
        """protect/unprotect — функції bytes->bytes; за замовчуванням DPAPI на Windows, інакше пароль не зберігається."""
        self.path = path
        if protect is None and dpapi_available():
            protect, unprotect = dpapi_protect, dpapi_unprotect
        self._protect, self._unprotect = protect, unprotect

    @property
    def can_store_password(self):
        return self._protect is not None and self._unprotect is not None

    # --- файл ---
    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            items = data.get("profiles") if isinstance(data, dict) else None
            if not isinstance(items, list):
                return []
            return [p for p in items if isinstance(p, dict) and str(p.get("host", "")).strip()
                    and str(p.get("username", "")).strip()]
        except (OSError, ValueError):
            return []

    def _save(self, items):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"profiles": items}, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
            return True
        except OSError:
            return False

    # --- операції ---
    def list(self):
        """[{'host','username','has_password'}] — нещодавно використані першими."""
        items = sorted(self._load(), key=lambda p: p.get("last_used", 0), reverse=True)
        return [{"host": p["host"], "username": p["username"], "has_password": bool(p.get("pw"))} for p in items]

    def save(self, host, username, password=""):
        """Зберігає/оновлює підключення. Порожній пароль або відсутнє шифрування -> лише адреса й логін.
        Повертає True, якщо файл записано."""
        host, username = str(host).strip(), str(username).strip()
        if not host or not username:
            return False
        pw = ""
        if password and self.can_store_password:
            try:
                pw = base64.b64encode(self._protect(str(password).encode("utf-8"))).decode("ascii")
            except Exception:
                pw = ""
        items = [p for p in self._load() if _key(p["host"], p["username"]) != _key(host, username)]
        items.append({"host": host, "username": username, "pw": pw, "last_used": time.time()})
        items.sort(key=lambda p: p.get("last_used", 0), reverse=True)
        return self._save(items[:MAX_PROFILES])

    def get_password(self, host, username):
        """Розшифрований пароль або '' (немає, інший користувач Windows, пошкоджені дані)."""
        if not self.can_store_password:
            return ""
        for p in self._load():
            if _key(p["host"], p["username"]) == _key(host, username) and p.get("pw"):
                try:
                    return self._unprotect(base64.b64decode(p["pw"])).decode("utf-8")
                except Exception:
                    return ""
        return ""

    def has(self, host, username):
        return any(_key(p["host"], p["username"]) == _key(host, username) for p in self._load())

    def delete(self, host, username):
        items = self._load()
        rest = [p for p in items if _key(p["host"], p["username"]) != _key(host, username)]
        return len(rest) != len(items) and self._save(rest)

    def clear(self):
        """Видаляє всі збережені підключення (і паролі)."""
        if not os.path.exists(self.path):
            return True
        return self._save([])
