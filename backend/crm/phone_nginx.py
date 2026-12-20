"""Put the phone nginx site in place after a release becomes current.

The deploy account may reload nginx only through the installer that lives in
the active release. An older receive script can skip that step, and then
iPhone Safari loads cabinet files through the application and sometimes gets
no response at all.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

INSTALLER = Path("/opt/ritual-crm-actions/live/current/deploy/install-nginx-site.sh")
LOCK = Path("/tmp/ritual-crm-nginx-install.lock")


def ensure_phone_nginx(installer=INSTALLER, runner=subprocess.run):
    if settings.DEBUG or not settings.SERVE_FRONTEND:
        return False
    if any(arg == "test" for arg in sys.argv):
        return False
    if os.environ.get("RITUAL_SKIP_NGINX_INSTALL") == "1":
        return False
    if not installer.is_file():
        return False

    lock_handle = None
    try:
        lock_handle = open(LOCK, "a+", encoding="utf-8")
        import fcntl

        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if lock_handle is not None:
            lock_handle.close()
        return False

    try:
        completed = runner(
            ["sudo", "-n", "/usr/bin/bash", str(installer)],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.exception("Не удалось включить раздачу кабинета через nginx.")
        return False
    finally:
        try:
            import fcntl

            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)
        finally:
            lock_handle.close()

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        logger.error("Nginx не переключён на прямую раздачу кабинета. %s", detail)
        return False
    logger.info("Nginx отдаёт скрипты кабинета напрямую.")
    return True
