""" MeteoSaver dashboard: edits the main run settings and runs the enabled modules in one subprocess, streaming its log.

The settings are in configurations/ (see config_file.py): the run settings are edited here; the table settings (table and cell
detection, row grouping) are chosen here but tuned in the Table Structure Recognition Settings (src/heuristic_viewer.py, started
with the button under TABLE SETTINGS or with uv run table_settings). The two default files are
never changed: changed run settings are saved under a name, as configurations/run_settings/<name>.ini. Changed default run
settings can still be run without saving them: the run then uses a temporary copy, and the dashboard warns that they are not saved. """

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.timer import Timer
from textual.css.query import NoMatches
from textual.widgets import Button, Checkbox, Footer, Input, Label, RichLog, Select, Static

from image_discovery import find_sheets
from meteosaver_app.clipboard import ClipboardInput
from meteosaver_app.config_file import (
    DEFAULT_TABLE_SETTINGS_NAME,
    RUN_SETTINGS_DIR,
    TABLE_SETTINGS_DIR,
    is_default,
    output_directories,
    read_config,
    results_directory,
    save_as,
    settings_names,
    settings_path,
    unsaved_copy,
    write_values,
)
from meteosaver_app.pipeline_runner import (
    ERROR_CONTINUATION,
    DEFAULT_GLM_MODEL,
    HF_MODEL_ID,
    REPO_ROOT,
    build_pipeline_command,
    check_glm_model,
    check_gpu,
    classify_line,
    describe_exit,
    format_duration,
    open_in_browser,
    parse_progress,
    parse_review_marker,
    parse_stage_marker,
    tesseract_available,
)
from meteosaver_app.splash import BANNER, BootSplashScreen, HIGHLIGHT_CONFIG, LoopingEffectLabel
from meteosaver_app.theme import (
    ABORTED, ACCENT, BASE, BORDER, DARK, DONE, FAILED, LEFT_COLUMN_WIDTH, LOG_STYLES, PANEL_BG,
    RUNNING, SKIPPED, WARNING, METEO_THEME,
)

OCR_MODELS = ["GLM-OCR", "Tesseract-OCR", "EasyOCR"]

# The run settings shown in the dashboard as text fields: (widget id, section, key, fallback)
VIEWER_SCRIPT = REPO_ROOT / "src" / "heuristic_viewer.py"  # the Table Structure Recognition Settings
VIEWER_PREFIX = "[TSR]  "  # marks the output of the Table Structure Recognition Settings in the log

TEXT_SETTINGS = [
    ("glm-model-input", "Transcription", "glm_model", DEFAULT_GLM_MODEL),
    ("glm-batch-input", "Transcription", "glm_batch_size", "64"),
    ("max-temperature-input", "QAQC", "max_temperature_threshold", ""),
    ("min-temperature-input", "QAQC", "min_temperature_threshold", ""),
    ("uncertainty-margin-input", "QAQC", "uncertainty_margin", ""),
]


@dataclass
class Stage:
    number: int
    key: str
    label: str
    default_on: bool = True  # whether the stage is ticked when the dashboard starts
    checkbox: Checkbox = field(init=False, default=None)
    status: Label = field(init=False, default=None)
    started: float = field(init=False, default=0.0)
    elapsed: float = field(init=False, default=0.0)  # over the sheets and stations done so far
    errors: int = field(init=False, default=0)


class MeteoSaverApp(App):
    CSS = f"""
    Screen {{
        background: {DARK};
        color: {BASE};
    }}

    #body {{
        height: 1fr;
    }}

    #left-column {{
        width: {LEFT_COLUMN_WIDTH};
        height: 100%;
    }}

    #banner {{
        background: {DARK};
        margin-bottom: 1;
    }}

    #log-column {{
        width: 1fr;
        height: 100%;
    }}

    #controls-scroll {{
        height: 1fr;
        scrollbar-color: {BORDER};
        scrollbar-color-hover: {ACCENT};
        scrollbar-color-active: {ACCENT};
        scrollbar-background: {DARK};
    }}

    .panel {{
        height: auto;
        border: double {BASE};
        background: {DARK};
        color: {BASE};
        padding: 1 2;
        margin-bottom: 1;
    }}

    .panel-title {{
        text-style: bold underline;
        color: {ACCENT};
        margin-bottom: 1;
    }}

    .hint {{
        color: {BORDER};
        margin-bottom: 1;
    }}

    .stage-row {{
        height: 1;
        align: left middle;
    }}

    .stage-label {{
        width: 42;
    }}

    .stage-status {{
        width: 1fr;
        text-align: right;
    }}

    #progress {{
        margin-top: 1;
        color: {BORDER};
    }}

    .status-pending {{ color: {BASE}; }}
    .status-running {{ color: {RUNNING}; text-style: bold; }}
    .status-done {{ color: {DONE}; text-style: bold; }}
    .status-skipped {{ color: {SKIPPED}; }}
    .status-failed {{ color: {FAILED}; text-style: bold; }}
    .status-aborted {{ color: {ABORTED}; text-style: bold; }}

    .button-row {{
        height: auto;
        margin-top: 1;
        align: center middle;
    }}

    .subsection-title {{
        text-style: bold;
        color: {ACCENT};
        margin-top: 1;
    }}

    #table-structure-btn {{
        width: 100%;
        margin-bottom: 1;
    }}

    #save-btn {{
        width: 100%;
    }}

    /* Shown while the settings on screen differ from the selected run settings file */
    #unsaved-warning {{
        display: none;
        width: 100%;  /* wraps within the panel, instead of running off it */
        color: {WARNING};
        text-style: bold;
        margin-top: 1;
    }}

    #unsaved-warning.visible {{
        display: block;
    }}

    Input {{
        background: {PANEL_BG};
        color: {BASE};
        border: solid {BASE};
    }}

    Input:focus {{
        border: solid {ACCENT};
    }}

    Input:disabled {{
        color: {SKIPPED};
        border: solid {SKIPPED};
    }}

    Select {{
        height: auto;
    }}

    Select > SelectCurrent {{
        background: {PANEL_BG};
        color: {BASE};
        border: solid {BASE};
    }}

    Select:focus > SelectCurrent {{
        border: solid {ACCENT};
    }}

    Select > SelectOverlay {{
        background: {PANEL_BG};
        color: {BASE};
        border: solid {ACCENT};
    }}

    Checkbox {{
        height: 1;
        border: none;
        padding: 0 1;
        background: {DARK};
        color: {BASE};
    }}

    Checkbox:focus {{
        background-tint: {PANEL_BG} 40%;
    }}

    Button {{
        background: {PANEL_BG};
        color: {BASE};
        border: solid {BASE};
    }}

    Button:hover {{
        background: {BASE};
        color: {DARK};
    }}

    Button:focus {{
        text-style: bold;
        border: solid {ACCENT};
    }}

    Button:disabled {{
        color: {SKIPPED};
        border: solid {SKIPPED};
    }}

    #run-btn {{
        border: solid {DONE};
        color: {DONE};
    }}

    #abort-btn {{
        border: solid {FAILED};
        color: {FAILED};
    }}

    #log {{
        height: 1fr;
        border: double {BASE};
        background: {DARK};
        color: {BASE};
        scrollbar-color: {BORDER};
        scrollbar-color-hover: {ACCENT};
        scrollbar-color-active: {ACCENT};
        scrollbar-background: {DARK};
    }}

    Label {{
        color: {BASE};
    }}

    #alarm {{
        display: none;
        height: 3;
        content-align: center middle;
        text-style: bold;
        background: {FAILED};
        color: {DARK};
    }}

    /* An error in the run turns the frames red until the next run */
    .has-errors #alarm {{
        display: block;
    }}

    .has-errors #log, .has-errors .panel {{
        border: double {FAILED};
    }}

    .has-errors .panel-title {{
        color: {FAILED};
    }}
    """

    BINDINGS = [("q", "quit", "Quit")]
    TITLE = "MeteoSaver"

    def __init__(self, config_path: Path) -> None:
        super().__init__()
        self.register_theme(METEO_THEME)
        self.theme = "meteo"
        self.config_path = config_path
        self.config = read_config(config_path)
        self.stages: list[Stage] = [
            Stage(1, "transcription", "1/5  TRANSCRIPTION"),
            # The QA/QC module in two parts: the clean-up recalculates nothing, the quality control (which includes it) does
            Stage(2, "cleanup", "2/5  CLEAN-UP (NO RECALC)"),
            Stage(3, "qaqc", "3/5  QUALITY CONTROL (RECALC)"),
            Stage(4, "formatting", "4/5  DATA FORMATTING"),
            Stage(5, "validation", "5/5  VALIDATION"),
            # Not a module of the pipeline itself: a page per sheet to check the readings, opened in the browser (needs GLM-OCR)
            Stage(6, "review", "+    REVIEW PAGE (BROWSER)", default_on=False),
        ]
        self._review_pages: list[str] = []  # the review pages written by this run
        self._process: subprocess.Popen | None = None
        self._aborted = False
        self._elapsed_timer: Timer | None = None
        self._active_stages: list[Stage] = []  # the module that is running, if any
        self._errors: list[tuple[str, list[str]]] = []  # (where it happened, lines of the error) per error of this run
        self._in_error = False  # whether the previous output line belonged to an error
        self._progress_text = ""
        self._viewer: subprocess.Popen | None = None  # the Table Structure Recognition Settings, once started
        self._viewer_url: str | None = None
        self._is_quitting = False
        self._table_settings_timer: Timer | None = None
        self._shown_table_settings: list[tuple[str, str]] = []
        self._run_config_path: Path = config_path  # the run settings the pipeline is started with: the selected file, or an unsaved copy
        self._unsaved_dir: Path | None = None  # the folder of the temporary copy of the last unsaved run, removed at the next run or on quit

    # -- layout --

    def _setting(self, section: str, key: str, fallback: str = "") -> str:
        return self.config.get(section, key, fallback=fallback).strip()

    def compose(self) -> ComposeResult:
        ocr_model = self._setting("Transcription", "ocr_model", OCR_MODELS[0])

        with Horizontal(id="body"):
            with Vertical(id="left-column"):
                banner = LoopingEffectLabel(BANNER, effect="Highlight", config=HIGHLIGHT_CONFIG)
                banner.id = "banner"
                yield banner
                with VerticalScroll(id="controls-scroll"):
                    with Vertical(classes="panel", id="paths-panel"):
                        yield Label("PATHS", classes="panel-title")
                        yield Label("IMAGES (input dir, searched with all folders in it)")
                        yield ClipboardInput(value=self._setting("Directories", "full_datadir"), id="images-input")
                        yield Label("RESULTS (output dir)")
                        yield ClipboardInput(value=results_directory(self.config), id="results-input")

                    with Vertical(classes="panel"):
                        yield Label("STAGES", classes="panel-title")
                        for stage in self.stages:
                            with Horizontal(classes="stage-row"):
                                stage.checkbox = Checkbox(value=stage.default_on, id=f"stage-{stage.key}-check")
                                yield stage.checkbox
                                yield Label(stage.label, classes="stage-label")
                                stage.status = Label("PENDING", classes="stage-status status-pending")
                                yield stage.status
                        yield Label("", id="progress")

                    with Vertical(classes="panel", id="settings-panel"):
                        yield Label("SETTINGS", classes="panel-title")
                        yield Label("TABLE SETTINGS (configurations/table_settings/)")
                        yield Select(self._table_settings_options(), value=self._table_settings_name(), allow_blank=False, id="table-settings-select")
                        yield Button("TABLE STRUCTURE RECOGNITION SETTINGS", id="table-structure-btn")
                        yield Label("RUN SETTINGS (configurations/run_settings/)")
                        yield Select(self._run_settings_options(), value=str(self.config_path), allow_blank=False, id="run-settings-select")
                        yield Label("SAVE RUN SETTINGS AS (name)")
                        yield ClipboardInput(placeholder="required to save changes to the default run settings", id="save-as-input")
                        yield Button("SAVE RUN SETTINGS", id="save-btn")
                        yield Label("", id="unsaved-warning")

                        yield Label("OCR", classes="subsection-title")
                        yield Label("OCR/HTR model")
                        yield Select([(model, model) for model in dict.fromkeys(OCR_MODELS + [ocr_model])],
                                     value=ocr_model, allow_blank=False, id="ocr-model-select")
                        yield Label("GLM-OCR model (Hugging Face ID)")
                        yield ClipboardInput(value=self._setting("Transcription", "glm_model", DEFAULT_GLM_MODEL), id="glm-model-input")
                        yield Label("GLM-OCR batch size")
                        yield ClipboardInput(value=self._setting("Transcription", "glm_batch_size", "64"), id="glm-batch-input")

                        yield Label("QA/QC", classes="subsection-title")
                        yield Label("Maximum temperature (°C)")
                        yield ClipboardInput(value=self._setting("QAQC", "max_temperature_threshold"), id="max-temperature-input")
                        yield Label("Minimum temperature (°C)")
                        yield ClipboardInput(value=self._setting("QAQC", "min_temperature_threshold"), id="min-temperature-input")
                        yield Label("Uncertainty margin (°C)")
                        yield ClipboardInput(value=self._setting("QAQC", "uncertainty_margin"), id="uncertainty-margin-input")

            with Vertical(id="log-column"):
                yield Static("", id="alarm")
                yield RichLog(id="log", wrap=True, highlight=False, markup=False)
                with Horizontal(classes="button-row"):
                    yield Button("RUN PIPELINE", id="run-btn", variant="success")
                    yield Button("ABORT", id="abort-btn", disabled=True)
        yield Footer()

    def _run_settings_options(self) -> list[tuple[str, str]]:
        options = [(f"{name}.ini", str(RUN_SETTINGS_DIR / f"{name}.ini")) for name in settings_names(RUN_SETTINGS_DIR)]
        if str(self.config_path) not in [value for _, value in options]:
            options.append((str(self.config_path), str(self.config_path)))  # a file given with --config, outside configurations/
        return options

    def _table_settings_name(self) -> str:
        return self._setting("General", "table_settings", DEFAULT_TABLE_SETTINGS_NAME).split("#")[0].strip() or DEFAULT_TABLE_SETTINGS_NAME

    def _table_settings_options(self) -> list[tuple[str, str]]:
        names = settings_names(TABLE_SETTINGS_DIR)
        current = self._table_settings_name()
        return [(f"{name}.ini", name) for name in names] + ([] if current in names else [(current, current)])

    def _load_run_settings(self, path: Path) -> None:
        """ Shows the settings of another run settings file. """
        self.config_path = path
        self.config = read_config(path)
        self.query_one("#images-input", Input).value = self._setting("Directories", "full_datadir")
        self.query_one("#results-input", Input).value = results_directory(self.config)
        ocr_model = self._setting("Transcription", "ocr_model", OCR_MODELS[0])
        ocr_select = self.query_one("#ocr-model-select", Select)
        ocr_select.set_options([(model, model) for model in dict.fromkeys(OCR_MODELS + [ocr_model])])
        ocr_select.value = ocr_model
        for widget_id, section, key, fallback in TEXT_SETTINGS:
            self.query_one(f"#{widget_id}", Input).value = self._setting(section, key, fallback)
        table_select = self.query_one("#table-settings-select", Select)
        table_select.set_options(self._table_settings_options())
        table_select.value = self._table_settings_name()
        self._update_glm_inputs()
        self._update_unsaved_warning()
        self._log(f"Run settings: {path}", "dim")

    def on_mount(self) -> None:
        self._update_glm_inputs()
        self._update_unsaved_warning()
        self.push_screen(BootSplashScreen(), self._after_splash)

    def _value(self, widget_id: str) -> str:
        return self.query_one(f"#{widget_id}", Input).value.strip()

    def _path(self, text: str) -> Path:
        """ Paths in the configuration file are relative to the main project directory. """
        return REPO_ROOT / os.path.expanduser(text)

    def _after_splash(self, _result: object = None) -> None:
        self._log("=== SYSTEM CHECK ===", "header")
        self._log(f"Run settings: {self.config_path}", "dim")
        self._log(f"Table settings: {self._table_settings_name()}.ini (tune them with the TABLE STRUCTURE RECOGNITION SETTINGS button, or: uv run table_settings)", "dim")
        self._check_images(self._path(self._value("images-input")))

        ocr_model = self.query_one("#ocr-model-select", Select).value
        if ocr_model == "GLM-OCR":
            glm_model = self._value("glm-model-input")
            self.run_worker(lambda: self._startup_glm_model_check(glm_model), thread=True, group="glm-model-check")
            self.run_worker(self._startup_gpu_check, thread=True, group="gpu-check")
        elif ocr_model == "Tesseract-OCR":
            self._log_check("Tesseract", tesseract_available())
        self._log("")
        self._log("Ready. Check the settings, toggle stages, press RUN PIPELINE.")
        self._log("Changed settings are saved with SAVE RUN SETTINGS, or when a run starts. The default run settings are never changed: "
                  "save changes to them under a name (SAVE RUN SETTINGS AS), or run them unsaved.", "dim")

    def _check_images(self, images: Path) -> bool:
        """ Logs what the search for images finds, the same search main.py does. False if there is nothing to run on. """
        sheets_by_station, messages = find_sheets(str(images))
        for message in messages:
            self._log(f"[ WARN ]  {message}", "warn")
        sheets = sum(len(paths) for paths in sheets_by_station.values())
        if not sheets:
            self._log(f"[ FAIL ]  No images of data sheets found in {images} or in the folders within it", "fail")
            return False
        self._log(f"[ OK ]  Images: {sheets} sheets in {len(sheets_by_station)} stations ({', '.join(sheets_by_station)})", "ok")
        return True

    def _startup_glm_model_check(self, glm_model: str) -> None:
        ok, detail = check_glm_model(glm_model)
        self.call_from_thread(self._log, f"[ {'OK' if ok else 'WARN'} ]  GLM-OCR model: {detail}", "ok" if ok else "warn")

    def _startup_gpu_check(self) -> None:
        ok, detail = check_gpu()
        self.call_from_thread(self._log, f"[ {'OK' if ok else 'WARN'} ]  GPU: {detail}", "ok" if ok else "warn")

    def _log(self, text: str, style: str | None = None) -> None:
        log = self.query_one("#log", RichLog)
        log.write(Text(text, style=LOG_STYLES.get(style, style)) if style else text)

    def _log_check(self, name: str, ok: bool) -> None:
        self._log(f"[ {'OK' if ok else 'FAIL'} ]  {name}", "ok" if ok else "fail")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "ocr-model-select":
            self._update_glm_inputs()
        elif event.select.id == "run-settings-select" and event.value != str(self.config_path):
            self._load_run_settings(Path(event.value))
        self._update_unsaved_warning()

    def on_input_changed(self, _event: Input.Changed) -> None:
        self._update_unsaved_warning()

    def _update_glm_inputs(self) -> None:
        # The GLM-OCR settings only apply while GLM-OCR is the selected model
        uses_glm = self.query_one("#ocr-model-select", Select).value == "GLM-OCR"
        for widget_id in ("glm-model-input", "glm-batch-input"):
            self.query_one(f"#{widget_id}", Input).disabled = not uses_glm

    # -- settings --

    def _screen_settings(self) -> dict[tuple[str, str], str]:
        """ The settings as they are on screen, keyed by (section, key) of the configuration file, without any checks. """
        results = self._value("results-input")
        ocr_model = self.query_one("#ocr-model-select", Select).value
        settings = {
            ("Directories", "full_datadir"): self._value("images-input"),
            ("Transcription", "ocr_model"): ocr_model,
            ("General", "table_settings"): self.query_one("#table-settings-select", Select).value,
        }
        if results and os.path.normpath(results) != results_directory(self.config):
            settings.update(output_directories(self.config, results))
        if ocr_model == "GLM-OCR":
            settings[("Transcription", "glm_model")] = self._value("glm-model-input")
            settings[("Transcription", "glm_batch_size")] = self._value("glm-batch-input")
        for widget_id, key in (("max-temperature-input", "max_temperature_threshold"),
                               ("min-temperature-input", "min_temperature_threshold"),
                               ("uncertainty-margin-input", "uncertainty_margin")):
            settings[("QAQC", key)] = self._value(widget_id)
        return settings

    def _changed_settings(self, settings: dict[tuple[str, str], str]) -> dict[tuple[str, str], str]:
        """ The settings that differ from the selected run settings file. """
        return {k: v for k, v in settings.items() if self.config.get(*k, fallback=None) is None or self.config.get(*k).strip() != v}

    def _update_unsaved_warning(self) -> None:
        """ Shows, under the run settings, whether the settings on screen are saved in the selected file. """
        try:
            warning = self.query_one("#unsaved-warning", Label)
            changed = self._changed_settings(self._screen_settings())
        except NoMatches:  # while the dashboard is still being built
            return
        if not changed:
            warning.remove_class("visible")
            return
        if is_default(self.config_path):
            text = ("⚠ UNSAVED CHANGES to the default run settings. RUN PIPELINE uses them without saving them; "
                    "to keep them, give a name and press SAVE RUN SETTINGS.")
        else:
            text = f"⚠ UNSAVED CHANGES: saved into {self.config_path.name} with SAVE RUN SETTINGS, or when the run starts."
        warning.update(text)
        warning.add_class("visible")

    def _collect_settings(self, for_run: bool = True) -> dict[tuple[str, str], str] | None:
        """ The settings on screen (see _screen_settings), checked. Logs what is wrong and returns None if they cannot be used:
            for a run (for_run), or to be saved (the checks that only matter for a run, such as whether images are found, are skipped). """
        settings = self._screen_settings()
        images = settings[("Directories", "full_datadir")]
        results = self._value("results-input")
        ocr_model = settings[("Transcription", "ocr_model")]

        if for_run:
            transcribing = self.stages[0].checkbox.value
            reviewing = any(stage.key == "review" and stage.checkbox.value for stage in self.stages)
            if reviewing and ocr_model != "GLM-OCR":
                self._log("[ FAIL ] The review page shows the text as read by GLM-OCR: select the GLM-OCR model, or switch the review page off.", "fail")
                return None
        if not images or not results:
            self._log("[ FAIL ] The IMAGES and RESULTS directories are required.", "fail")
            return None
        if for_run and not self._check_images(self._path(images)):
            return None

        if ocr_model == "GLM-OCR":
            glm_model = settings[("Transcription", "glm_model")]
            batch_size = settings[("Transcription", "glm_batch_size")]
            if not HF_MODEL_ID.fullmatch(glm_model):
                self._log(f"[ FAIL ] The GLM-OCR model must be a Hugging Face model ID like {DEFAULT_GLM_MODEL}: {glm_model or '(empty)'}", "fail")
                return None
            if not (batch_size.isdigit() and int(batch_size) > 0):
                self._log(f"[ FAIL ] GLM-OCR batch size must be a positive number: {batch_size}", "fail")
                return None
        elif for_run and ocr_model == "Tesseract-OCR" and transcribing and not tesseract_available():
            self._log("[ FAIL ] Tesseract-OCR is selected, but the tesseract program was not found.", "fail")
            return None

        for name, key in (("Maximum temperature", "max_temperature_threshold"),
                          ("Minimum temperature", "min_temperature_threshold"),
                          ("Uncertainty margin", "uncertainty_margin")):
            value = settings[("QAQC", key)]
            try:
                float(value)
            except ValueError:
                self._log(f"[ FAIL ] {name} must be a number: {value}", "fail")
                return None
        if float(settings[("QAQC", "min_temperature_threshold")]) >= float(settings[("QAQC", "max_temperature_threshold")]):
            self._log("[ FAIL ] The minimum temperature must be below the maximum temperature.", "fail")
            return None
        return settings

    def _save_settings(self, settings: dict[tuple[str, str], str], for_run: bool) -> Path | None:
        """ Saves the settings. With a name in SAVE RUN SETTINGS AS, they are saved as a new file configurations/run_settings/<name>.ini
            (a copy of the selected file); otherwise into the selected file, unless that is the default, which is never changed.
            Changed default settings without a name are, for a run (for_run), written to a temporary copy that the run uses, with a
            warning that they are not saved; for SAVE RUN SETTINGS, a name is asked for.
            Returns the run settings file to run with, or None (with what is wrong logged) if nothing could be saved. """
        name = self._value("save-as-input")
        if name:
            try:
                target = settings_path(RUN_SETTINGS_DIR, name)
            except ValueError as e:
                self._log(f"[ FAIL ] SAVE RUN SETTINGS AS: {e}", "fail")
                return None
            if target.exists() and target.resolve() != self.config_path.resolve():
                self._log(f"[ FAIL ] Run settings named '{target.stem}' already exist: select them in RUN SETTINGS, or choose another name.", "fail")
                return None
            if is_default(target):
                self._log(f"[ FAIL ] {target.name} is the default and is never changed: choose another name.", "fail")
                return None
            changes = save_as(self.config_path, target, settings)
            self._log(f"Run settings saved as {target}", "ok")
        else:
            target = self.config_path
            changed = self._changed_settings(settings)
            if is_default(target):
                if not changed:
                    if not for_run:
                        self._log("Nothing to save: the settings are those of the default run settings.", "dim")
                    return target
                listed = ", ".join(f"{key} = {value}" for (_, key), value in changed.items())
                if not for_run:
                    self._log("[ FAIL ] The default run settings are never changed. Give a name in SAVE RUN SETTINGS AS to save the "
                              f"changed settings as new run settings: {listed}", "fail")
                    self.query_one("#save-as-input", Input).focus()
                    return None
                unsaved = unsaved_copy(target, settings)
                self._unsaved_dir = unsaved.parent
                self._log(f"[ WARN ] These settings are NOT SAVED: the run uses the default run settings with these changes: {listed}. "
                          "To keep them, give a name in SAVE RUN SETTINGS AS and press SAVE RUN SETTINGS.", "warn")
                self.notify("The changed default run settings are used for this run, but they are not saved.",
                            title="SETTINGS NOT SAVED", severity="warning", timeout=10)
                return unsaved
            changes = write_values(target, settings)
            if not changes and not for_run:
                self._log(f"Nothing to save: {target.name} already has these settings.", "dim")
            elif changes:
                self._log(f"Run settings saved in {target}", "ok")

        for key, old, new in changes:
            self._log(f"Saved {key} = {new}  (was {old or 'not set'})", "dim")
        if target != self.config_path:
            self.config_path = target
            select = self.query_one("#run-settings-select", Select)
            select.set_options(self._run_settings_options())
            select.value = str(target)
            self.query_one("#save-as-input", Input).value = ""
        self.config = read_config(self.config_path)
        self._update_unsaved_warning()
        return target

    def _save_button(self) -> None:
        settings = self._collect_settings(for_run=False)
        if settings is None:
            return
        try:
            self._save_settings(settings, for_run=False)
        except (OSError, KeyError) as e:
            self._log(f"[ FAIL ] Could not save the settings: {e}", "fail")

    # -- run / abort --

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "run-btn":
            self._start_pipeline()
        elif event.button.id == "abort-btn":
            self._abort_pipeline()
        elif event.button.id == "table-structure-btn":
            self._open_table_structure_settings()
        elif event.button.id == "save-btn":
            self._save_button()

    def _open_table_structure_settings(self) -> None:
        """ Starts the Table Structure Recognition Settings (the detection viewer, src/heuristic_viewer.py), which opens its
            page in the browser. While it runs, the button opens the same page again instead of starting a second one. """
        if self._viewer is not None and self._viewer.poll() is None:
            if self._viewer_url:
                webbrowser.open(self._viewer_url)
                self._log(f"Table Structure Recognition Settings: {self._viewer_url}", "dim")
            return
        try:
            self._viewer = subprocess.Popen(
                [sys.executable, str(VIEWER_SCRIPT)], cwd=REPO_ROOT, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
        except OSError as e:
            self._log(f"[ FAIL ] Could not start the Table Structure Recognition Settings: {e}", "fail")
            return
        self._viewer_url = None
        self._log("Starting the Table Structure Recognition Settings, the page opens in the browser...", "dim")
        if self._table_settings_timer is None:
            # Table settings saved in the viewer appear in TABLE SETTINGS without restarting the dashboard
            self._table_settings_timer = self.set_interval(2.0, self._refresh_table_settings)
        threading.Thread(target=self._watch_viewer, args=(self._viewer,), daemon=True).start()

    def _refresh_table_settings(self) -> None:
        select = self.query_one("#table-settings-select", Select)
        options = self._table_settings_options()
        if options != self._shown_table_settings:
            value = select.value
            self._shown_table_settings = options
            select.set_options(options)
            select.value = value if value in [v for _, v in options] else self._table_settings_name()

    def _watch_viewer(self, viewer: subprocess.Popen) -> None:
        """ Reads the output of the viewer (in a thread) and writes all of it to the log, marked with VIEWER_PREFIX, so that
            its messages and errors (such as a detection that fails on a sheet) are seen in the dashboard. """
        in_traceback = False
        for line in viewer.stdout:
            line = line.rstrip()
            if not line or line.startswith("Press Ctrl+C"):  # the viewer is stopped together with the dashboard
                continue
            if "http://" in line and self._viewer_url is None:
                self._viewer_url = line[line.index("http://"):].strip()
                self.call_from_thread(self._log, f"[ OK ]  Table Structure Recognition Settings: {self._viewer_url}", "ok")
                continue
            # A traceback is printed as a block: its continuation lines are indented, its last line is the exception
            in_traceback = line.startswith("Traceback") or (in_traceback and line.startswith((" ", "\t")))
            style = "fail" if in_traceback or (line and not line.startswith(" ") and "Error" in line.split(":")[0]) else classify_line(line)
            self.call_from_thread(self._log, f"{VIEWER_PREFIX}{line}", style or "dim")
        returncode = viewer.wait()
        if self._is_quitting:
            return
        if returncode in (0, -15):
            self.call_from_thread(self._log, f"{VIEWER_PREFIX}stopped", "dim")
        else:
            self.call_from_thread(self._log, f"[ FAIL ] The Table Structure Recognition Settings stopped (exit code {returncode}), see the output above.", "fail")

    def _set_status(self, stage: Stage, text: str, css_class: str) -> None:
        stage.status.set_classes(f"stage-status {css_class}")
        stage.status.update(text)

    def _set_progress(self, text: str) -> None:
        self.query_one("#progress", Label).update(text)

    def _start_pipeline(self) -> None:
        if not any(stage.checkbox.value for stage in self.stages):
            self._log("[ FAIL ] No stage is enabled.", "fail")
            return
        settings = self._collect_settings()
        if settings is None:
            return

        self._log("\n=== PIPELINE START ===", "header")
        self._remove_unsaved_copy()
        try:
            run_config = self._save_settings(settings, for_run=True)
        except (OSError, KeyError) as e:
            self._log(f"[ FAIL ] Could not save the settings: {e}", "fail")
            return
        if run_config is None:
            return
        self._run_config_path = run_config

        for stage in self.stages:
            stage.errors = 0
            stage.elapsed = 0.0
            if stage.checkbox.value:
                self._set_status(stage, "PENDING", "status-pending")
            else:
                self._set_status(stage, "SKIPPED", "status-skipped")

        self._aborted = False
        self._errors = []
        self._review_pages = []
        self._in_error = False
        self._set_progress("")
        self.screen.remove_class("has-errors")
        self.query_one("#run-btn", Button).disabled = True
        self.query_one("#abort-btn", Button).disabled = False
        self.run_worker(self._run_pipeline_worker, thread=True, exclusive=True, group="pipeline")

    def _abort_pipeline(self) -> None:
        self._aborted = True
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
        for stage in self._active_stages:
            self._set_status(stage, "ABORTED", "status-aborted")

    def _run_pipeline_worker(self) -> None:
        pipeline_start = time.monotonic()
        failed = False
        selected = [stage for stage in self.stages if stage.checkbox.value]
        stage_by_key = {stage.key: stage for stage in selected}

        try:
            self._elapsed_timer = self.call_from_thread(self.set_interval, 1.0, self._tick)
            try:
                command = build_pipeline_command([stage.key for stage in selected])
                self.call_from_thread(self._log, f"$ {' '.join(command)}", "dim")
                # Child stdout is a pipe, so Python would block-buffer it without this flag.
                env = {**os.environ, "PYTHONUNBUFFERED": "1", "METEOSAVER_CONFIG": str(self._run_config_path)}
                self._process = subprocess.Popen(
                    command, cwd=REPO_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
                )
                for line in self._process.stdout:
                    progress = parse_progress(line)
                    if progress is not None:
                        self._progress_text = progress
                        self._finish_active_stages()  # a sheet that failed never reported its module as done
                        self.call_from_thread(self._set_progress, progress)
                        self.call_from_thread(self._log, f"\n--- {progress} ---", "header")
                        continue

                    page = parse_review_marker(line)
                    if page is not None:
                        self._show_review_page(page)
                        continue

                    marker = parse_stage_marker(line)
                    if marker is None or marker[0] not in stage_by_key:
                        style = classify_line(line)
                        self._track_error(line.rstrip(), style == "error")
                        self.call_from_thread(self._log, line.rstrip(), style)
                        continue

                    stage, event = stage_by_key[marker[0]], marker[1]
                    if event == "start":
                        self._finish_active_stages()
                        self._begin(stage)
                    else:
                        self._finish_active_stages()
                returncode = self._process.wait()
            except Exception as e:
                self.call_from_thread(self._log, f"[ FAIL ] {type(e).__name__}: {e}", "fail")
                returncode = None
                failed = True

            self._stop_timer()

            if not self._aborted and (failed or returncode != 0):
                failed = True
                if returncode is not None:
                    reason = describe_exit(returncode)
                    self._track_error(reason, True)
                    self.call_from_thread(self._log, f"[ FAIL ] {reason}", "fail")
                for stage in self._active_stages:
                    self.call_from_thread(self._set_status, stage, "FAILED", "status-failed")

            if not failed and not self._aborted:
                self._finish_active_stages()
                total = time.monotonic() - pipeline_start
                self.call_from_thread(self._log, "\n=== TIMELINE ===", "header")
                for stage in selected:
                    self.call_from_thread(self._log, f"{stage.label:<32} {format_duration(stage.elapsed):>10}")
                    if stage.errors:
                        self.call_from_thread(
                            self._set_status, stage, f"⚠ {stage.errors} ERR  DONE {format_duration(stage.elapsed)}", "status-failed"
                        )
                    else:
                        self.call_from_thread(self._set_status, stage, f"DONE {format_duration(stage.elapsed)}", "status-done")
                self.call_from_thread(self._log, f"{'TOTAL':<32} {format_duration(total):>10}", "header")
                if not self._errors:
                    self.call_from_thread(self._log, "\nPipeline complete.", "ok")

            if self._errors and not self._aborted:
                self.call_from_thread(self._log_error_summary, failed)
            elif self._aborted:
                self.call_from_thread(self._log, "\n=== PIPELINE ABORTED ===", "warn")
        finally:
            self._active_stages = []
            self._process = None
            self.call_from_thread(self._reset_buttons)

    def _show_review_page(self, page: str) -> None:
        """ The first review page of a run is opened in the browser as soon as it is written; the others are only
            logged, so a run over many sheets does not open a tab for each. """
        self._review_pages.append(page)
        if len(self._review_pages) == 1:
            if open_in_browser(page):
                self.call_from_thread(self._log, f"Review page opened in the browser: {page}", "ok")
            else:
                self.call_from_thread(self._log, f"Review page (no browser could be started, open this file): {page}", "warn")
        else:
            self.call_from_thread(self._log, f"Review page: {page}", "dim")

    def _begin(self, stage: Stage) -> None:
        """ Called from the pipeline worker thread when a module starts on a sheet or station. """
        stage.started = time.monotonic()
        self._active_stages.append(stage)
        self.call_from_thread(self._set_status, stage, f"RUNNING {format_duration(stage.elapsed)}", "status-running")

    def _finish_active_stages(self) -> None:
        """ Called from the pipeline worker thread. A module runs once per sheet or station, so between
            those it waits with the time it took so far. """
        for stage in self._active_stages:
            stage.elapsed += time.monotonic() - stage.started
            if not self._aborted:
                self.call_from_thread(self._set_status, stage, f"WAITING {format_duration(stage.elapsed)}", "status-pending")
        self._active_stages = []

    def _track_error(self, line: str, is_error: bool) -> None:
        """ Called from the pipeline worker thread for every output line. An error is its first line plus
            the continuation lines after it (its traceback), every new error updates the alarm. """
        if not is_error:
            self._in_error = False
            return

        if self._in_error and line.startswith(ERROR_CONTINUATION):
            self._errors[-1][1].append(line)
            return

        self._in_error = True
        where = " / ".join([stage.label.strip() for stage in self._active_stages] + [self._progress_text]).strip(" /") or "PIPELINE"
        self._errors.append((where, [line]))
        for stage in self._active_stages:
            stage.errors += 1
        self.call_from_thread(self._raise_alarm, len(self._errors))

    def _raise_alarm(self, count: int) -> None:
        self.query_one("#alarm", Static).update(
            f"⚠  {count} ERROR{'S' if count != 1 else ''} IN THIS RUN  ⚠\nfull details in the log and in the summary at the end"
        )
        if not self.screen.has_class("has-errors"):
            self.screen.add_class("has-errors")
            self.notify("The pipeline reported an error, see the log.", title="ERROR", severity="error", timeout=10)

    def _log_error_summary(self, failed: bool) -> None:
        """ Repeats every error of the run in full at the end of the log, so none is lost in the output above. """
        count = len(self._errors)
        self._log(f"\n=== ⚠ {count} ERROR{'S' if count != 1 else ''} ===", "error")
        for number, (where, lines) in enumerate(self._errors, start=1):
            self._log(f"\n--- error {number}/{count} during {where} ---", "error")
            for line in lines:
                self._log(line, "error")
        outcome = "Pipeline FAILED" if failed else "Pipeline finished, but not everything went well"
        self._log(f"\n{outcome}: {count} error{'s' if count != 1 else ''}, listed above.", "error")

    def _tick(self) -> None:
        if self._aborted:
            return
        for stage in list(self._active_stages):
            running = stage.elapsed + time.monotonic() - stage.started
            self._set_status(stage, f"RUNNING {format_duration(running)}", "status-running")

    def _stop_timer(self) -> None:
        if self._elapsed_timer is not None:
            self.call_from_thread(self._elapsed_timer.stop)
            self._elapsed_timer = None

    def _reset_buttons(self) -> None:
        self.query_one("#run-btn", Button).disabled = False
        self.query_one("#abort-btn", Button).disabled = True

    def _remove_unsaved_copy(self) -> None:
        if self._unsaved_dir is not None:
            shutil.rmtree(self._unsaved_dir, ignore_errors=True)
            self._unsaved_dir = None

    def action_quit(self) -> None:
        self._is_quitting = True
        for process in (self._process, self._viewer):
            if process is not None and process.poll() is None:
                process.terminate()
        self._remove_unsaved_copy()
        self.exit()
