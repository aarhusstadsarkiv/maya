"""Load site overrides in precedence order, preferring YAML over Python."""

import copy
import os
from pathlib import Path

import yaml

from maya.core.configuration import ConfigurationError, merge_settings
from maya.core.module_loader import load_attr_from_file
from maya.core.paths import get_base_dir_path
from maya.settings import settings as defaults
from maya.settings_facets import settings_facets as default_facets


def _load(stem, attribute="settings"):
    for extension in (".yml", ".py"):
        path = Path(get_base_dir_path(stem + extension))
        if not path.exists():
            continue
        try:
            if extension == ".yml":
                values = yaml.safe_load(path.read_text(encoding="utf-8"))
            else:
                values = load_attr_from_file(stem + "_config", attribute, str(path))
        except Exception as exc:
            # Parser messages can include lines containing credentials.
            mark = getattr(exc, "problem_mark", None)
            line = mark.line + 1 if mark else getattr(exc, "lineno", None)
            location = f"{path}:{line}" if line else str(path)
            raise ConfigurationError(f"Cannot load {location} ({type(exc).__name__}, expected {attribute})") from None
        if not isinstance(values, dict):
            raise ConfigurationError(f"{path} must define a mapping for {attribute}")
        return values
    return {}


settings = copy.deepcopy(defaults)
settings_facets = copy.deepcopy(default_facets)
merge_settings(settings, _load("settings"))
merge_settings(settings, _load("settings_local"))
merge_settings(settings_facets, _load("facets", "settings_facets"))

if os.getenv("TEST"):
    from tests.settings_test import settings as test_defaults

    merge_settings(settings, test_defaults)
    merge_settings(settings, _load("settings_test"))


def get_setting(key, default=None):
    return settings.get(key, default)


def get_settings_facets():
    return copy.deepcopy(settings_facets)


def init_settings():
    """Importing this module initializes the settings."""
