"""Credential management for VARRD.

Auth flow:
1. First API call with no auth -> server auto-creates anonymous agent -> returns JWT
2. Client saves JWT to ~/.varrd/credentials
3. Subsequent calls use stored JWT
4. If user has an API key, they pass it to VARRD(api_key="...")
"""

import json
import os
import secrets
from pathlib import Path

CREDENTIALS_DIR = Path.home() / ".varrd"
CREDENTIALS_FILE = CREDENTIALS_DIR / "credentials"


class CredentialsError(Exception):
    """The credentials file is there, but no token can be read from it."""


def _cannot_read(why: str) -> str:
    return (f"The saved VARRD token in {CREDENTIALS_FILE} could not be read ({why}), so nothing was sent. "
            "To sign in with a key instead, set VARRD_API_KEY. "
            "To start again, move that file away (it may hold the only copy of your passkey) "
            "or remove it with: varrd auth clear")


def get_credentials() -> dict | None:
    """Load stored credentials from ~/.varrd/credentials.

    Returns dict with 'token' and optionally 'passkey', or None when there is no file.

    A file that is there but cannot be read, or holds no token, raises CredentialsError.
    It is not taken for "no credentials": the next call would then go out as a stranger,
    the server would start a new account, and that account's token would overwrite this one.
    """
    try:
        text = CREDENTIALS_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:  # no permission, not a file, not text
        raise CredentialsError(_cannot_read(type(e).__name__)) from None
    try:
        data = json.loads(text)
    except ValueError:
        raise CredentialsError(_cannot_read("it is not JSON")) from None
    if not isinstance(data, dict) or not isinstance(data.get("token"), str) or not data["token"]:
        raise CredentialsError(_cannot_read("it holds no token"))
    return data


def save_credentials(token: str, passkey: str | None = None):
    """Save JWT (and optional passkey) to ~/.varrd/credentials, for this user's eyes only.

    The file is written under another name, created private (mode 0600), and then moved into
    place. So the token is never in a file others can read, not even for a moment, and that
    does not depend on a later permission change working. A crash leaves the old file or the
    new one, never half of one. (File modes are a Unix thing. On Windows the file has the
    permissions of the folder it is in, inside the user's own profile.)

    Raises OSError when the folder or the file cannot be written.
    """
    data = {"token": token}
    if passkey:
        data["passkey"] = passkey
    CREDENTIALS_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        CREDENTIALS_DIR.chmod(0o700)  # a folder that an earlier version made
    except OSError:
        pass
    # Made here and not by tempfile.mkstemp: on Windows that helper takes "permission denied" for
    # "this name is taken" and tries another name, some two billion times, in a folder that lets
    # nobody make a file. Here it is one name of 64 random bits and one try: a refusal is an error at once.
    tmp = CREDENTIALS_DIR / f".credentials-{secrets.token_hex(8)}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, CREDENTIALS_FILE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def clear_credentials():
    """Delete stored credentials, and any work file that a save cut short left beside them.

    Raises OSError when what is there cannot be removed as a file (a folder, another user's file).
    """
    try:
        CREDENTIALS_FILE.unlink()
    except FileNotFoundError:
        pass
    for work in list(CREDENTIALS_DIR.glob(".credentials-*")):
        work.unlink(missing_ok=True)


def get_token() -> str | None:
    """Get just the JWT token, checking env var first then stored credentials."""
    # 1. Environment variable
    env_key = os.environ.get("VARRD_API_KEY")
    if env_key:
        return env_key

    # 2. Stored credentials
    creds = get_credentials()
    if creds:
        return creds["token"]

    return None
