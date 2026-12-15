"""Commands available in a source checkout."""

import glob
import json
import os
import subprocess
import sys

import click

from maya.commands.common import logger, select_site


def run_tests(base_dir: str = "", tests_path_pattern: str = ""):
    """
    Run tests based on the provided base_dir and tests_path_pattern.
    - base_dir is the path to the BASE_DIR
    - tests_path_pattern is the path to the test files
    """

    os.environ["TEST"] = "TRUE"
    if base_dir:
        select_site(base_dir)
        logger.info(f"Running tests with config dir: {os.getenv('BASE_DIR')}")
    else:
        logger.info("No BASE_DIR is set. Running tests with built-in BASE_DIR and configuration")

    # Accept either a direct file path or a glob pattern.
    test_files = [tests_path_pattern] if os.path.isfile(tests_path_pattern) else glob.glob(tests_path_pattern)
    if test_files:
        for test_file in test_files:
            logger.info(f"Running tests in {test_file}")
            if not os.getenv("API_KEY"):
                logger.error("API_KEY environment variable is not set. Aborting tests. export API_KEY='your_api_key'")
                exit(1)

            # Run with sys.executable in order use the same python version as the current process
            subprocess.run([sys.executable, "-m", "unittest", test_file], check=True)
    else:
        logger.info(f"No tests found matching pattern {tests_path_pattern}")


def _infer_test_base_dir(test_file: str) -> str:
    test_file = os.path.normpath(test_file)

    mapping = {
        os.path.normpath("tests/base_test"): "sites/base_test",
        os.path.normpath("tests/aarhus"): "sites/aarhus",
        os.path.normpath("tests/teater"): "sites/teater",
        os.path.normpath("tests/core"): "sites/aarhus",
    }

    for prefix, base_dir in mapping.items():
        if test_file.startswith(prefix + os.sep):
            return base_dir

    raise click.ClickException(f"Could not infer BASE_DIR for test file: {test_file}")


@click.command(help="Run all tests.")
def source_test():
    run_tests("sites/base_test", "tests/base_test/*.py")
    run_tests("sites/aarhus", "tests/aarhus/*.py")
    run_tests("sites/teater", "tests/teater/*.py")
    run_tests("sites/aarhus", "tests/core/*.py")


@click.command(help="Run a single test file.")
@click.argument("test_file")
@click.option("--base-dir", default=None, help="Optional config dir override.")
def source_test_file(test_file: str, base_dir: str | None):
    test_file = os.path.normpath(test_file)
    if not os.path.isfile(test_file):
        raise click.ClickException(f"Test file does not exist: {test_file}")

    run_tests(base_dir or _infer_test_base_dir(test_file), test_file)


@click.command(help="Fix code according to black, flake8, mypy.")
def source_fix():
    subprocess.run(["black", ".", "--target-version", "py312", "--config", "pyproject.toml"], check=True)
    subprocess.run(["mypy", "--config-file", "pyproject.toml", "."], check=True)
    subprocess.run(["flake8", ".", "--config", ".flake8"], check=True)


@click.command(help="Generate importmap for JavaScript files.")
def import_map():

    base_dir = "maya/static/js"
    js_files = [f for f in os.listdir(base_dir) if f.endswith(".js")]
    import_map = {"imports": {}}

    for js_file in js_files:
        key = f"/static/js/{js_file}"
        value = key + "?v={{ get_setting('version') }}"
        import_map["imports"][key] = value

    import_map = json.dumps(import_map, indent=4)
    import_map_html = '<script type="importmap" nonce="{{request.state.csp_nonce}}">\n' f"{import_map}\n" "</script>"
    with open("maya/templates/includes/importmap.html", "w") as f:
        f.write(import_map_html)
