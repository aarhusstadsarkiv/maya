"""Update verified crawler address ranges."""

import click
import httpx2

from maya.commands.jobs import scheduled_job


@click.command(name="update-crawler-ips", help="Refresh configured record crawler IP ranges.")
@click.argument("base_dir")
def update_crawler_ips(base_dir: str):
    with scheduled_job(base_dir, "update-crawler-ips") as stats:
        from maya.core.dynamic_settings import settings
        from maya.core.logging import get_custom_log
        from maya.core.trusted_crawlers import crawler_names, update_ranges

        log = get_custom_log("cron")
        stats.update(updated=0, networks=0)
        for name in crawler_names(settings["record_challenge_trusted_crawlers"]):
            try:
                count = update_ranges(name)
                stats["updated"] += 1
                stats["networks"] += count
                log.info("Updated %s: %d networks", name, count)
            except (httpx2.HTTPError, OSError, ValueError):
                stats["failed"] += 1
                log.exception("Could not update %s", name)
