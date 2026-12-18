"""Statement passwords live in macOS Keychain (service 'expense-automation')."""
import os
import getpass
import subprocess

SERVICE = os.environ.get("EXPENSES_KEYCHAIN_SERVICE", "expense-automation")  # override for testing


def keychain_password(kind: str):
    r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", kind, "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def open_with_password(parser, kind, path):
    """Try: no password -> Keychain -> ask once."""
    for pw in (None, keychain_password(kind)):
        try:
            return parser(path, pw)
        except Exception as e:
            if "password" not in repr(e).lower():
                raise
    return parser(path, getpass.getpass(f"{kind} password (not in Keychain yet; not stored): "))
