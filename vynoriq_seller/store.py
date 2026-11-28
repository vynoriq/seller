"""Where Vynoriq Seller keeps its files on this computer, and how the Amazon keys are protected.

Keys never leave the machine and are never sent back to the browser. On Windows they are locked with DPAPI
(only this Windows user can unlock them); elsewhere the file is readable by the current user only.
Set VYNORIQ_SELLER_HOME to use another folder.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
from pathlib import Path


def home() -> Path:
    env = os.environ.get('VYNORIQ_SELLER_HOME')
    if env:
        p = Path(env)
    elif os.name == 'nt':
        p = Path(os.environ.get('APPDATA') or Path.home()) / 'VynoriqSeller'
    elif sys.platform == 'darwin':
        p = Path.home() / 'Library' / 'Application Support' / 'VynoriqSeller'
    else:
        p = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'vynoriq-seller'
    p.mkdir(parents=True, exist_ok=True)
    return p


def load(name: str, default):
    try:
        return json.loads((home() / name).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def save(name: str, data) -> None:
    """Write atomically so a crash never leaves half a file."""
    path = home() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.tmp-')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _dpapi(value: bytes, protect: bool) -> bytes:
    """Windows current-user DPAPI, without a machine-wide key or a prompt."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    raw = ctypes.create_string_buffer(value, len(value))
    src = Blob(len(value), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte)))
    out = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError('Windows could not protect or unlock the Amazon keys.')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def load_secrets() -> dict:
    d = load('secrets.json', {})
    try:
        raw = base64.b64decode(d.get('value') or '')
        if d.get('protection') == 'windows-dpapi-user':
            raw = _dpapi(raw, False)
        return json.loads(raw.decode('utf-8')) if raw else {}
    except (ValueError, OSError):
        return {}


def save_secrets(sec: dict) -> str:
    raw, prot = json.dumps(sec).encode('utf-8'), 'none'
    if os.name == 'nt':
        try:
            raw, prot = _dpapi(raw, True), 'windows-dpapi-user'
        except OSError:
            prot = 'none'
    save('secrets.json', {'protection': prot, 'value': base64.b64encode(raw).decode()})
    if os.name != 'nt':
        try:
            os.chmod(home() / 'secrets.json', 0o600)
        except OSError:
            pass
    return prot
