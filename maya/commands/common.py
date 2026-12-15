"""Site initialization shared by CLI commands. Load site modules only after selecting BASE_DIR."""

import logging
import os
import sys

import click

from maya.core import logging_handlers

logger: logging.Logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
logger.addHandler(logging_handlers.get_stream_handler(logging.INFO))
logger.propagate = False


def select_site(base_dir: str) -> str:
    path = os.path.abspath(base_dir)
    if not os.path.isdir(path):
        raise click.BadParameter(f"Config directory '{base_dir}' does not exist.", param_hint="base_dir")
    os.environ["BASE_DIR"] = path
    logger.info("Using config dir: %s", path)
    return path


def is_source() -> bool:
    return sys.prefix != sys.base_prefix and os.path.exists("maya/.is_source")
