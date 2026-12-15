"""Generate and publish record sitemaps."""

import click

from maya.commands.jobs import scheduled_job


@click.command(name="sitemap", help="Generate sitemap files in BASE_DIR/data/sitemap.")
@click.argument("base_dir")
@click.option("--query", default=None, help="Raw search query string, e.g. 'content_types=100'.")
def generate_sitemap_command(base_dir: str, query: str | None):
    with scheduled_job(base_dir, "sitemap") as stats:
        from maya.core.search_validation import SearchQueryError
        from maya.core.sitemap import generate_sitemap

        try:
            stats["urls"] = generate_sitemap(query=query)
        except SearchQueryError as exc:
            raise click.BadParameter(exc.detail, param_hint="--query") from None
