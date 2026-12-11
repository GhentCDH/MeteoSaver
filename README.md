# MeteoSaver

MeteoSaver transcribes handwritten historical weather data sheets into
structured hydroclimate data. It detects tables and cells in scanned sheets,
reads the cells with an OCR/HTR model, applies QA/QC checks, and can format
the results for analysis or upload.

## Documentation

- [Installing MeteoSaver](docs/installation.md): full installation with uv,
  or with Python and pip
- [Using the dashboard](docs/dashboard.md)
- [Using the Table Structure Recognition Settings](docs/table_structure_settings.md)

## Quick start

### 1. Install the environment

MeteoSaver is tested with Python 3.12 and uses [uv](https://docs.astral.sh/uv/)
to create and manage its environment. Install uv first, then run this from
the repository root:

```bash
uv sync
```

This creates `.venv` and installs the locked dependencies from `uv.lock`.

### 2. Configure an input run

The settings are in [`configurations/`](configurations/), split in two kinds
of files:

| Folder | What it holds | Edited with |
| --- | --- | --- |
| `configurations/run_settings/` | Run settings: directories, OCR/HTR model, QA/QC, data formatting, run mode | the dashboard |
| `configurations/table_settings/` | Table settings: the layout of the sheets (table and cell detection, row grouping) | the Table Structure Recognition Settings |

Each folder has a default, `run_settings_default.ini` and
`table_settings_default.ini`. **Do not change the defaults**: they are the
starting point of every configuration, and MeteoSaver never writes to them.
Make a copy under another name in the same folder (or save one from the
dashboard or the Table Structure Recognition Settings) and change that. A run settings file names the
table settings it uses with `table_settings = <name>` in `[General]`.

In your run settings, check at minimum:

- `[General]`: use `local` for sequential processing on a computer, or
  `hpc` for multiprocessing on a cluster, and the `table_settings` to use.
- `[Directories]`: set `full_datadir` to the directory containing the sheet
  images and set the input/output and metadata paths. Image files can be
  nested in station folders; supported extensions include `.jpg`, `.jpeg`,
  `.png`, `.tif`, `.tiff`, and `.bmp`.
- `[Transcription]`: select the OCR/HTR model and set its model-specific
  options.
- `[QAQC]` and `[DataFormatting]`: adjust the columns, thresholds, sheet
  layout, and date settings for your data.

The table settings (cropping, table and cell dimensions, line removal, row
grouping) are easiest to tune with the Table Structure Recognition Settings, see
[Tune the table and cell detection](#tune-the-table-and-cell-detection).

Paths are interpreted from the directory in which the command is run, so run
MeteoSaver from the repository root or use absolute paths. The checked-in
default run settings are an example for the sample data in `data/`; their
`full_datadir` is machine-specific and should be changed (in a copy) on
another computer.

### 3. Start the dashboard

The terminal dashboard is the easiest way to run MeteoSaver:

```bash
uv run meteosaver
```

The dashboard shows, from top to bottom, the paths (images and results), the
stages to run, and the settings: the table settings first (with a
**TABLE STRUCTURE RECOGNITION SETTINGS** button that opens the page to tune
them), then the run settings with their OCR and QA/QC values. Start the
pipeline and follow its progress and log output on the right. Changed settings are saved
with **SAVE RUN SETTINGS**, or when a run starts: into the selected run settings file, or,
for the default (which is never changed), only as new run settings under the name given in
**SAVE RUN SETTINGS AS**. Changed default settings can also be run straight away without a
name: the run then uses them unsaved, and the dashboard warns that they are not saved
(see [Saving the settings](docs/dashboard.md#saving-the-settings)). The table settings are only chosen in the dashboard;
they are tuned in the Table Structure Recognition Settings. Settings not shown in the dashboard
are edited in a copy of the run settings file.

![The MeteoSaver dashboard](assets/README/install-system-check.png)


To start with other run settings:

```bash
uv run meteosaver --config configurations/run_settings/<name>.ini
```

The equivalent command, useful when the editable script entry point is not
available, is:

```bash
uv run python src/tui.py
```

## Tune the table and cell detection

The Table Structure Recognition Settings (the detection viewer) show,
instantly, what the table settings do to the detection of the table and its
cells. Open them with the **TABLE STRUCTURE RECOGNITION SETTINGS** button in
the dashboard, or on their own:

```bash
uv run table_settings
uv run table_settings path/to/sheet1.jpg path/to/sheet2.jpg
```

(equivalently `uv run python src/heuristic_viewer.py`, with the same arguments).

It opens a page in the browser (served on `127.0.0.1` only) with a slider for
each setting. Every change runs the real detection code again on the selected
sheet (about half a second for a 6000 × 4000 px sheet) and draws the result.
The settings are grouped in the order the detection applies them (1 · black
and white, 2 · straighten, 3 · find and crop the table, 4 · remove the ruled
lines, 5 · keep cells by size, 6 · group the cells into rows). Under
**Display** you choose what is shown, and with **View** which image: the
original or one of the intermediate steps.

- **Whole sheet**: the detected table outline and the table crop, over the
  original or black-and-white sheet. Drag the edges of the blue crop to set
  `crop_top`, `crop_bottom`, `crop_left` and `crop_right` (the pixels cut off
  each side of the detected outline; older settings files call them
  `clip_up`, `clip_down`, `clip_left` and `clip_right`, which are still read).
- **Cropped table**: the detected cells, the blobs rejected by the size
  filter, and the rows as the transcription module groups them, over each
  intermediate step (black and white, ruled lines found, without ruled lines,
  handwriting only, blobs).
- Histograms of the blob widths and heights, with the size thresholds.
- A scale bar and the cursor position in pixels of the full-size image (the
  unit of every setting). Shift + drag measures a distance and its width and
  height, e.g. to compare a cell with the cell size thresholds.

Without image paths it lists the sheets in `full_datadir` of the default run
settings. More images can be dropped onto the page.

The viewer always starts from `table_settings_default.ini` and never changes
it. **Save table settings** asks for a name and writes a complete copy of the
table settings, with the new values and all comments, to
`configurations/table_settings/<name>.ini`. Saved table settings can be
opened again from the **Table settings** menu in the viewer, and chosen for a
run in the dashboard (**TABLE SETTINGS**) or with `table_settings = <name>` in
the run settings.

## Run without the dashboard

The pipeline can also be started directly:

```bash
uv run python src/main.py
```

By default this runs transcription, clean-up, quality control, data
formatting, and validation. The review-page stage is opt-in. Select a subset
of stages with `--stages`:

```bash
uv run python src/main.py --stages transcription cleanup qaqc formatting
uv run python src/main.py --stages qaqc formatting validation
```

Available stages are:

| Stage             | What it does                                                                                                                           |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `transcription` | Preprocesses each sheet, detects tables/cells, and transcribes the cells.                                                              |
| `cleanup`       | Normalizes transcribed values and performs single-value checks; it does not recalculate values.                                        |
| `qaqc`          | Runs clean-up plus cross-checks that recalculate and confirm values, such as totals, averages, and temperature relationships.          |
| `formatting`    | Uses the checked values to create final time-series outputs, including Excel and Station Exchange Format (SEF) files where configured. |
| `validation`    | Compares MeteoSaver output with manually transcribed data when it is available.                                                        |
| `review`        | Writes a browser review page for each sheet; it is not selected by default and requires GLM-OCR.                                       |

Stages that are omitted use files already present in the configured result
directories. Run `qaqc` rather than `cleanup` when you want the recalculating
cross-checks; `qaqc` includes clean-up.

### Using other run settings with the pipeline

`src/main.py` reads `configurations/run_settings/run_settings_default.ini`
by default, together with the table settings it names. To use other run
settings, set `METEOSAVER_CONFIG`:

```bash
METEOSAVER_CONFIG=configurations/run_settings/<name>.ini \
  uv run python src/main.py --stages transcription qaqc formatting
```

A single configuration file in the old format, with its own
`[TableAndCellDetection]` section and no `table_settings`, still works.

The dashboard’s `--config` option and the pipeline’s `METEOSAVER_CONFIG`
environment variable are separate mechanisms.

## OCR/HTR requirements

The default model is GLM-OCR:

```ini
[Transcription]
ocr_model = GLM-OCR
glm_model = GhentCDH/GLM-OCR-MeteoSaver
```

The model is downloaded from Hugging Face on first use (approximately 2.2 GB)
and cached locally. A GPU is strongly recommended. Reduce `glm_batch_size` if
the model runs out of GPU memory. On an HPC system, `glm_python` can point to
a separate Python environment containing the GLM-OCR dependencies.

Tesseract is an alternative, but the Tesseract executable is not a Python
dependency. Install it separately, copy the required trained data file from
[`OCR_HTR_models/`](OCR_HTR_models/) into the system `tessdata` directory,
and set `tesseract_path` and `system_tessdata_dir` in the configuration.

## Outputs

The configured output directories are created and populated as stages run.
The sample configuration uses these locations:

- `results_new/01_pre_QA_QC_transcribed_hydroclimate_data/`: raw
  transcription output.
- `results_new/02_post_QA_QC_transcribed_hydroclimate_data/`: output after
  QA/QC.
- `results_new/03_validation_transcibed_data/`: validation comparisons.
- `results_new/04_final_refined_daily_hydroclimate_data/`: formatted final
  data.
- `results_new/05_transient_transcription_output/`: intermediate processing
  files.
- `results_new/08_GLM_OCR_output/`: text read by GLM-OCR and detected cells.
- `results_new/09_review_pages/`: browser review pages when `review` is run.

The dashboard opens the first review page in a browser when that stage is
enabled. Without the dashboard, open the generated `index.html` files
manually.

## Sample data and examples

The repository includes sample sheet images under
[`data/00_post1960_DRC_hydroclimate_datasheet_images/`](data/00_post1960_DRC_hydroclimate_datasheet_images/)
and notebooks and a minimal working example under
[`manual_and_minimal_working_example/`](manual_and_minimal_working_example/).
The example configuration is designed for the included sample data, but
machine-specific paths still need to be updated.

## Project structure

- [`src/main.py`](src/main.py): command-line pipeline.
- [`src/tui.py`](src/tui.py): terminal dashboard entry point.
- [`src/heuristic_viewer.py`](src/heuristic_viewer.py) and
  [`src/heuristic_viewer_static/`](src/heuristic_viewer_static/): Table Structure Recognition
  Settings (detection viewer).
- [`src/meteosaver_app/`](src/meteosaver_app/): dashboard implementation,
  pipeline runner, and reading and saving of the settings files.
- [`configurations/`](configurations/): run settings and table settings.
- [`src/image_preprocessing_module.py`](src/image_preprocessing_module.py):
  image preprocessing.
- [`src/table_and_cell_detection_model.py`](src/table_and_cell_detection_model.py):
  table and cell detection.
- [`src/transcription.py`](src/transcription.py): OCR/HTR transcription.
- [`src/quality_assessment_and_quality_control.py`](src/quality_assessment_and_quality_control.py):
  clean-up and QA/QC.
- [`src/data_formatting_and_upload.py`](src/data_formatting_and_upload.py):
  final formatting and export.
- [`src/validation.py`](src/validation.py): comparison with manual
  transcriptions.
- [`docs/`](docs/): user guides (installation, dashboard, Table Structure
  Recognition Settings).

## License and authors

MeteoSaver is released under the license in [`LICENSE`](LICENSE).

Authors:

- Derrick Muheki
- Koen Hufkens
- Bas Vercruysse
- Krishna Kumar Thirukokaranam Chandrasekar
- Wim Thiery
