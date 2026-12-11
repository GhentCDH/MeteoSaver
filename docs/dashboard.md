# Using the dashboard

The dashboard is a terminal application to set the main settings of a run,
start the pipeline, and follow its progress. It is the easiest way to run
MeteoSaver.

Not installed yet? See [Installing MeteoSaver](installation.md).

## Contents

- [Starting the dashboard](#starting-the-dashboard)
- [Layout](#layout)
- [Settings files](#settings-files)
- [Paths](#paths)
- [Stages](#stages)
- [Settings](#settings)
- [Running the pipeline](#running-the-pipeline)
- [Errors](#errors)
- [Typical workflow](#typical-workflow)
- [Keys and mouse](#keys-and-mouse)

## Starting the dashboard

From the root of the repository:

```bash
uv run meteosaver
```

To start with other run settings than the default:

```bash
uv run meteosaver --config configurations/run_settings/<name>.ini
```

If the `meteosaver` command is not found, `uv run python src/tui.py` (with the
same `--config` option) is equivalent.

A splash screen is shown first; press Enter, Space or Escape (or click) to
skip it. Make the terminal window large enough: the dashboard is made for a
full-screen terminal.

## Layout

![The dashboard](../assets/README/install-system-check.png)

The left column scrolls (mouse wheel, or move through the fields with Tab).
On the right is the log. At startup it shows a **SYSTEM CHECK**: which run
and table settings are loaded, how many sheet images were found, and, for
GLM-OCR, whether the model is available and whether a GPU is found.

## Settings files

The settings of MeteoSaver are in two kinds of files in
[`configurations/`](../configurations/):

| Kind | Folder | What it holds | Edited with |
| --- | --- | --- | --- |
| Run settings | `configurations/run_settings/` | directories, OCR/HTR model, QA/QC, data formatting, run mode | the dashboard (and a text editor) |
| Table settings | `configurations/table_settings/` | the layout of the sheets: table and cell detection, row grouping | the [Table Structure Recognition Settings](table_structure_settings.md) |

A run settings file names the table settings it uses with
`table_settings = <name>` in its `[General]` section.

Each folder has a default: `run_settings_default.ini` and
`table_settings_default.ini`. **The defaults are never changed**, not by you
and not by MeteoSaver: they are the starting point of every configuration
and may be replaced by a new version when MeteoSaver is updated. To change
settings permanently, save them under a name of your own. In the dashboard,
you do that with **SAVE RUN SETTINGS AS** and **SAVE RUN SETTINGS**. You can
also change the default run settings in the dashboard and run them straight
away without saving; see [Saving the settings](#saving-the-settings).

## Paths

**IMAGES**: the folder with the scanned sheets (`full_datadir`). It is
searched together with all the folders in it, so the sheets can be grouped in
a folder per station, for example:

```text
data/00_post1960_DRC_hydroclimate_datasheet_images/
├── 203/
│   ├── 203_196905_SF.JPG
│   └── 203_196906_SF.JPG
└── 209/
    └── 209_196810_SF.JPG
```

Supported image types include `.jpg`, `.jpeg`, `.png`, `.tif`, `.tiff` and
`.bmp`. Name the files `STATION_YYYYMM_SF.<ext>`: the transcription takes
the number of days (and so the number of rows) from the year and month in
the name.

**RESULTS**: the folder MeteoSaver writes to. All output folders
(`01_pre_QA_QC_transcribed_hydroclimate_data/`, `02_post_QA_QC_.../`, ...,
`08_GLM_OCR_output/`) are placed in it. Changing it moves all of them
together; each keeps its own folder name.

Relative paths are taken from the root of the repository. Paste a path with
Ctrl+V or a right click (on the computer the dashboard runs on), or with your
terminal's own paste, Ctrl+Shift+V (which also works over SSH).

## Stages

Tick the stages to run. They run in this order, in one process, so the OCR
model is loaded only once:

| Stage | What it does |
| --- | --- |
| **1/5 TRANSCRIPTION** | Preprocesses each sheet, detects the table and its cells, and reads the cells with the OCR/HTR model. |
| **2/5 CLEAN-UP (NO RECALC)** | Normalises the transcribed values and checks each value on its own. Recalculates nothing. |
| **3/5 QUALITY CONTROL (RECALC)** | The clean-up plus cross-checks that recalculate and confirm values: totals, averages, the relation between the temperatures. |
| **4/5 DATA FORMATTING** | Builds the final daily time series, in Excel and in Station Exchange Format (SEF). |
| **5/5 VALIDATION** | Compares the results with manual transcriptions, where those are available. |
| **+ REVIEW PAGE (BROWSER)** | Writes a page per sheet to check the readings in the browser. Off by default; needs GLM-OCR. |

A stage that is not ticked uses the files already in the results folder,
so you can, for example, run the transcription once and then repeat only
quality control and formatting with other QA/QC thresholds. Quality control
includes the clean-up, so there is no need to tick both.

During a run, each stage shows its state on the right of its row:

| State | Meaning |
| --- | --- |
| `PENDING` | Not started yet. |
| `RUNNING 1m 05s` | Working on the current sheet or station; the time is the total for this stage so far. |
| `WAITING 1m 05s` | Done with the current sheet; waits for the next one (the stages run sheet by sheet). |
| `DONE 3m 12s` | Finished, with its total time. |
| `⚠ 2 ERR  DONE 3m 12s` | Finished, but reported errors (see [Errors](#errors)). |
| `SKIPPED` | Not ticked for this run. |
| `FAILED` / `ABORTED` | The pipeline stopped during this stage, by an error or by **ABORT**. |

Under the stages, a progress line shows the station and sheet being worked
on, for example `STATION 203 (1/9)  ·  SHEET 2/2`.

![The stages during a run](../assets/README/dashboard-stages-running.png)

## Settings

![The settings panel](../assets/README/dashboard-settings.png)

### Table settings

**TABLE SETTINGS** chooses the table settings file used for the run: the
default or one saved in `configurations/table_settings/`. The table settings
themselves (crop, cell sizes, line removal, row grouping, ...) are not edited
in the dashboard but tuned visually in the Table Structure Recognition
Settings.

**TABLE STRUCTURE RECOGNITION SETTINGS** starts them; their page opens in the
browser. Pressing the button again while they run opens the same page again.
Their messages appear in the dashboard log, marked `[TSR]`. Table settings
you save there appear in **TABLE SETTINGS** within a few seconds, without a
restart. See
[Using the Table Structure Recognition Settings](table_structure_settings.md).

### Run settings

**RUN SETTINGS** chooses the run settings file. All the fields of the
dashboard are filled in from it. A file given with `--config` that is not in
`configurations/run_settings/` is listed with its full path.

**SAVE RUN SETTINGS AS (name)**: a name to save the settings under, as
`configurations/run_settings/<name>.ini`. Required to save changes to the
default run settings.

**SAVE RUN SETTINGS**: saves the settings on screen now, without starting a
run.

**⚠ UNSAVED CHANGES**: shown under the button while the settings on screen
differ from the selected run settings file.

See [Saving the settings](#saving-the-settings).

### OCR

| Field | Setting | Notes |
| --- | --- | --- |
| **OCR/HTR model** | `ocr_model` | `GLM-OCR` (default, recommended), `Tesseract-OCR` or `EasyOCR`. Tesseract has to be installed separately, see [installation](installation.md#tesseract-ocr). |
| **GLM-OCR model (Hugging Face ID)** | `glm_model` | `owner/name` of the model on Hugging Face. Default `GhentCDH/GLM-OCR-MeteoSaver`. |
| **GLM-OCR batch size** | `glm_batch_size` | Number of cell images read at once. Lower it if the GPU runs out of memory. |

The two GLM-OCR fields are greyed out when another model is selected.

### QA/QC

| Field | Setting | Notes |
| --- | --- | --- |
| **Maximum temperature (°C)** | `max_temperature_threshold` | Higher temperatures are flagged as implausible. |
| **Minimum temperature (°C)** | `min_temperature_threshold` | Lower temperatures are flagged. Must be below the maximum. |
| **Uncertainty margin (°C)** | `uncertainty_margin` | Tolerance used by the cross-checks, e.g. when a recalculated average is compared with the one on the sheet. |

### Settings not in the dashboard

The dashboard shows the settings that change most often. All others (date
and column layout for the data formatting, run mode, number of processors,
Tesseract paths, ...) are edited in a text editor, in a run settings file of
your own (never in the default). Each setting is explained by the comments
in the file. Save the settings once from the dashboard under a name, then
edit that file; select it again in **RUN SETTINGS** to reload it. See
[Editing the run settings by hand](command_line.md#editing-the-run-settings-by-hand)
for an overview of the sections.

### Saving the settings

Changes in the dashboard are not saved while you type. As long as the
settings on screen differ from the selected run settings file, a yellow
**⚠ UNSAVED CHANGES** line is shown under **SAVE RUN SETTINGS**.

**Saving with SAVE RUN SETTINGS** (no run is started):

- **With a name in SAVE RUN SETTINGS AS**: a copy of the selected run
  settings, with all their comments and your changes, is saved as
  `configurations/run_settings/<name>.ini`. That file is then selected and
  the name field is cleared. If a file with that name already exists, nothing
  is saved: select it in **RUN SETTINGS**, or choose another name.
- **Without a name, with your own run settings selected**: the changes are
  written into that file. Only the changed lines are touched; comments and
  the rest of the file stay as they are.
- **Without a name, with the default run settings selected**: nothing is
  saved, because the default is never changed. The log lists what was
  changed and the cursor moves to **SAVE RUN SETTINGS AS**: give a name and
  press **SAVE RUN SETTINGS** again.

**What RUN PIPELINE does with changed settings**:

- **With a name in SAVE RUN SETTINGS AS**, or **with your own run settings
  selected**: the settings are saved as above, then the run starts.
- **With the default run settings selected and no name**: the run starts
  straight away with the changed settings, **without saving them**. The
  default file is not touched: the run uses a temporary copy with your
  changes, which is removed at the next run or when you quit. The log shows
  `[ WARN ] These settings are NOT SAVED: ...` with the changed settings, and
  a notification says the same. The **⚠ UNSAVED CHANGES** line stays, so you
  can still save them afterwards with a name and **SAVE RUN SETTINGS**.

Each saved change is logged, for example
`Saved glm_batch_size = 32  (was 64)`.

![Running changed default settings without saving them](../assets/README/dashboard-unsaved-default.png)

A name can have letters, digits, spaces, `-`, `_` and `.`, and must start
with a letter or digit.

## Running the pipeline

Press **RUN PIPELINE**. The dashboard first checks the settings and stops
with a `[ FAIL ]` line in the log if something is wrong, for example:

- no stage is ticked,
- IMAGES or RESULTS is empty, or no sheet images are found in IMAGES,
- the review page is ticked without GLM-OCR selected,
- the GLM-OCR model is not an `owner/name` ID, or the batch size is not a
  positive number,
- Tesseract-OCR is selected for a transcription, but the `tesseract`
  program is not found,
- a temperature or the margin is not a number, or the minimum is not below
  the maximum.

Then it saves the settings, or, for changed default run settings without a
name, warns that they are not saved (see
[Saving the settings](#saving-the-settings)), and starts the pipeline. The log
shows the command it runs and all the output of the pipeline, with a
`--- STATION ... · SHEET ... ---` header for each sheet. Lines are coloured:
green for success, yellow for warnings, red for errors.

At the end, a **TIMELINE** lists the time taken by each stage and in total,
followed by `Pipeline complete.`

![A finished run](../assets/README/dashboard-run-complete.png)

**ABORT** stops the pipeline (it is asked to stop, and killed after 5
seconds if it does not). Output already written stays in the results folder.

With **REVIEW PAGE** ticked, the first review page opens in the browser as
soon as it is written; the others are listed in the log. They are in
`09_review_pages/` in the results folder.

The results are in the RESULTS folder:

| Folder | Content |
| --- | --- |
| `01_pre_QA_QC_transcribed_hydroclimate_data/` | The raw transcription, per sheet. |
| `02_post_QA_QC_transcribed_hydroclimate_data/` | The transcription after QA/QC. |
| `03_validation_transcibed_data/` | Comparisons with the manual transcriptions. |
| `04_final_refined_daily_hydroclimate_data/` | The final daily time series (Excel, SEF). |
| `05_transient_transcription_output/` | Intermediate files of the transcription. |
| `08_GLM_OCR_output/` | The text read by GLM-OCR and the detected cells. |
| `09_review_pages/` | The review pages. |

## Errors

When the pipeline reports an error:

- a red banner appears above the log (`⚠ 1 ERROR IN THIS RUN ⚠`) and the
  frames turn red until the next run,
- the stage that was running counts the error (`⚠ 1 ERR`),
- the run continues with the next sheet where possible,
- at the end, every error is repeated in full under `=== ⚠ N ERRORS ===`,
  with the stage, station and sheet it happened in, so none is lost in the
  output above.

![A run with errors](../assets/README/dashboard-errors.png)

If the pipeline process itself stops, the dashboard explains why where it
can. A process killed by `SIGKILL` almost always means the computer ran out
of memory; see [Troubleshooting](installation.md#the-pipeline-is-killed-without-a-reason).

## Typical workflow

1. Start the dashboard: `uv run meteosaver`.
2. Set **IMAGES** to your sheets and **RESULTS** to an output folder.
3. Press **TABLE STRUCTURE RECOGNITION SETTINGS**, tune the detection on a
   few sheets, and save the table settings under a name
   ([guide](table_structure_settings.md)).
4. Back in the dashboard, select those table settings under **TABLE
   SETTINGS**.
5. Check the OCR and QA/QC settings. Tick the stages and press **RUN
   PIPELINE**; a test run with changed default settings needs no saving.
6. When the settings are right, type a name in **SAVE RUN SETTINGS AS** and
   press **SAVE RUN SETTINGS**.
7. Next time, start with your own run settings:
   `uv run meteosaver --config configurations/run_settings/<name>.ini`,
   or select them in **RUN SETTINGS**.

## Keys and mouse

| Key | Action |
| --- | --- |
| Tab / Shift+Tab | Next / previous field |
| Space or Enter | Tick a stage, press a button, open a list |
| Ctrl+V, right click | Paste into a field (from the local clipboard) |
| Ctrl+Shift+V | Paste with the terminal (also over SSH) |
| Ctrl+P | Command palette |
| q (outside a text field) | Quit (also stops a running pipeline and the Table Structure Recognition Settings) |

The mouse works too: click fields and buttons, scroll the left column and
the log.

## Without the dashboard

The pipeline can also run directly, for example in a batch job:

```bash
METEOSAVER_CONFIG=configurations/run_settings/<name>.ini \
  uv run python src/main.py --stages transcription qaqc formatting
```

See [Running MeteoSaver from the command line](command_line.md).
