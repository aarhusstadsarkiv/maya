"""Development and production servers."""

import subprocess
import sys

import click

from maya.commands.common import is_source, logger, select_site


@click.command(help="Start the production gunicorn server.")
@click.option("--port", default=5555, help="Server port.")
@click.option("--workers", default=1, help="Number of workers.")
@click.option("--host", default="0.0.0.0", help="Server host.")
@click.argument("base_dir")
def server_prod(port: int, workers: int, host: str, base_dir: str):

    select_site(base_dir)

    cmd = [
        # Notice that this can not just be "gunicorn" as it is a new subprocess being started
        sys.executable,
        "-m",
        "gunicorn",
        "maya.app:app",
        f"--workers={workers}",
        f"--bind={host}:{port}",
        "--worker-class=uvicorn.workers.UvicornWorker",
        "--log-level=info",
    ]

    try:
        logger.info("Started Gunicorn in the foreground")
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Gunicorn failed to start: {e}")
        exit(1)


@click.command(help="Start the running Uvicorn dev-server.")
@click.option("--port", default=5555, help="Server port.")
@click.option("--workers", default=1, help="Number of workers.")
@click.option("--host", default="0.0.0.0", help="Server host.")
@click.argument("base_dir")
def server_dev(port: int, workers: int, host: str, base_dir: str, reload=True):

    base_dir = select_site(base_dir)

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "maya.app:app",
        f"--host={host}",
        f"--port={port}",
        f"--workers={workers}",
        "--log-level=debug",
    ]

    if reload:
        # Default if to reload when the current directory or the base_dir directory changes
        reload_dirs = [".", base_dir]

        if not is_source():
            # If not in source mode, only reload the base_dir directory
            reload_dirs = [base_dir]

        # reload when yml and py files change
        cmd.append("--reload")
        cmd.append("--reload-include=*.yml")
        cmd.append("--reload-include=*.json")

        for dir in reload_dirs:
            cmd.append(f"--reload-dir={dir}")

    try:
        logger.info("Started Uvicorn in the foreground")
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Uvicorn failed to start {e}")
        exit(1)
