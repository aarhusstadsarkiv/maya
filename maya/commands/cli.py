"""Register the public Maya command line interface."""

import os

import click

from maya import __program__, __version__
from maya.commands import cache, config, cron, crawlers, server, sitemap
from maya.commands.common import is_source


@click.group()
@click.version_option(version=__version__, prog_name=__program__)
def cli():
    """
    maya is used for serving customized web-clients
    that uses the webservice from Aarhus City Archives as backend and datastore.

    For full documentation see https://demo.openaws.dk
    """
    pass


for command in (
    cache.cache_status,
    cache.cache_delete_record,
    cache.cache_cleanup,
    cache.cache_clear,
    config.check_config,
    config.exec,
    config.server_secret,
    cron.cron,
    cron.refresh_order_records,
    crawlers.update_crawler_ips,
    server.server_dev,
    sitemap.generate_sitemap_command,
):
    cli.add_command(command)

if os.name != "nt":
    cli.add_command(server.server_prod)
    if is_source():
        from maya.commands import testing

        for command in (testing.source_test, testing.source_test_file, testing.source_fix, testing.import_map):
            cli.add_command(command)
