# Installing MeteoSaver

This guide installs MeteoSaver and everything it needs to run the dashboard,
the Table Structure Recognition Settings and the pipeline.

The recommended way is with [uv](https://docs.astral.sh/uv/), see
[Install with uv](#install-with-uv-recommended). If you cannot use uv, there
is a fallback with plain Python and pip, see
[Install with Python and pip (not recommended)](#install-with-python-and-pip-not-recommended).

## Contents

- [Requirements](#requirements)
- [Install with uv (recommended)](#install-with-uv-recommended)
- [Check the installation](#check-the-installation)
- [Optional: OCR/HTR models](#optional-ocrhtr-models)
- [Install with Python and pip (not recommended)](#install-with-python-and-pip-not-recommended)
- [Updating](#updating)
- [Troubleshooting](#troubleshooting)

## Requirements

| What                           | Why                                                                                                         |
| ------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| Linux, macOS or Windows        | MeteoSaver is developed and tested on Linux.                                                                |
| Python 3.12                    | MeteoSaver requires exactly Python 3.12 (`>=3.12,<3.13`). With uv you do not need to install it yourself. |
| Git                            | To download the repository.                                                                                 |
| About 10 GB of free disk space | The Python environment (with PyTorch) takes several GB, the GLM-OCR model another 2.2 GB.                   |
| An NVIDIA GPU (recommended)    | GLM-OCR, the default OCR/HTR model, runs on the CPU too, but much more slowly.                              |
| A web browser                  | The Table Structure Recognition Settings and the review pages open in the browser.                          |

## Install with uv (recommended)

uv installs the right Python version and exactly the package versions that
MeteoSaver was tested with (they are recorded in `uv.lock`). It keeps them in
a separate environment, `.venv`, inside the repository, so nothing else on
your computer is affected.

### 1. Install uv

Linux and macOS:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Other ways (Homebrew, pipx, WinGet, ...) are listed in the
[uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).
Open a new terminal afterwards and check that uv is found:

```bash
uv --version
```

### 2. Download MeteoSaver

```bash
git clone https://github.com/GhentCDH/MeteoSaver.git
cd MeteoSaver
```

All later commands are run from this folder, the root of the repository.

### 3. Create the environment

```bash
uv sync
```

This:

- downloads Python 3.12 if it is not on your computer yet,
- creates the environment in `.venv`,
- installs the locked dependencies from `uv.lock` (OpenCV, PyTorch,
  Transformers, Textual, ...),
- installs MeteoSaver itself as an editable install, which adds the
  `meteosaver` and `table_settings` commands. The code stays in `src/`, so
  changes to it are used directly, without installing again.

The first `uv sync` takes a few minutes, mostly for PyTorch.

### 4. Start MeteoSaver

```bash
uv run meteosaver        # the dashboard
uv run table_settings    # the Table Structure Recognition Settings
```

`uv run` runs a command in the environment of the project, so there is no
environment to activate. If the commands are not found, the equivalent is:

```bash
uv run python src/tui.py
uv run python src/heuristic_viewer.py
```

Continue with [Using the dashboard](dashboard.md) and
[Using the Table Structure Recognition Settings](table_structure_settings.md).

## Check the installation

Start the dashboard with `uv run meteosaver`. After the splash screen
(skip it with Enter, Space or Escape), the log on the right shows a
**SYSTEM CHECK**:

```text
=== SYSTEM CHECK ===
Run settings: .../configurations/run_settings/run_settings_default.ini
Table settings: table_settings_default.ini (...)
[ OK ]  Images: 10 sheets in 9 stations (203, 209, 501, ...)
[ OK ]  GLM-OCR model: GhentCDH/GLM-OCR-MeteoSaver (downloaded on first use, about 2.2 GB)
[ OK ]  GPU: NVIDIA GeForce RTX 4090
```

![The system check in the dashboard log](../assets/README/install-system-check.png)

- **Images**: `[ FAIL ]` here only means that the image folder in the run
  settings does not exist on your computer. Set it in the dashboard under
  **IMAGES**, see [Using the dashboard](dashboard.md#paths).
- **GLM-OCR model**: whether the model can be downloaded from Hugging Face or
  is already in the cache.
- **GPU**: `[ WARN ] GPU: no GPU found, GLM-OCR will be slow` means PyTorch
  does not see a CUDA GPU. MeteoSaver still works, see
  [Troubleshooting](#no-gpu-found).

Press `q` to quit.

## Optional: OCR/HTR models

The OCR/HTR model is chosen in the run settings (`ocr_model` in
`[Transcription]`) or in the dashboard.

### GLM-OCR (default)

Nothing to install: the fine-tuned model
[`GhentCDH/GLM-OCR-MeteoSaver`](https://huggingface.co/GhentCDH/GLM-OCR-MeteoSaver)
is downloaded from Hugging Face the first time it is used (about 2.2 GB) and
then read from the Hugging Face cache (`~/.cache/huggingface`, or the folder
in `HF_HOME`). After that, MeteoSaver works without an internet connection.

### Tesseract-OCR

Tesseract is a separate program, not a Python package, so `uv sync` does not
install it.

1. Install Tesseract:
   - Linux (Debian/Ubuntu): `sudo apt install tesseract-ocr`
   - macOS: `brew install tesseract`
   - Windows: the installer from
     [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki)
2. Copy the trained model from [`OCR_HTR_models/`](../OCR_HTR_models/) (for
   example `cobecore-V6.traineddata`) into the `tessdata` folder of
   Tesseract.
3. In a copy of the run settings, set `tesseract_path` and
   `system_tessdata_dir` in `[Transcription]` to where Tesseract and its
   `tessdata` folder are on your computer.

The dashboard checks that the `tesseract` program can be found when
Tesseract-OCR is selected.

### EasyOCR

Installed with the other dependencies; its models are downloaded on first use.

## Install with Python and pip (not recommended)

Use this only if uv cannot be used on your computer, for example on a
system where you cannot install it. It works, but has two drawbacks:

- pip does not read `uv.lock`, so it installs the **newest** versions that
  `pyproject.toml` allows instead of the tested ones. A newer version of a
  dependency can behave differently or break MeteoSaver.
- You have to provide Python 3.12 yourself, and activate the environment in
  every new terminal.

### 1. Install Python 3.12

Check which version you have:

```bash
python3.12 --version
```

If it is missing, install it from [python.org](https://www.python.org/downloads/)
or your package manager (for example `sudo apt install python3.12 python3.12-venv`
on Ubuntu, or `brew install python@3.12` on macOS). Other versions (3.11,
3.13, ...) are not supported.

### 2. Create and activate an environment

From the root of the repository:

Linux and macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install MeteoSaver

```bash
python -m pip install --upgrade pip
python -m pip install -e .
```

The `-e` (editable) install adds the `meteosaver` and `table_settings`
commands and keeps the code in `src/`.

### 4. Start MeteoSaver

With the environment activated, the commands are used without `uv run`:

```bash
meteosaver
table_settings
python src/main.py --stages transcription qaqc formatting
```

Wherever the documentation says `uv run <command>`, run `<command>` in the
activated environment instead.

## Updating

```bash
git pull
uv sync
```

`uv sync` brings the environment in line with the new `uv.lock`. With pip,
run `python -m pip install -e .` again in the activated environment.

Your own settings files in `configurations/run_settings/` and
`configurations/table_settings/` are kept. The two `*_default.ini` files may
change with an update, which is why you should never edit them: see
[Settings files](dashboard.md#settings-files).

## Troubleshooting

### `uv: command not found`

Open a new terminal after installing uv, so that it is on your `PATH`. On
Linux and macOS the installer puts it in `~/.local/bin`.

### `meteosaver: command not found` or `Failed to spawn: meteosaver`

Run `uv sync` first (it installs the commands), or use the equivalent
`uv run python src/tui.py`.

### No GPU found

The dashboard reports `GPU: no GPU found, GLM-OCR will be slow` when PyTorch
does not see a CUDA GPU.

- Check that the NVIDIA driver works: `nvidia-smi` should list the GPU.
- On **Windows**, the PyTorch package from PyPI only supports the CPU. To use
  an NVIDIA GPU, PyTorch has to come from the PyTorch package index; the
  [uv guide for PyTorch](https://docs.astral.sh/uv/guides/integration/pytorch/)
  explains how to configure this.
- On **macOS** there is no CUDA, so the check always reports no GPU.

Without a GPU, MeteoSaver still works: GLM-OCR reads the cells on the CPU,
which takes much longer.

### The GPU runs out of memory

Lower **GLM-OCR batch size** in the dashboard (`glm_batch_size` in the run
settings, default 64), for example to 16.

### The pipeline is killed without a reason

The dashboard then says the process was killed by `SIGKILL`. This is almost
always the computer running out of memory. On Linux, check with
`journalctl -k | grep -i 'out of memory'`. Run fewer sheets at a time, or use
`run_mode = local` instead of `hpc`, which starts several processes that each
load their own copy of the model.

### The browser does not open

The Table Structure Recognition Settings print their address, for example
`http://127.0.0.1:43219/#token=...`, in the terminal (and in the dashboard
log, marked `[TSR]`). Open it by hand. The page only works with the full
link, including the `#token=...` part.
