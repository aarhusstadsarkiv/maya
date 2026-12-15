"""Non-blocking per-site job locks and one final summary per invocation."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import monotonic

import click
import portalocker

from maya.commands.common import logger, select_site


@contextmanager
def scheduled_job(base_dir: str, name: str) -> Iterator[dict[str, int]]:
    site = Path(select_site(base_dir))
    log = logger
    started = monotonic()
    stats = {"failed": 0}
    status = "failed"
    try:
        from maya.core.logging import get_custom_log

        log = get_custom_log("cron")
        locks = site / "data" / "locks"
        locks.mkdir(parents=True, exist_ok=True)
        # Keep the file in place. The OS releases its lock when the descriptor closes.
        with portalocker.Lock(locks / f"{name}.lock", mode="a", timeout=0, fail_when_locked=True):
            log.info("job=%s status=started", name)
            yield stats
            if stats["failed"]:
                raise click.ClickException(f"{name} completed with {stats['failed']} failure(s). See cron.log.")
        status = "completed"
    except portalocker.exceptions.AlreadyLocked:
        status = "locked"
        raise click.ClickException(f"{name} is already running for {site}.") from None
    except click.ClickException:
        raise
    except Exception as exc:
        log.exception("Job %s failed", name)
        raise click.ClickException(f"{name} failed: {exc}") from exc
    finally:
        if status == "failed" and not stats["failed"]:
            stats["failed"] = 1
        report = " ".join(f"{key}={value}" for key, value in stats.items())
        level = log.info if status == "completed" else log.error
        level("job=%s status=%s duration=%.3fs %s", name, status, monotonic() - started, report)
