# Running MeteoSaver from the command line

The dashboard is the easiest way to run MeteoSaver, but the pipeline can also
be started directly: for example in a batch job, on an HPC cluster, or in a
script. This guide also explains how to edit the run settings files by hand,
for the settings that are not in the dashboard.

Not installed yet? See [Installing MeteoSaver](installation.md).

## Contents

- [Running the pipeline](#running-the-pipeline)
- [Choosing the stages](#choosing-the-stages)
- [Choosing the run settings](#choosing-the-run-settings)
- [Editing the run settings by hand](#editing-the-run-settings-by-hand)
- [Running on an HPC cluster](#running-on-an-hpc-cluster)
- [Review pages](#review-pages)

## Running the pipeline

From the root of the repository:

```bash
uv run python src/main.py
```

This runs transcription, clean-up, quality control, data formatting and
validation, with the default run settings and the table settings they name.
The output goes to the results folders set in the run settings (see
[the output folders](dashboard.md#running-the-pipeline)).

Run MeteoSaver from the root of the repository: relative paths in the
settings files are taken from the folder the command is run in.

## Choosing the stages

Select the stages to run with `--stages`:

```bash
uv run python src/main.py --stages transcription cleanup qaqc formatting
uv run python src/main.py --stages qaqc formatting validation
```

| Stage | What it does |
| --- | --- |
| `transcription` | Preprocesses each sheet, detects the table and its cells, and reads the cells with the OCR/HTR model. |
| `cleanup` | Normalises the transcribed values and checks each value on its own. Recalculates nothing. |
| `qaqc` | The clean-up plus cross-checks that recalculate and confirm values: totals, averages, the relation between the temperatures. |
| `formatting` | Builds the final daily time series, in Excel and in Station Exchange Format (SEF). |
| `validation` | Compares the results with manual transcriptions, where those are available. |
| `review` | Writes a page per sheet to check the readings in the browser. Not run by default; needs GLM-OCR. |

Stages that are left out use the files already in the results folders, so
you can, for example, transcribe once and then repeat only `qaqc formatting`
with other thresholds. `qaqc` includes the clean-up: run `qaqc` rather than
`cleanup` when you want the recalculating cross-checks.

## Choosing the run settings

`src/main.py` reads `configurations/run_settings/run_settings_default.ini`,
together with the table settings it names. To use other run settings, set the
`METEOSAVER_CONFIG` environment variable:

```bash
METEOSAVER_CONFIG=configurations/run_settings/<name>.ini \
  uv run python src/main.py --stages transcription qaqc formatting
```

On Windows (PowerShell):

```powershell
$env:METEOSAVER_CONFIG = "configurations/run_settings/<name>.ini"
uv run python src/main.py --stages transcription qaqc formatting
```

The first line of the output confirms which run settings and table settings
are used.

A single configuration file in the old format, with its own
`[TableAndCellDetection]` section and no `table_settings`, still works.

The dashboard has its own option for this, `uv run meteosaver --config
<file>`; it does not read `METEOSAVER_CONFIG`.

## Editing the run settings by hand

The dashboard shows the settings that change most often. All others are
edited in a text editor. Never edit the default
(`run_settings_default.ini`): copy it under another name in
`configurations/run_settings/` (or save it from the dashboard with **SAVE
RUN SETTINGS AS**) and edit the copy. Every setting is explained by the
comments in the file.

| Section | What to check |
| --- | --- |
| `[General]` | `table_settings`: the table settings to use (a name in `configurations/table_settings/` without `.ini`, or a path). `run_mode`: `local` (one sheet after the other, for a computer) or `hpc` (several processes, for a cluster), with `num_processors`. |
| `[Directories]` | `full_datadir`: the folder with the sheet images, searched with all folders in it. The output folders, the metadata file and the folder with manual transcriptions (for validation). |
| `[Transcription]` | `ocr_model` and its options: `glm_model`, `glm_batch_size`, `glm_python` for GLM-OCR; `tesseract_path`, `system_tessdata_dir` for Tesseract. |
| `[QAQC]` | Temperature thresholds, the uncertainty margin, and the layout of the sheet: header rows, rows with totals and averages, the temperature and precipitation columns. |
| `[DataFormatting]` | `date_column`: the column of the sheet with the dates. |

The checked-in default run settings are an example for the sample sheets in
[`data/`](../data/). Their `full_datadir` is a path on the developer's
computer: set it to where the sheets are on yours (in a copy).

The table settings (crop, cell sizes, line removal, row grouping) are easiest
to tune visually, see
[Using the Table Structure Recognition Settings](table_structure_settings.md).

## Running on an HPC cluster

- Set `run_mode = hpc` and `num_processors` in `[General]` to process
  several sheets at once.
- With GLM-OCR, each process loads its own copy of the model. On a single
  GPU, use `run_mode = local`.
- If GLM-OCR (PyTorch, Transformers) is installed in a separate Python
  environment, for example one provided by the cluster, set `glm_python` in
  `[Transcription]` to the Python interpreter of that environment. Leave it
  empty to use the MeteoSaver environment.
- The GLM-OCR model is downloaded on first use. On compute nodes without
  internet, download it once on a login node (a first run, or
  `uv run hf download GhentCDH/GLM-OCR-MeteoSaver`), and point `HF_HOME` to a
  shared folder if the home folder is not available on the nodes.

## Review pages

With the `review` stage, a page per sheet is written to `09_review_pages/` in
the results folder. Without the dashboard, open the `index.html` files in a
browser yourself.
