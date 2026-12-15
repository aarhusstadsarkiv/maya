"""Configuration, session secrets and site scripts."""

import secrets
import subprocess
import sys

import click

from maya.commands.common import logger, select_site


@click.command(name="check-config", help="Validate site settings without starting the server.")
@click.argument("base_dir")
def check_config(base_dir):
    select_site(base_dir)
    from maya.core.configuration import ConfigurationError, validate_api_key, validate_settings

    try:
        from maya.core.dynamic_settings import settings

        validate_settings(settings)
        validate_api_key(settings)
    except ConfigurationError as exc:
        raise click.ClickException(str(exc)) from None
    click.echo("Configuration OK")


@click.command(help="Execute a script within a config context.")
@click.option("-s", "--script", help="Path to the script to execute.", required=True)
@click.option("-c", "--config-dir", "base_dir", default="local", help="Specify a path to a config directory.", required=False)
def exec(base_dir: str, script: str):

    select_site(base_dir)

    python_executable = sys.executable
    cmd = [
        python_executable,
        script,
    ]

    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Script failed: {e}")
        exit(1)


@click.command(help="Generate a session secret.")
@click.option("--length", default=32, type=click.IntRange(min=1), help="Length of secret.")
def server_secret(length):
    print(secrets.token_hex(length))
