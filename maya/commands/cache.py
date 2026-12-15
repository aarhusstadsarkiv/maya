"""Cache inspection and maintenance."""

import sqlite3
from contextlib import contextmanager

import click

from maya.cache import CacheConfig, maintenance
from maya.commands.common import select_site
from maya.commands.jobs import scheduled_job


@contextmanager
def _site_cache(base_dir: str | None = None):
    if base_dir is not None:
        select_site(base_dir)
    from maya.core.dynamic_settings import settings

    try:
        config = CacheConfig.from_settings(settings)
        if not config.database:
            raise click.ClickException("No cache database configured for this site.")
        yield config
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


@click.command(name="cache-status", help="Show the proxy cache database, lifetimes and entry counts.")
@click.argument("base_dir")
def cache_status(base_dir: str):
    with _site_cache(base_dir) as config:
        for line in maintenance.status(config):
            click.echo(line)


@click.command(name="cache-delete-record", help="Invalidate a cached record by its exact ID, including leading zeroes.")
@click.argument("record_id")
@click.argument("base_dir")
def cache_delete_record(record_id: str, base_dir: str):
    if not record_id.isascii() or not record_id.isdigit():
        raise click.BadParameter("Expected an ASCII numeric record ID.", param_hint="record_id")
    with _site_cache(base_dir) as config:
        count = maintenance.delete_record(config, record_id)
        click.echo(f"Deleted {count} cache entries for record {record_id}.")


@click.command(name="cache-cleanup", help="Delete expired proxy entries.")
@click.argument("base_dir")
def cache_cleanup(base_dir: str):
    with scheduled_job(base_dir, "cache-cleanup") as stats, _site_cache() as config:
        count = maintenance.clear(config, expired_only=True)
        stats["deleted"] = count
        click.echo(f"Deleted {count} expired cache entries.")


@click.command(name="cache-clear", help="Remove all cached records and resources.")
@click.argument("base_dir")
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
def cache_clear(base_dir: str, yes: bool):
    with _site_cache(base_dir) as config:
        if not yes:
            click.confirm(f"Clear all cached records and resources in {config.database}?", abort=True)
        count = maintenance.clear(config, expired_only=False)
        click.echo(f"Deleted {count} cache entries.")
