#!/usr/bin/env python
"""
MeteoSaver Table Structure Recognition Settings (the detection viewer): shows, instantly, what the table settings (table and
cell detection, row grouping) do to the detection of the table and its cells. Change a value with its slider and the sheet is detected again with the real pipeline code
(table_and_cell_detection_model.py); the result is drawn over the sheet, together with the intermediate steps of the detection.

The table settings are files in configurations/table_settings/ (see meteosaver_app/config_file.py). The viewer always starts
from table_settings_default.ini, which is never changed. "Save" asks for a name and writes a complete copy of the table settings,
with the new values, to configurations/table_settings/<name>.ini (comments are kept). Saved table settings can be opened again in
the viewer, and chosen for a run in the dashboard (TABLE SETTINGS), or with table_settings = <name> in the run settings.

Usage (in the main project directory):
    uv run table_settings
    uv run table_settings path/to/sheet1.jpg path/to/sheet2.jpg
or, equivalently, uv run python src/heuristic_viewer.py with the same arguments.
Without image paths, the sheets in full_datadir of the default run settings are listed. Images can also be dropped onto the page.

The page is served on 127.0.0.1 only, and every request has to carry the random token that is in the printed link.

The server is modelled on the tuner of Taulu (https://github.com/GhentCDH/taulu, src/taulu/web): a small JSON API on the standard
library HTTP server and a page without a build step. Each detection method is a Detector (see below), so that other methods,
such as Taulu, can be added next to the MeteoSaver heuristic later.
"""
import argparse
import base64
import itertools
import configparser
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
import webbrowser
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

SRC_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC_DIR))

from image_discovery import find_sheets
from meteosaver_app.config_file import (  # noqa: E402
    DEFAULT_RUN_SETTINGS,
    CROP_KEYS,
    DEFAULT_TABLE_SETTINGS,
    TABLE_SETTINGS_DIR,
    is_default,
    save_as,
    settings_names,
    settings_path,
)
from table_and_cell_detection_model import table_and_cell_detection

STATIC_DIR = SRC_DIR / "heuristic_viewer_static"
BASE_NAME = DEFAULT_TABLE_SETTINGS.stem  # The table settings the viewer starts from; never written to

DISPLAY_SIDE = 2400  # Longest side in pixels of the images sent to the browser (the detection itself runs on the full image)
MAX_PARALLEL_RUNS = 2  # Detections running at the same time
LOADED_IMAGE_CACHE = 4  # Full-resolution sheets kept in memory


# ---------------------------------------------------------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------------------------------------------------------

@dataclass
class Param:
    """ One setting of the configuration file, as a control in the page. """
    key: str
    group: str
    kind: str  # "int", "float" or "choice"
    min: float | None = None
    max: float | None = None
    step: float = 1
    choices: list[str] = field(default_factory=list)
    help: str = ""
    section: str = "TableAndCellDetection"
    odd: bool = False  # Only odd values (block size of the adaptive thresholding)
    transient: bool = False  # Only for the sheet that is shown: not read from or saved to the settings file; None when not used


@dataclass
class Group:
    name: str        # what the params refer to
    title: str = ""  # shown in the sidebar
    tip: str = ""
    view: str = ""   # "sheet" or "table": opened when that display is chosen and collapsed for the other; "" for both


class Detector:
    """ A table and cell detection method that the viewer can tune.

    A detector declares its parameters and turns a sheet plus a set of values into a result for the page:
        {"sheet": {...}, "table": {...}, "boxes": [...], "rejected": [...], "rows": [...], "stats": {...}}
    and the images of its intermediate steps (see layers()). Taulu can be added as a second Detector later. """
    name = ""
    label = ""
    groups: list[Group] = []
    params: list[Param] = []
    unused: dict[str, str] = {}  # Settings of the section that this method does not use, with the reason

    def run(self, sheet: "Sheet", values: dict) -> tuple[dict, dict]:
        """ Returns the result for the page and the intermediate images (name -> image), in the coordinates of the result. """
        raise NotImplementedError


# ---------------------------------------------------------------------------------------------------------------------------
# The MeteoSaver heuristic (image_preprocessing_module.py and table_and_cell_detection_model.py)
# ---------------------------------------------------------------------------------------------------------------------------

def binarize(gray, block_size, offset):
    """ The binarization of image_preprocessing_module.image_preprocessing, on an image that is already loaded. """
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, block_size, offset)


class MeteoSaverHeuristic(Detector):
    name = "meteosaver"
    label = "MeteoSaver heuristic (OpenCV)"
    groups = [
        Group("Binarization", "1 · Black and white (binarization)",
              "Start here: the black-and-white sheet is what every next step works on. Choose the 'Black and white' view."),
        Group("Deskew", "2 · Straighten the sheet (deskew)", "The sheet is rotated so that its ruled lines are horizontal, around the centre of the table outline, before the "
                        "table is cut out. The rotation applied is in the statistics. Then the ink is smoothed.", view="sheet"),
        Group("Table location", "3 · Find and crop the table", "The table is the largest outline on the sheet (yellow when the whole sheet is shown). The crop values cut the headers "
                                "and row labels off it (blue): drag the edges of the blue crop when the whole sheet is shown, or use the sliders. If the outline is larger than the maximum table size, a fixed crop is used instead.", view="sheet"),
        Group("Line removal", "4 · Remove the ruled lines",
              "The ruled lines are removed so that only the handwriting is left. Choose the 'Ruled lines found' and 'Without ruled lines' views.", view="table"),
        Group("Cell size", "5 · Keep cells by size", "Blobs of handwriting outside these sizes are rejected (shown dashed). Tall and wide blobs are first cut at the "
                           "maximum height and width. The histograms below show the sizes of all blobs.", view="table"),
        Group("Row grouping", "6 · Group the cells into rows",
              "How the cells are grouped into rows in the transcription module ([Transcription] section). Shown by the 'Rows' overlay.", view="table"),
    ]
    params = [
        Param("binarization_block_size", "Binarization", "int", 3, 301, 2, odd=True,
              help="Size in pixels of the region whose mean intensity is the threshold for each pixel. Larger blocks follow the light "
                   "differences across the sheet less closely; smaller blocks can break up thick or light handwriting."),
        Param("binarization_offset", "Binarization", "int", -20, 40, 1,
              help="Subtracted from the mean intensity. Higher values give fewer black pixels: less noise, but light handwriting can disappear."),
        Param("deskew", "Deskew", "choice", choices=["auto", "fixed", "off"],
              help="auto: find the rotation of each sheet from its ruled lines, starting from deskew_start_angle. fixed: rotate every "
                   "sheet by deskew_start_angle. off: leave the sheets as they are."),
        Param("deskew_start_angle", "Deskew", "float", -15, 15, 0.1,
              help="The typical rotation (degrees, counter-clockwise) of these sheets, set by hand when they are all rotated the same "
                   "way (e.g. photographed at a slant). With auto, each sheet is fine-tuned from there."),
        Param("max_deskew_angle", "Deskew", "float", 0.5, 10, 0.5,
              help="Largest difference (degrees, either way) from deskew_start_angle that auto looks for. If the best angle is at this "
                   "limit, no clear angle was found (e.g. no ruled lines) and the sheet is rotated by deskew_start_angle."),
        Param("manual_deskew_angle", "Deskew", "float", -15, 15, 0.05, transient=True,
              help="Try a rotation by hand (degrees, counter-clockwise) for the shown sheet only, used exactly as given. It is not "
                   "saved. To change the rotation of all sheets, use deskew_start_angle."),
        Param("ink_smoothing", "Deskew", "int", 0, 15, 1,
              help="Size in pixels of a blur of the binarized sheet, after the rotation. It softens the edges of the ink, so that the "
                   "strokes of a number join into one blob (one cell). 0: none. Even sizes are rounded up to the next odd size."),
        Param("max_table_width", "Table location", "int", 500, 8000, 50,
              help="Largest expected width of the detected table. A wider outline is taken as a failed detection (e.g. the page border), "
                   "and a fixed crop around the centre of the sheet is used instead."),
        Param("max_table_height", "Table location", "int", 500, 8000, 50, help="Largest expected height of the detected table (see the width)."),
        Param("crop_top", "Table location", "int", 0, 1500, 5,
              help="Pixels cut off at the top of the table outline (the header rows): a larger value moves the top edge of the crop down. "
                   "Or drag the top edge of the blue crop when the whole sheet is shown."),
        Param("crop_bottom", "Table location", "int", 0, 1500, 5,
              help="Pixels cut off at the bottom of the table outline: a larger value moves the bottom edge of the crop up. "
                   "Or drag the bottom edge of the blue crop when the whole sheet is shown."),
        Param("crop_left", "Table location", "int", 0, 1500, 5,
              help="Pixels cut off at the left of the table outline (the date and pentad columns): a larger value moves the left edge "
                   "of the crop to the right. Or drag the left edge of the blue crop when the whole sheet is shown."),
        Param("crop_right", "Table location", "int", 0, 1500, 5,
              help="Pixels cut off at the right of the table outline: a larger value moves the right edge of the crop to the left. "
                   "Or drag the right edge of the blue crop when the whole sheet is shown."),
        Param("line_kernel_divisor_vertical", "Line removal", "int", 5, 200, 1,
              help="Vertical lines are strokes of at least (table width / divisor) pixels. A smaller divisor only finds longer lines: less "
                   "handwriting is mistaken for a line, but broken lines are missed (and then detected as cells)."),
        Param("line_kernel_divisor_horizontal", "Line removal", "int", 5, 200, 1, help="As the vertical divisor, for horizontal lines."),
        Param("line_dilation_iterations_vertical", "Line removal", "int", 1, 30, 1,
              help="How much the found vertical lines are extended, which bridges the gaps in broken or dotted lines."),
        Param("line_dilation_iterations_horizontal", "Line removal", "int", 1, 30, 1, help="As the vertical iterations, for horizontal lines."),
        Param("min_cell_width_threshold", "Cell size", "int", 1, 400, 1, help="Narrower blobs are rejected."),
        Param("max_cell_width_threshold", "Cell size", "int", 1, 600, 1,
              help="Wider blobs are first cut into pieces of this width, then pieces that are still wider are rejected."),
        Param("min_cell_height_threshold", "Cell size", "int", 1, 200, 1,
              help="Lower blobs are rejected. Also used, with the minimum width, to find the table outline."),
        Param("max_cell_height_threshold", "Cell size", "int", 1, 300, 1,
              help="Taller blobs are first cut into pieces of this height (about one row), then pieces that are still taller are rejected."),
        Param("row_grouping", "Row grouping", "choice", choices=["columnwise", "kmeans"], section="Transcription",
              help="columnwise: column by column, using complete columns as a reference (robust for tilted sheets). "
                   "kmeans: clustering of the midpoints of the cells (the original method). The number of rows comes from the file name "
                   "(days of the month + 12), or 43 if the name is not STN_YYYYMM_SF."),
    ]
    unused = {
        "space_height_threshold": "only used by add_missing_rois, which the pipeline does not call",
        "space_width_threshold": "only used by add_missing_rois, which the pipeline does not call",
        "max_cell_height_per_box": "only used by add_missing_rois, which the pipeline does not call",
        "no_of_rows": "not used by the detection (the transcription takes the number of rows from the file name)",
        "no_of_columns": "not used by the detection (the row grouping uses 24 columns)",
        "no_of_rows_including_headers": "used by the transcription only",
    }

    def __init__(self):
        self._binarized = OrderedDict()  # (sheet id, block size, offset) -> binarized sheet
        self._lock = threading.Lock()
        self._transcription = None

    def binarized(self, sheet, values):
        block = int(values["binarization_block_size"]) | 1
        key = (sheet.id, block, int(values["binarization_offset"]))
        with self._lock:
            if key in self._binarized:
                self._binarized.move_to_end(key)
                return self._binarized[key]
        image = binarize(sheet.gray, block, key[2])
        with self._lock:
            self._binarized[key] = image
            while len(self._binarized) > 6:
                self._binarized.popitem(last=False)
        return image

    def transcription_module(self):
        # transcription.py loads the OCR libraries (a few seconds), so it is only imported when the rows are first needed
        if self._transcription is None:
            import transcription
            self._transcription = transcription
        return self._transcription

    def run(self, sheet, values):
        v = {p.key: values[p.key] for p in self.params}
        ints = {p.key: int(v[p.key]) for p in self.params if p.kind == "int"}
        stages = {}
        output_dir = tempfile.mkdtemp(prefix="meteosaver_viewer_")  # table_and_cell_detection writes (and reads back) an image there
        try:
            detected = table_and_cell_detection(
                sheet.gray, self.binarized(sheet, v).copy(), sheet.image, "viewer", sheet.name, output_dir,
                clip_up=ints["crop_top"], clip_down=ints["crop_bottom"], clip_left=ints["crop_left"], clip_right=ints["crop_right"],
                max_table_width=ints["max_table_width"], max_table_height=ints["max_table_height"],
                min_cell_width_threshold=ints["min_cell_width_threshold"], min_cell_height_threshold=ints["min_cell_height_threshold"],
                max_cell_width_threshold=ints["max_cell_width_threshold"], max_cell_height_threshold=ints["max_cell_height_threshold"],
                space_height_threshold=0, space_width_threshold=0, max_cell_height_per_box=0, no_of_rows=0, no_of_columns=0,
                line_kernel_divisor_vertical=ints["line_kernel_divisor_vertical"],
                line_kernel_divisor_horizontal=ints["line_kernel_divisor_horizontal"],
                line_dilation_iterations_vertical=ints["line_dilation_iterations_vertical"],
                line_dilation_iterations_horizontal=ints["line_dilation_iterations_horizontal"],
                deskew=v["deskew"], max_deskew_angle=float(v["max_deskew_angle"]), deskew_angle=v["manual_deskew_angle"],
                deskew_start_angle=float(v["deskew_start_angle"]),
                ink_smoothing=ints["ink_smoothing"],
                stages=stages)
        finally:
            shutil.rmtree(output_dir, ignore_errors=True)

        sheet_info = {
            "width": sheet.width, "height": sheet.height,
            "table_detection": stages.get("table_detection"),
            "largest_contour_box": stages.get("largest_contour_box"),
            "table_region": stages.get("table_region"),
            "deskew_angle": stages.get("deskew_angle", 0.0),
            "deskew": stages.get("deskew"),
        }
        # The sheet as the table was detected on: rotated by the deskewing
        sheet_layers = {"sheet:original": stages["sheet_original"], "sheet:binarized": stages["sheet_binarized"]}
        deskew_stats = {"deskew_angle": round(stages.get("deskew_angle", 0.0), 2), "deskew": stages.get("deskew")}
        if detected is None:
            return {"sheet": sheet_info, "table": None, "stats": {**deskew_stats, "table_detection": stages.get("table_detection")},
                    "error": "No table: the crop of the table is empty (check the clip values)."}, sheet_layers

        contours, binarized_table, _, original_table, _ = detected
        height, width = original_table.shape[:2]
        kept = [list(map(int, b)) for b in stages["kept_boxes"]]
        kept_set = {tuple(b) for b in kept}
        rejected = [list(map(int, b)) for b in stages["all_boxes"] if tuple(b) not in kept_set]

        rows, row_info = [], {}
        if contours:
            rows, row_info = self.rows(contours, sheet.name, v["row_grouping"])

        sizes = [b[2:] for b in stages["all_boxes"]]
        result = {
            "sheet": sheet_info,
            "table": {"width": width, "height": height},
            "boxes": kept,
            "rejected": rejected,
            "rows": rows,
            "sizes": sizes,
            "stats": {
                **deskew_stats,
                "table_detection": stages.get("table_detection"),
                "table_size": f"{width} × {height}",
                "blobs": len(stages["all_boxes"]),
                "kept": len(kept),
                "rejected": len(rejected),
                **row_info,
            },
        }
        layers = {
            "original": original_table,
            "binarized": binarized_table,
            "lines": stages["lines"],
            "without_lines": stages["without_lines"],
            "text_only": stages["text_only"],
            "blobs": stages["blobs"],
            **sheet_layers,
        }
        return result, layers

    def rows(self, contours, filename, row_grouping):
        """ The rows as the transcription module makes them (transcription.transcription): grouped, sorted, padded for short months,
            and completed with the boxes that add_missing_boxes inserts in the gaps. """
        t = self.transcription_module()
        organize = t.organize_contours_columnwise if row_grouping == "columnwise" else t.organize_contours_midpoint
        organized = organize(contours, filename)
        sorted_rows = sorted(organized, key=lambda row: t.calculate_trimmed_mean([cv2.boundingRect(c)[1] + cv2.boundingRect(c)[3] // 2 for c in row]) if row else 0)
        max_rows = t.get_max_rows_from_filename(filename)
        missing_rows = 43 - max_rows
        if missing_rows > 0:
            sorted_rows = sorted_rows[:-2] + [[None]] * missing_rows + sorted_rows[-2:]
        detected = {cv2.boundingRect(c) for c in contours}
        completed = t.add_missing_boxes(sorted_rows)

        rows = []
        for row in completed:
            if len(row) == 1 and row[0] is None:
                rows.append(None)
                continue
            boxes = []
            for c in row:
                # add_missing_boxes turns every box into a polygon of its 4 corners, whose bounding rectangle is 1 pixel wider and higher
                x, y, w, h = (int(v) for v in cv2.boundingRect(c))
                box = (x, y, w - 1, h - 1)
                boxes.append([*box, 0 if box in detected else 1])
            rows.append(boxes)
        filled = [r for r in rows if r]
        return rows, {
            "expected_rows": max_rows,
            "rows": len(filled),
            "cells_in_rows": sum(len(r) for r in filled),
            "added_boxes": sum(b[4] for r in filled for b in r),
            "full_rows": sum(1 for r in filled if sum(1 - b[4] for b in r) >= 24),
        }


DETECTORS = {d.name: d for d in [MeteoSaverHeuristic()]}


# ---------------------------------------------------------------------------------------------------------------------------
# Sheets
# ---------------------------------------------------------------------------------------------------------------------------

class Sheet:
    """ An image of a data sheet. The full image is loaded when it is needed and a few are kept in memory. """
    _cache: "OrderedDict[str, tuple]" = OrderedDict()
    _lock = threading.Lock()

    def __init__(self, id, name, group, path=None, data=None):
        self.id, self.name, self.group, self.path, self._data = id, name, group, path, data

    def _load(self):
        with Sheet._lock:
            if self.id in Sheet._cache:
                Sheet._cache.move_to_end(self.id)
                return Sheet._cache[self.id]
        image = cv2.imread(str(self.path)) if self._data is None else cv2.imdecode(np.frombuffer(self._data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Cannot read the image {self.path or self.name}")
        loaded = (image, cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
        with Sheet._lock:
            Sheet._cache[self.id] = loaded
            while len(Sheet._cache) > LOADED_IMAGE_CACHE:
                Sheet._cache.popitem(last=False)
        return loaded

    @property
    def image(self):
        return self._load()[0]

    @property
    def gray(self):
        return self._load()[1]

    @property
    def height(self):
        return self.image.shape[0]

    @property
    def width(self):
        return self.image.shape[1]

    def describe(self):
        return {"id": self.id, "name": self.name, "group": self.group}


def format_value(value):
    """ A value as it is written in a settings file: 3.0 as 3, 2.5 as 2.5. """
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def encode_image(image, max_side=DISPLAY_SIDE, quality=85):
    """ JPEG data URL of an image, made smaller for the browser. The page stretches it back to the full size. """
    height, width = image.shape[:2]
    scale = min(1.0, max_side / max(height, width))
    if scale < 1:
        image = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    _, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return {"url": "data:image/jpeg;base64," + base64.b64encode(encoded.tobytes()).decode(), "width": width, "height": height}


# ---------------------------------------------------------------------------------------------------------------------------
# The application: the methods the page calls (POST /api/<method>)
# ---------------------------------------------------------------------------------------------------------------------------

SHEET_IDS = itertools.count(1)


class RpcError(Exception):
    pass


class ViewerApp:
    def __init__(self, image_paths: list[Path], base_config: Path = DEFAULT_TABLE_SETTINGS, configurations_dir: Path = TABLE_SETTINGS_DIR):
        self.base_config = base_config
        self.configurations_dir = configurations_dir
        self.sheets: dict[str, Sheet] = {}
        self.messages: list[str] = []
        self._lock = threading.Lock()
        self._runs = threading.Semaphore(MAX_PARALLEL_RUNS)
        self._latest_generation: dict[tuple[str, str], int] = {}  # (page, sheet id) -> generation of the last request
        self._last_layers: dict[str, tuple[str, dict]] = {}  # sheet id -> (values key, intermediate images) of the last run

        if image_paths:
            for path in image_paths:
                self._add(Sheet(self._new_id(), path.name, "command line", path=path))
        else:
            data_dir = self.read_config(DEFAULT_RUN_SETTINGS)["Directories"].get("full_datadir", "").strip()
            by_station, self.messages = find_sheets(data_dir)
            for station, paths in by_station.items():
                for path in paths:
                    self._add(Sheet(self._new_id(), os.path.basename(path), station, path=Path(path)))

    def _new_id(self):
        # Unique in the process: the cache of loaded sheets (Sheet._cache) is shared by all ViewerApps
        return f"s{next(SHEET_IDS)}"

    def _add(self, sheet):
        self.sheets[sheet.id] = sheet
        return sheet

    @staticmethod
    def read_config(path):
        config = configparser.ConfigParser()
        config.optionxform = str
        config.read(path, encoding="utf-8")
        return config

    def config_path(self, name):
        """ The file of table settings: configurations/table_settings/<name>.ini. """
        try:
            return settings_path(self.configurations_dir, str(name))
        except ValueError as e:
            raise RpcError(str(e))

    def saved_configurations(self):
        """ The names of all table settings, the default first. """
        return settings_names(self.configurations_dir)

    def file_values(self, detector, path=None):
        """ The values in a configuration file, or the default of the pipeline (main.py) for a missing one. """
        config = self.read_config(path or self.base_config)
        defaults = {"binarization_block_size": 51, "binarization_offset": 6, "line_kernel_divisor_vertical": 50,
                    "line_kernel_divisor_horizontal": 60, "line_dilation_iterations_vertical": 5,
                    "line_dilation_iterations_horizontal": 5, "row_grouping": "kmeans"}
        values = {}
        defaults.update(deskew="auto", deskew_start_angle=0.0, max_deskew_angle=3.0, ink_smoothing=3)
        for p in detector.params:
            if p.transient:
                values[p.key] = None
                continue
            raw = config.get(p.section, p.key, fallback=None)
            if raw is None and p.key in CROP_KEYS:  # older settings files: clip_up, ...
                raw = config.get(p.section, CROP_KEYS[p.key], fallback=None)
            raw = raw.split("#")[0].strip() if raw is not None else None
            if raw in (None, ""):
                values[p.key] = defaults.get(p.key, p.min if p.kind != "choice" else p.choices[0])
            elif p.kind == "int":
                values[p.key] = int(raw)
            elif p.kind == "float":
                values[p.key] = float(raw)
            else:
                values[p.key] = raw
        return values

    def _detector(self, params):
        name = params.get("detector", "meteosaver")
        if name not in DETECTORS:
            raise RpcError(f"Unknown detection method: {name}")
        return DETECTORS[name]

    def _sheet(self, params):
        sheet = self.sheets.get(params.get("id"))
        if sheet is None:
            raise RpcError("Unknown image")
        return sheet

    # --- methods -----------------------------------------------------------------------------------------------------------

    def rpc_load(self, params):
        detectors = [{"name": d.name, "label": d.label, "groups": [asdict(g) for g in d.groups], "params": [asdict(p) for p in d.params]}
                     for d in DETECTORS.values()]
        return {"base_name": BASE_NAME, "configurations_dir": str(self.configurations_dir), "detectors": detectors,
                "configurations": self.saved_configurations(), "configuration": self.rpc_open_configuration({"name": BASE_NAME}),
                "sheets": [s.describe() for s in self.sheets.values()], "messages": self.messages}

    def rpc_configurations(self, params):
        return self.saved_configurations()

    def rpc_open_configuration(self, params):
        """ The values of table settings (the default or saved ones), for every detection method. """
        name = params.get("name", BASE_NAME)
        path = self.config_path(name)
        if not path.exists():
            raise RpcError(f"Configuration not found: {path}")
        config = self.read_config(path)
        return {"name": name, "path": str(path), "detectors": {d.name: {
            "values": self.file_values(d, path),
            "unused": [{"key": k, "value": config.get("TableAndCellDetection", k, fallback="").split("#")[0].strip(), "reason": r}
                       for k, r in d.unused.items()],
        } for d in DETECTORS.values()}}

    def rpc_add_image(self, params):
        name, data = params.get("name", "image"), params.get("data", "")
        try:
            raw = base64.b64decode(data.split(",", 1)[1])
        except (IndexError, ValueError):
            raise RpcError("Not an image")
        sheet = self._add(Sheet(self._new_id(), name, "added", data=raw))
        try:
            _ = sheet.image  # read it now, to report an unreadable image
        except ValueError as e:
            del self.sheets[sheet.id]
            raise RpcError(str(e))
        return sheet.describe()

    def rpc_run(self, params):
        """ Detects the table and cells of a sheet with the given values. A request that is older than the last one of the same
            page for this sheet is dropped (the sliders send a new one for every change). """
        sheet, detector = self._sheet(params), self._detector(params)
        generation = int(params.get("generation", 0))
        latest = (str(params.get("client", "")), sheet.id)
        with self._lock:
            if generation < self._latest_generation.get(latest, -1):
                return {"stale": True}
            self._latest_generation[latest] = generation
        values = self._values(detector, params.get("values", {}))
        with self._runs:
            if generation < self._latest_generation.get(latest, -1):
                return {"stale": True}
            start = time.perf_counter()
            result, layers = detector.run(sheet, values)
            result["seconds"] = round(time.perf_counter() - start, 2)
        self._last_layers[sheet.id] = (self._key(detector, values), layers)
        result["layer"] = self._layer_image(detector, sheet, values, params.get("layer", "original"))
        return result

    def rpc_layer(self, params):
        """ One image: of the whole sheet ('sheet:original', 'sheet:binarized') or of a step of the last detection. """
        sheet, detector = self._sheet(params), self._detector(params)
        values = self._values(detector, params.get("values", {}))
        return self._layer_image(detector, sheet, values, params.get("layer", "original"))

    def rpc_save(self, params):
        """ Saves the values as configurations/table_settings/<name>.ini: a copy of the table settings they were opened from
            (source), with the new values. The default is never written to. An existing file is only replaced with overwrite. """
        detector = self._detector(params)
        name = str(params.get("name", "")).strip()
        if name.lower().endswith(".ini"):
            name = name[:-4].strip()
        if not name:
            raise RpcError("Give the table settings a name")
        target = self.config_path(name)
        source = self.config_path(str(params.get("source", BASE_NAME)))
        if is_default(target):
            raise RpcError(f"{target.name} is the default and is never changed: choose another name")
        if target.exists() and not params.get("overwrite"):
            return {"exists": True, "name": name, "path": str(target)}
        values = self._values(detector, params.get("values", {}), source)
        save_as(source, target, {(p.section, p.key): format_value(values[p.key]) for p in detector.params if not p.transient})
        return {"saved": True, "name": name, "path": str(target), "configurations": self.saved_configurations()}

    # --- helpers -----------------------------------------------------------------------------------------------------------

    def _values(self, detector, sent, path=None):
        values = self.file_values(detector, path)
        for p in detector.params:
            if p.key not in sent:
                continue
            if sent[p.key] is None and p.transient:
                values[p.key] = None
            elif p.kind == "int":
                x = int(round(float(sent[p.key])))
                if p.odd and x % 2 == 0:
                    x += 1
                values[p.key] = max(int(p.min), min(int(p.max), x))
            elif p.kind == "float":
                values[p.key] = round(max(float(p.min), min(float(p.max), float(sent[p.key]))), 4)
            elif sent[p.key] in p.choices:
                values[p.key] = sent[p.key]
        return values

    def _key(self, detector, values):
        return json.dumps([detector.name, values], sort_keys=True)

    def _layer_image(self, detector, sheet, values, layer):
        key = self._key(detector, values)
        cached = self._last_layers.get(sheet.id)
        if cached is None or cached[0] != key:
            _, layers = detector.run(sheet, values)
            self._last_layers[sheet.id] = (key, layers)
        else:
            layers = cached[1]
        if layer not in layers:
            return None
        image = layers[layer]
        if layer not in ("original", "binarized", "sheet:original", "sheet:binarized"):
            image = 255 - image  # the masks are white on black: show them as black ink on white paper
        return {"name": layer, **encode_image(image)}

    def dispatch(self, method, params):
        handler = getattr(self, f"rpc_{method}", None)
        if handler is None:
            raise RpcError(f"Unknown method: {method}")
        return handler(params)


# ---------------------------------------------------------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------------------------------------------------------

STATIC_FILES = {"/": ("index.html", "text/html; charset=utf-8"),
                "/viewer.js": ("viewer.js", "text/javascript; charset=utf-8"),
                "/viewer.css": ("viewer.css", "text/css; charset=utf-8")}


def make_handler(app: ViewerApp, token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass  # quiet: every slider change is a request

        def _send(self, status, body: bytes, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status, obj):
            self._send(status, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path in STATIC_FILES:
                file, content_type = STATIC_FILES[path]
                self._send(200, (STATIC_DIR / file).read_bytes(), content_type)
            elif path == "/favicon.ico":
                self._send(204, b"", "text/plain")
            else:
                self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            if not self.path.startswith("/api/"):
                return self._send(404, b"Not found", "text/plain")
            if not secrets.compare_digest(self.headers.get("X-Viewer-Token", ""), token):
                return self._json(403, {"error": "bad token: open the link printed in the terminal"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                params = json.loads(self.rfile.read(length) or b"{}")
                result = app.dispatch(self.path[len("/api/"):], params)
                self._json(200, {"result": result})
            except (RpcError, json.JSONDecodeError) as e:
                self._json(400, {"error": str(e)})
            except Exception as e:
                traceback.print_exc()
                self._json(500, {"error": f"{type(e).__name__}: {e}"})

    return Handler


def serve(app: ViewerApp, port=0, open_browser=True):
    token = secrets.token_urlsafe(16)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app, token))
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_address[1]}/#token={token}"
    print(f"MeteoSaver Table Structure Recognition Settings: {url}", flush=True)
    print(f"Starting from {app.base_config}; table settings are saved in {app.configurations_dir}/  ({len(app.sheets)} images)")
    print("Press Ctrl+C to stop.", flush=True)
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main():
    parser = argparse.ArgumentParser(description="MeteoSaver Table Structure Recognition Settings: tune the table and cell detection settings")
    parser.add_argument("images", nargs="*", type=Path, help="Images of sheets (default: the sheets in full_datadir of the default run settings)")
    parser.add_argument("--port", type=int, default=0, help="Port (default: a free one)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the page in the browser")
    args = parser.parse_args()
    if not DEFAULT_TABLE_SETTINGS.exists():
        parser.error(f"Table settings not found: {DEFAULT_TABLE_SETTINGS}")
    app = ViewerApp([p.resolve() for p in args.images])
    # Import the transcription module (for the rows) in the background, so that the first detection does not wait for it
    threading.Thread(target=DETECTORS["meteosaver"].transcription_module, daemon=True).start()
    serve(app, args.port, not args.no_browser)


if __name__ == "__main__":
    main()
