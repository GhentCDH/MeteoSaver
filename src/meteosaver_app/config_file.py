""" Reads the settings shown in the dashboard from the configuration file and writes changed ones back.

Values are written line by line rather than through configparser, which would drop every comment in the file. """

import configparser
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

SECTION = re.compile(r"^\s*\[(.+)\]\s*$")

# The settings are split in two kinds of files, each with a default that is never changed:
#   run settings   (configurations/run_settings/):   directories, OCR/HTR model, QA/QC, ... (edited in the dashboard)
#   table settings (configurations/table_settings/): the layout of the sheets: table and cell detection and row grouping
#                                                    (tuned in the detection viewer, src/heuristic_viewer.py)
# A run settings file names its table settings with table_settings = <name> in [General].
REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIGURATIONS_DIR = REPO_ROOT / "configurations"
RUN_SETTINGS_DIR = CONFIGURATIONS_DIR / "run_settings"
TABLE_SETTINGS_DIR = CONFIGURATIONS_DIR / "table_settings"
DEFAULT_RUN_SETTINGS = RUN_SETTINGS_DIR / "run_settings_default.ini"
DEFAULT_TABLE_SETTINGS = TABLE_SETTINGS_DIR / "table_settings_default.ini"
DEFAULT_TABLE_SETTINGS_NAME = DEFAULT_TABLE_SETTINGS.stem
SETTINGS_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$")  # name of a saved settings file, without .ini
SAVED_HEADER = "# Saved by MeteoSaver"


# The crop of the table: pixels cut off each side of the detected table outline. Older settings files use the clip_* names.
CROP_KEYS = {"crop_top": "clip_up", "crop_bottom": "clip_down", "crop_left": "clip_left", "crop_right": "clip_right"}


def crop_values(table_section) -> dict[str, int]:
    """ crop_top, crop_bottom, crop_left and crop_right from [TableAndCellDetection], or their older names clip_up, ... """
    values = {}
    for key, old_key in CROP_KEYS.items():
        raw = table_section.get(key, table_section.get(old_key))
        if raw is None:
            raise KeyError(f"{key} is missing from [TableAndCellDetection] of the table settings")
        values[key] = int(str(raw).split("#")[0].strip())
    return values


def is_default(path: Path) -> bool:
    """ Whether a file is one of the two default settings files, which are never written to. """
    return Path(path).resolve() in (DEFAULT_RUN_SETTINGS.resolve(), DEFAULT_TABLE_SETTINGS.resolve())


def settings_names(directory: Path) -> list[str]:
    """ The names (without .ini) of the settings files in a directory, the default first. """
    if not directory.is_dir():
        return []
    names = [p.stem for p in directory.glob("*.ini") if SETTINGS_NAME.match(p.stem)]
    return sorted(names, key=lambda name: (not name.endswith("_default"), name.lower()))


def settings_path(directory: Path, name: str) -> Path:
    """ configurations/<kind>/<name>.ini. Raises ValueError for a name that cannot be a file name. """
    name = name.strip()
    if name.lower().endswith(".ini"):
        name = name[:-4].strip()
    if not SETTINGS_NAME.match(name):
        raise ValueError("A name can only have letters, digits, spaces, '-', '_' and '.' (and must start with a letter or digit)")
    return directory / f"{name}.ini"


def table_settings_path(run_settings: configparser.ConfigParser) -> Path:
    """ The table settings file that a run settings file names: a name in configurations/table_settings/ or a path. """
    value = run_settings.get("General", "table_settings", fallback=DEFAULT_TABLE_SETTINGS_NAME).split("#")[0].strip() or DEFAULT_TABLE_SETTINGS_NAME
    if "/" in value or "\\" in value or value.lower().endswith(".ini"):
        path = Path(os.path.expanduser(value))
        return path if path.is_absolute() else REPO_ROOT / path
    return TABLE_SETTINGS_DIR / f"{value}.ini"


def read_settings(run_settings_path: Path) -> tuple[configparser.ConfigParser, Path | None]:
    """ All the settings of a run: the run settings file plus the table settings file it names, as one configuration
        (sections of the same name are merged). A run settings file that still has its own [TableAndCellDetection]
        (an older, single configuration file) is used as it is. Returns the configuration and the table settings file used. """
    config = configparser.ConfigParser()
    config.read(run_settings_path, encoding="utf-8")
    if config.has_section("TableAndCellDetection") and not config.has_option("General", "table_settings"):
        return config, None
    table = table_settings_path(config)
    if not table.exists():
        raise FileNotFoundError(f"Table settings not found: {table} (table_settings in {run_settings_path})")
    config = configparser.ConfigParser()
    config.read([table, run_settings_path], encoding="utf-8")  # the run settings last: a value in both files is taken from them
    return config, table


def save_as(source: Path, target: Path, values: dict[tuple[str, str], str]) -> list[tuple[str, str, str]]:
    """ Writes target as a copy of source (all its comments included) with the given values. The defaults are never written to.
        An existing target that is not the source is replaced by a new copy. """
    if is_default(target):
        raise PermissionError(f"{target.name} is a default and is never changed: save under another name")
    if not (target.exists() and target.resolve() == Path(source).resolve()):
        lines = [line for line in Path(source).read_text(encoding="utf-8").split("\n") if not line.startswith(SAVED_HEADER)]
        # The warning of a default file does not belong in the copy
        if lines and lines[0].startswith("# ====="):
            end = next((i for i in range(1, len(lines)) if lines[i].startswith("# =====")), 0)
            lines = lines[end + 1:]
            while lines and not lines[0].strip():
                lines.pop(0)
        header = f"{SAVED_HEADER} on {datetime.now():%Y-%m-%d %H:%M}, starting from {Path(source).name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join([header, "", *lines]), encoding="utf-8")
    return write_values(target, values)

def unsaved_copy(source: Path, values: dict[tuple[str, str], str]) -> Path:
    """ A temporary copy of source with the given values, outside configurations/, for a run with settings that are not saved
        (changed default run settings). The caller removes its folder (the parent of the returned path) when it is no longer needed. """
    folder = Path(tempfile.mkdtemp(prefix="meteosaver_unsaved_"))
    target = folder / f"{Path(source).stem}_unsaved.ini"
    save_as(source, target, values)
    return target


# The directories MeteoSaver writes to. In the dashboard they are set together, as one results directory.
OUTPUT_DIRECTORY_KEYS = [
    "pre_QA_QC_transcribed_hydroclimate_data_dir",
    "post_QA_QC_transcribed_hydroclimate_data_dir",
    "final_refined_daily_hydroclimate_data_dir",
    "transient_transcription_output_dir",
    "validation_dir",
    "result_maps_dir",
    "glm_output_dir",
]

# Folder name of an output directory that is not in the configuration file yet
DEFAULT_FOLDERS = {"glm_output_dir": "08_GLM_OCR_output/"}


def read_config(path: Path) -> configparser.ConfigParser:
    config = configparser.ConfigParser()
    config.optionxform = str  # keep the capitals in the keys
    config.read(path, encoding="utf-8")
    return config


def results_directory(config: configparser.ConfigParser) -> str:
    """ The directory that holds all the output directories. """
    return os.path.commonpath([
        os.path.normpath(config["Directories"][key].strip()) for key in OUTPUT_DIRECTORY_KEYS if config.has_option("Directories", key)
    ])


def output_directories(config: configparser.ConfigParser, results: str) -> dict[tuple[str, str], str]:
    """ The output directories moved into another results directory, each keeping its own folder name. """
    moved = {}
    for key in OUTPUT_DIRECTORY_KEYS:
        current = config.get("Directories", key, fallback=DEFAULT_FOLDERS.get(key, "")).strip()
        folder = os.path.basename(os.path.normpath(current))
        moved[("Directories", key)] = os.path.join(results, folder) + ("/" if current.endswith("/") else "")
    return moved


def write_values(path: Path, values: dict[tuple[str, str], str]) -> list[tuple[str, str, str]]:
    """ Sets the (section, key) values that differ from the file, leaving every other line as it is.
        Returns (key, old value, new value) for each changed setting. """
    if is_default(path):
        raise PermissionError(f"{Path(path).name} is a default and is never changed: save under another name")
    config = read_config(path)
    pending = {
        (section, key): value for (section, key), value in values.items()
        if not config.has_option(section, key) or config[section][key].strip() != value
    }
    if not pending:
        return []

    changes = [(key, config.get(section, key, fallback="").strip(), value) for (section, key), value in pending.items()]
    lines = path.read_text(encoding="utf-8").split("\n")
    section = None
    last_line_of_section: dict[str, int] = {}
    for number, line in enumerate(lines):
        header = SECTION.match(line)
        if header:
            section = header.group(1)
        elif section is not None and line.strip():
            last_line_of_section[section] = number
            match = re.match(r"^(\s*([^#;=\s][^=]*?)\s*=)", line)
            if match and (section, match.group(2)) in pending:
                lines[number] = f"{match.group(2)} = {pending.pop((section, match.group(2)))}"
        if header:
            last_line_of_section.setdefault(section, number)

    # Settings that are not in the file yet go at the end of their section, last ones first so the line numbers stay valid
    for (section, key), value in sorted(pending.items(), key=lambda item: -last_line_of_section.get(item[0][0], -1)):
        if section not in last_line_of_section:
            raise KeyError(f"Section [{section}] is missing from {path}")
        lines.insert(last_line_of_section[section] + 1, f"{key} = {value}")

    path.write_text("\n".join(lines), encoding="utf-8")
    return changes
