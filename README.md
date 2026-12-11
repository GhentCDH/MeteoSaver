# MeteoSaver

MeteoSaver transcribes handwritten historical weather data sheets into
structured hydroclimate data. It detects the table and its cells on scanned
sheets, reads the cells with an OCR/HTR model, checks the values (QA/QC), and
formats the results as daily time series.

![The MeteoSaver dashboard](assets/README/install-system-check.png)

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and,
for reasonable speed, an NVIDIA GPU. uv installs Python 3.12 and all
dependencies itself.

**1. Install**

```bash
git clone https://github.com/GhentCDH/MeteoSaver.git
cd MeteoSaver
uv sync
```

**2. Start the dashboard**

```bash
uv run meteosaver
```

Check the system check in the log on the right, then set **IMAGES** to the
folder with your sheet images (named `STATION_YYYYMM_SF.jpg`, optionally in a
folder per station) and **RESULTS** to an output folder.

**3. Tune the table detection**

Press **TABLE STRUCTURE RECOGNITION SETTINGS**. A page opens in the browser
where you tune, with sliders, how the table and its cells are found on your
sheets. Save the table settings under a name, and select them in the
dashboard under **TABLE SETTINGS**.

**4. Run**

Tick the stages and press **RUN PIPELINE**. The results appear in the RESULTS
folder. To keep your settings for next time, type a name in **SAVE RUN
SETTINGS AS** and press **SAVE RUN SETTINGS**.

The checked-in settings are an example for the sample sheets in
[`data/`](data/). The default settings files are never changed: your own
settings are saved under a name in [`configurations/`](configurations/).

## Documentation

| Guide | For |
| --- | --- |
| [Installing MeteoSaver](docs/installation.md) | Full installation with uv, the fallback with Python and pip, the OCR/HTR models, troubleshooting |
| [Using the dashboard](docs/dashboard.md) | Paths, stages, settings and saving them, following a run, errors |
| [Using the Table Structure Recognition Settings](docs/table_structure_settings.md) | Tuning the table and cell detection, step by step |
| [Running MeteoSaver from the command line](docs/command_line.md) | The pipeline without the dashboard, editing the run settings by hand, HPC clusters |

## Project structure

| Path | Content |
| --- | --- |
| [`src/main.py`](src/main.py) | The pipeline |
| [`src/tui.py`](src/tui.py), [`src/meteosaver_app/`](src/meteosaver_app/) | The dashboard, and the reading and saving of the settings files |
| [`src/heuristic_viewer.py`](src/heuristic_viewer.py), [`src/heuristic_viewer_static/`](src/heuristic_viewer_static/) | The Table Structure Recognition Settings |
| [`src/image_preprocessing_module.py`](src/image_preprocessing_module.py), [`src/table_and_cell_detection_model.py`](src/table_and_cell_detection_model.py) | Preprocessing, table and cell detection |
| [`src/transcription.py`](src/transcription.py) | OCR/HTR transcription |
| [`src/quality_assessment_and_quality_control.py`](src/quality_assessment_and_quality_control.py) | Clean-up and QA/QC |
| [`src/data_formatting_and_upload.py`](src/data_formatting_and_upload.py) | Final formatting and export |
| [`src/validation.py`](src/validation.py) | Comparison with manual transcriptions |
| [`configurations/`](configurations/) | Run settings and table settings |
| [`OCR_HTR_models/`](OCR_HTR_models/) | Trained Tesseract models |
| [`data/`](data/) | Sample sheets and station metadata |
| [`docs/`](docs/) | User guides |

## License and authors

MeteoSaver is released under the license in [`LICENSE`](LICENSE).

Authors:

- Derrick Muheki
- Koen Hufkens
- Bas Vercruysse
- Krishna Kumar Thirukokaranam Chandrasekar
- Wim Thiery

---

MeteoSaver is developed at the [Vrije Universiteit Brussel (VUB)](https://www.vub.be) ([original repository](https://github.com/VUB-HYDR/MeteoSaver)), with additional development by the [Ghent Centre for Digital Humanities](https://www.ghentcdh.ugent.be) — Ghent University.
