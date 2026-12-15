"""
Default settings for maya
These settings can be overridden by creating a site settings file.
"""

import logging
import os
from maya.core.dotenv_local import load
from maya.settings_types import Settings
import maya

load()

# ENV variables
api_key: str = os.getenv("API_KEY", "")
environment: str = os.getenv("ENVIRONMENT", "production")
session_secret: str = os.getenv("SESSION_SECRET", "")

# Log level
log_level = logging.DEBUG
debug = True

if environment == "production":
    log_level = logging.INFO
    debug = False

settings: Settings = {
    "api_key": api_key,
    "session_secret": session_secret,
    "environment": environment,
    "client_name": "development",
    "client_url": "https://demo.openaws.dk",
    "debug": debug,
    "version": maya.__version__,
    "show_version": True,
    "language": "da",
    "log_level": log_level,
    "log_handlers": ["stream", "rotating_file"],
    "log_api_calls": False,
    "cookie": {
        "name": "session",
        "lifetime": 3600 * 24,  # seconds
        "httponly": True,
        "secure": True,
        "samesite": "lax",
    },
    "custom_error": "Der skete en system fejl. Prøv igen lidt senere!",
    "api_base_url": "https://dev.openaws.dk/v1",
    "api_base_url_v2": "https://webservice.openaws.dk/v2",
    "api_profile": "v1",
    "pages": [{"name": "home", "title": "Hjem", "template": "pages/home.html", "url": "/"}],
    "main_menu_top": [
        {"name": "search_get", "title": "Søg", "type": "icon", "icon": "search"},
    ],
    "main_menu_system": [
        {"name": "auth_login_get", "title": "Log ind"},
        {"name": "auth_logout_get", "title": "Log ud"},
        {"name": "auth_register_get", "title": "Ny bruger"},
        {"name": "auth_me_get", "title": "Profil"},
        {"name": "admin_users_get", "title": "Brugere"},
        {"name": "schemas_get_list", "title": "Skemaer"},
        {"name": "entities_get_list", "title": "Entiteter"},
        {"name": "search_get", "title": "Søg", "type": "icon", "icon": "search"},
    ],
    "main_menu_sections": [],
    "search_base_url": "/search",
    "search_keep_results": True,
    "search_challenge_enabled": True,
    "search_challenge_allowed_ips": [],
    "record_challenge_trusted_crawlers": [],
    "concurrency_limits": [
        {
            "max": 4,
            "retry_after": 5,
            "paths": ["/search", "/search/", "/search/json"],
        },
        {
            "max": 4,
            "retry_after": 5,
            "paths": ["/records/*"],
        },
        {
            "max": 100,
            "retry_after": 5,
            "paths": ["/static/*"],
        },
        {
            "max": 20,
            "retry_after": 5,
            "paths": ["*"],
            "exclude_paths": ["/static/*"],
        },
    ],
    "facets_enabled": ["content_types", "subjects", "availability", "usability", "dates"],
    "cors_allow_origins": [],
    "same_origin_allow_origins": ["https://api.openaws.dk"],
    "same_origin_exempt_path_prefixes": ["/webhook/"],
    "allow_user_registration": False,
    "allow_user_management": False,
    "allow_online_ordering": False,
    "allow_save_bookmarks": False,
    "allow_theme_toggle": False,
    "ignore_record_keys": [],
}
