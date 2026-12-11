#!/usr/bin/env python
"""
MeteoSaver dashboard: set the main run settings and run the modules from the terminal.

The run settings are in configurations/run_settings/ (the default, run_settings_default.ini, is never changed: changed settings
are saved under a name); the table settings they use are chosen here and tuned in the Table Structure Recognition Settings
(src/heuristic_viewer.py, uv run table_settings).

Usage (in the main project directory):
    uv run meteosaver
    uv run meteosaver --config configurations/run_settings/<name>.ini
or, without installing the project:
    uv run python src/tui.py
    uv run python src/tui.py --config configurations/run_settings/<name>.ini
"""
import argparse
from pathlib import Path

from meteosaver_app.app import MeteoSaverApp
from meteosaver_app.pipeline_runner import DEFAULT_CONFIG

def main():
    parser = argparse.ArgumentParser(description="MeteoSaver dashboard")
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG, help="Run settings to start with (default: configurations/run_settings/run_settings_default.ini)")
    args = parser.parse_args()
    MeteoSaverApp(args.config.resolve()).run()


if __name__ == '__main__':
    main()
