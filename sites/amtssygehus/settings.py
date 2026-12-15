import typing
from pathlib import Path

settings: dict[str, typing.Any] = {
    "client_name": "AmtssygehusArkivet",
    "client_url": "https://www.amtssygehusarkivet.dk",
    "client_email": "stadsarkivet@aarhusarkivet.dk",
    "language": "da",
    "log_handlers": ["rotating_file"],
    "cache": {
        "database": str(Path(__file__).parent / "data" / "cache.db"),
        "records": 60 * 60 * 24 * 30,
    },
    # "cors_allow_origins": ['https://demo.openaws.dk'],
    "cookie": {
        "name": "session",
        "lifetime": 3600,  # seconds
        "httponly": True,
        "secure": True,
        "samesite": "lax",
    },
    # "api_base_url": "http://localhost:8000/v1",
    "api_base_url": "https://api.openaws.dk/v1",
    "pages": [
        # {"name": "home_test", "title": "Hjem", "template": "pages/home.html", "url": "/"},
        {"name": "about", "title": "Om Amtssygehusarkivet", "template": "pages/about.html", "url": "/pages/om-amtssygehusarkivet"},
        {"name": "privatlivspolitik", "title": "Privatlivspolitik", "template": "pages/privacy.html", "url": "/privatlivspolitik"},
    ],
    "main_menu_top": [
        {"name": "search_get", "title": "Udforsk Arkivet", "type": "text"},
        {"name": "stories", "title": "Historien", "type": "text"},
        {"name": "memories", "title": "Minder", "type": "text"},
        {"name": "about", "title": "Om Arkivet", "type": "text"},
        # {"name": "search_get", "title": "Søg", "type": "icon", "icon": "search"},
    ],
    "main_menu_system": [],
    "search_base_url": "/search",
    "show_version": False,
    "allow_user_registration": False,
    "allow_user_management": False,
    "allow_save_bookmarks": False,
    "allow_save_search": False,
    "allow_online_ordering": False,
    "ignore_record_keys": ["curators", "collectors", "collection", "organisations"],
    "canonical_url": "https://www.aarhusarkivet.dk",
    # default search parameters
    "search_default_sort": "created_at",
    "search_default_view": "list",
    "sqlite3": {
        "default": "local/data/database.db",
    },
}
