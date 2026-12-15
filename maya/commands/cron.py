"""Scheduled order maintenance."""

import asyncio

import click

from maya.commands.jobs import scheduled_job


async def _run_cron_tasks() -> dict[str, int]:
    from maya.orders import runtime, service

    failures = service.CronFailures()
    results = {}
    for key, task in (("expired", service.cron_orders_expire), ("renewal_emails", service.cron_renewal_emails)):
        try:
            results[key] = await task(failures=failures)
        except Exception:
            failures.count += 1
            runtime.cron_log.exception("Order task %s failed", key)
    return {**results, "failed": failures.count}


@click.command(help="Run scheduled cron tasks (orders expire, renewal emails).")
@click.argument("base_dir")
def cron(base_dir: str):
    with scheduled_job(base_dir, "cron") as stats:
        stats.update(asyncio.run(_run_cron_tasks()))


@click.command(name="refresh-order-records", help="Refresh locally stored order materials from the API.")
@click.argument("base_dir")
def refresh_order_records(base_dir: str):
    with scheduled_job(base_dir, "refresh-order-records") as stats:
        from maya.orders.refresh import cron_refresh_records

        stats.update(asyncio.run(cron_refresh_records()))
