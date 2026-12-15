import typing
from pathlib import Path

settings: dict[str, typing.Any] = {
    "client_name": "development",
    "client_url": "https://demo.openaws.dk",
    "client_email": "stadsarkivet@aarhusarkivet.dk",
    "language": "da",
    "log_handlers": ["rotating_file"],
    "cache": {
        "database": str(Path(__file__).parent / "data" / "cache.db"),
        "records": 60 * 60 * 24 * 30,
    },
    "api_base_url": "https://dev.openaws.dk/v1",
    "main_menu_top": [
        {"name": "search_get", "title": "Søg", "type": "icon", "icon": "search"},
    ],
    "main_menu_system": [
        {"name": "about", "title": "About"},
    ],
    "show_version": True,
}
