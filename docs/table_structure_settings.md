# Using the Table Structure Recognition Settings

Before MeteoSaver can read a sheet, it has to find the table on it and cut
the table into cells, one cell per handwritten value. How it does that is set
by the **table settings**: how the sheet is turned black and white, how the
table is cropped, how the ruled lines are removed, which blobs of handwriting
count as cells, and how the cells are grouped into rows.

The Table Structure Recognition Settings (also called the detection viewer)
show what the table settings do, instantly. Change a setting with its slider,
and the sheet is detected again with the same code the pipeline uses; the
result is drawn over the sheet. When the detection looks right on a few
sheets, save the table settings under a name and use them for a run.

Not installed yet? See [Installing MeteoSaver](installation.md).

## Contents

- [Starting](#starting)
- [The page](#the-page)
- [Sheets](#sheets)
- [Display](#display)
- [Tuning the settings, step by step](#tuning-the-settings-step-by-step)
- [Statistics and histograms](#statistics-and-histograms)
- [Measuring](#measuring)
- [Saving and opening table settings](#saving-and-opening-table-settings)
- [Using the table settings for a run](#using-the-table-settings-for-a-run)
- [Keys and mouse](#keys-and-mouse)
- [Troubleshooting](#troubleshooting)

## Starting

From the dashboard: press **TABLE STRUCTURE RECOGNITION SETTINGS** under
**TABLE SETTINGS**. The page opens in the browser; its messages appear in the
dashboard log, marked `[TSR]`.

On their own, from the root of the repository:

```bash
uv run table_settings
uv run table_settings path/to/sheet1.jpg path/to/sheet2.jpg
```

(Or `uv run python src/heuristic_viewer.py`, with the same arguments.)

| Option | Meaning |
| --- | --- |
| image paths | The sheets to show. Without them, the sheets in `full_datadir` of the default run settings are listed. |
| `--port N` | Serve the page on port N (default: a free port). |
| `--no-browser` | Do not open the browser; open the printed link yourself. |

The page is served on `127.0.0.1` only, so it can only be opened on the same
computer. The link printed in the terminal contains a random token
(`http://127.0.0.1:<port>/#token=...`): the page only works with the full
link. Stop the viewer with Ctrl+C in the terminal (or by quitting the
dashboard, if it was started from there).

## The page

![The Table Structure Recognition Settings](../assets/README/tsr-overview.png)

The sidebar on the left has, from top to bottom:

- **Settings file**: which table settings are opened (the default, or one you
  saved).
- **Sheet image**: the sheet shown, and **Add images…**.
- **Detection method**: currently only *MeteoSaver heuristic (OpenCV)*.
- **Display**: what is shown, see [Display](#display).
- The settings, in six groups, in the order the detection applies them.
- **Settings this method ignores**: settings in the file that the detection
  does not use, with the reason (for example `no_of_rows`, which the
  transcription takes from the file name instead).
- **Save**: a name, **Reset all** and **Save table settings**.

Each group can be folded open or closed by clicking its title. Switching
between *Whole sheet* and *Cropped table* opens the groups that belong to
that view (steps 2 and 3 for the whole sheet, steps 4 to 6 for the cropped
table).

Every setting has:

- its name, as in the settings file,
- a **?** with an explanation (hover over it),
- a slider and a number box (or a list, for a choice).

A setting that differs from the opened file is marked with a • after its
name and gets a **↺** button that puts back the file's value. Each change
runs the detection again (about half a second on a 6000 × 4000 px sheet).

![A setting with its slider, help and reset button](../assets/README/tsr-setting-controls.png)

All sizes are in **pixels of the full-size image**, also when the image is
shown smaller.

## Sheets

- Choose a sheet in the **Sheet** list, or step through them with **‹** and
  **›** (or the ← and → keys). The list is grouped by station; images given
  on the command line or added on the page have their own group.
- **Add images…**, or drop image files onto the page, to add sheets that are
  not in the list. They are only added for this session.

Tune on several sheets, not just one: a value that works on a clean sheet can
fail on a faint, stained or slanted one. Check at least a few different
stations and years.

## Display

At the top, choose between two views (or press **t** to switch):

**Whole sheet**: the sheet, with:

- *Detected table outline* (yellow): the largest outline found on the sheet.
- *Table crop* (blue): the part of the table that is cut into cells, after
  the crop values are applied. Drag its edges to change `crop_top`,
  `crop_bottom`, `crop_left` and `crop_right`.

![Whole sheet: table outline and crop](../assets/README/tsr-whole-sheet.png)

**Cropped table**: the cropped table, with:

- *Detected cells* (on by default): the blobs kept as cells.
- *Rejected blobs* (dashed, on by default): blobs rejected by the size filter.
- *Rows* (off by default): the cells coloured and numbered by row, as the
  transcription will group them. Boxes added in gaps of a row are marked.

Hover over a box to see its size, or its row.

![Cropped table: detected cells and rejected blobs](../assets/README/tsr-cropped-table.png)

**View** chooses the image under the overlays:

| View | Shows |
| --- | --- |
| Original | The (straightened) sheet or table, in colour. |
| Black and white (step 1) | The binarized image every next step works on. |
| Ruled lines found (step 4) | The lines found by the line removal. *Cropped table only.* |
| Without ruled lines (step 4) | The table with those lines removed. *Cropped table only.* |
| Handwriting only, noise removed | What is left for the cell detection. *Cropped table only.* |
| Blobs: cell candidates (step 5) | The joined blobs, before the size filter. *Cropped table only.* |

## Tuning the settings, step by step

Work through the groups in order: each step works on the result of the one
before, so a problem in step 1 shows up in every later step.

### 1 · Black and white (binarization)

Choose the *Black and white* view. Each pixel becomes black or white,
compared to the mean brightness of the region around it.

| Setting | What it does |
| --- | --- |
| `binarization_block_size` | Size in pixels (odd) of that region. Larger: follows uneven lighting less closely. Smaller: can break up thick or light handwriting. |
| `binarization_offset` | Subtracted from the mean. Higher: fewer black pixels, less noise, but faint handwriting can disappear. |

**Aim for**: the handwriting and the ruled lines clearly black and complete,
the paper white, with little speckle. Example values: 51 and 6 for the INERA
sheets in this repository, 141 and 2 for the SSO sheets.

<p>
  <img src="../assets/README/tsr-binar-low.png" alt="binarization_offset too low: speckle" width="49%">
  <img src="../assets/README/tsr-binar-high.png" alt="binarization_offset too high: handwriting breaks up" width="49%">
</p>

*Left: offset too low, the paper turns into speckle and noise is taken for cells. Right: offset too high, the handwriting breaks up and many blobs are rejected.*

### 2 · Straighten the sheet (deskew)

Shown on the whole sheet. The sheet is rotated so its ruled lines are
horizontal, then the ink is smoothed. The rotation applied is shown in the
statistics.

| Setting | What it does |
| --- | --- |
| `deskew` | `auto`: find the rotation of each sheet from its ruled lines. `fixed`: rotate every sheet by `deskew_start_angle`. `off`: no rotation. |
| `deskew_start_angle` | The typical rotation (degrees, counter-clockwise) of these sheets, if they are all rotated the same way. `auto` fine-tunes each sheet from there. |
| `max_deskew_angle` | How far (degrees, either way) from the start angle `auto` searches. If the best angle is at this limit, no clear angle was found and the start angle is used (statistics: *no clear angle*). |
| `manual_deskew_angle` | Tick it to try a rotation by hand on the shown sheet only. **Not saved**, and reset when you change sheet. To rotate all sheets, use `deskew_start_angle`. |
| `ink_smoothing` | Blur size in pixels after the rotation, so that the strokes of one number join into one blob. 0: none. |

**Aim for**: horizontal ruled lines on every sheet. If `auto` often reports
*no clear angle*, raise `max_deskew_angle` or set `deskew_start_angle` to the
usual slant.

### 3 · Find and crop the table

Shown on the whole sheet. The table is the largest outline on the sheet
(yellow). The crop values cut the header rows and the row labels (such as
date and pentad number) off it, so only the data cells remain (blue).

| Setting | What it does |
| --- | --- |
| `crop_top`, `crop_bottom`, `crop_left`, `crop_right` | Pixels cut off each side of the outline. A larger `crop_top` moves the top edge down, a larger `crop_left` moves the left edge right, and so on. Easiest set by dragging the edges of the blue crop. Older settings files call them `clip_up`, `clip_down`, `clip_left` and `clip_right`, which are still read. |
| `max_table_width`, `max_table_height` | Largest expected size of the outline. A larger outline (for example the page border) is taken as a failed detection, and a fixed crop around the centre of the sheet is used instead. |

The label of the blue crop says how the table was found: *detected*, or a
fixed crop because the outline was too large or not found. The crop values
only apply to a detected outline; with a fixed crop, the crop edges cannot be
dragged.

**Aim for**: the blue crop tight around the data cells, with no header text
or row labels inside, on all the sheets you check.

### 4 · Remove the ruled lines

Choose the *Cropped table* view and the *Ruled lines found* and *Without
ruled lines* views. The ruled lines are removed so only the handwriting is
left.

| Setting | What it does |
| --- | --- |
| `line_kernel_divisor_vertical`, `..._horizontal` | A line is a stroke of at least (table width / divisor) pixels. Smaller divisor: only longer lines are found, so less handwriting is mistaken for a line, but broken lines are missed (and then detected as cells). |
| `line_dilation_iterations_vertical`, `..._horizontal` | How much the found lines are thickened and extended, which bridges gaps in broken or dotted lines. |

**Aim for**: *Ruled lines found* shows the grid and no handwriting;
*Without ruled lines* shows the handwriting and no leftover line pieces.
Example values: 50, 60, 5, 5 for the INERA sheets; 35, 25, 15, 25 for the SSO
sheets.

<p>
  <img src="../assets/README/tsr-line-seen.png" alt="The table with its ruled lines" width="49%">
  <img src="../assets/README/tsr-line-removed.png" alt="The table with the ruled lines removed" width="49%">
</p>

*Left: the table with its ruled lines. Right: the same part with the ruled lines removed, only the handwriting is left.*

### 5 · Keep cells by size

Blobs of handwriting outside these sizes are rejected (shown dashed). Tall
and wide blobs are first cut at the maximum height and width. Use the
histograms (see [Statistics and histograms](#statistics-and-histograms)) and
the measuring tool to choose the values.

| Setting | What it does |
| --- | --- |
| `min_cell_width_threshold` | Narrower blobs are rejected. |
| `max_cell_width_threshold` | Wider blobs are cut into pieces of this width; pieces still wider are rejected. |
| `min_cell_height_threshold` | Lower blobs are rejected. Also used to find the table outline. |
| `max_cell_height_threshold` | Taller blobs are cut into pieces of this height (about one row); pieces still taller are rejected. |

**Aim for**: one green box per handwritten value, with dots, dashes and
specks rejected, and two values in neighbouring cells not merged into one
box.

### 6 · Group the cells into rows

Switch on the *Rows* overlay. This is how the transcription groups the cells
into rows (the `[Transcription]` section of the table settings).

| Setting | What it does |
| --- | --- |
| `row_grouping` | `columnwise`: column by column, using complete columns as a reference; more robust for tilted sheets and uneven row spacing (recommended). `kmeans`: clustering of the cell midpoints, the original method. |

The number of rows comes from the file name (days of the month + 12), or 43
if the name is not in the form `STATION_YYYYMM_SF`.

**Aim for**: each row in one colour, running straight across the table, with
the row count in the statistics matching the expected count.

## Statistics and histograms

The panel at the right shows, for the current sheet:

| Line | Meaning |
| --- | --- |
| Rotation (deskew) | The rotation applied, and how it was found (*auto*, *fixed*, *by hand*, *no clear angle*). |
| Table | *detected*, or which fixed crop was used. |
| Table size | Width × height of the cropped table, in pixels. |
| Blobs found / Cells kept / Rejected by size | The result of the size filter. |
| Rows (expected) | Rows found, with the expected number from the file name. |
| Full rows (24 cells) | Rows with a cell in every data column. |
| Boxes added in gaps | Cells added where a row had a gap. |
| Time | How long the detection took. |

Under it, two histograms show the widths and heights of all blobs. Green bars
fall inside the size thresholds, grey bars outside; the red lines are the
minimum and maximum. The real cells form a clear peak: put the thresholds
around it.

![Statistics and histograms](../assets/README/tsr-stats-histogram.png)

## Measuring

The scale bar at the bottom right is in pixels of the full-size image, and
shows the cursor position.

**Shift + drag** measures a distance, with its width and height, for example
the size of a typical cell to compare with the cell size thresholds, or the
height of the header to set `crop_top`. Escape clears the measurement.

![Measuring a cell](../assets/README/tsr-measure.png)

## Saving and opening table settings

The viewer always starts with `table_settings_default.ini`. **The default is
never changed.** To keep your values:

1. Type a name under **Save**, for example `bulungu`.
2. Press **Save table settings** (or Enter in the name field).

They are saved as `configurations/table_settings/<name>.ini`: a complete copy
of the opened table settings, with your values and all the explanatory
comments. If the name already exists, you are asked whether to replace it.
Without a name, nothing is saved.

`manual_deskew_angle` is never saved: it is only for trying a rotation on one
sheet.

To open saved table settings, choose them in **Settings file** at the top.
If you have unsaved changes, you are asked first. **Reset all** puts back all
the values of the opened table settings.

You can also edit a saved table settings file in a text editor; never edit
`table_settings_default.ini`.

## Using the table settings for a run

- **In the dashboard**: choose them under **TABLE SETTINGS**. Table settings
  saved while the dashboard runs appear there within a few seconds. The
  choice is stored in the run settings when you save them
  (see [Saving the settings](dashboard.md#saving-the-settings)).
- **In a run settings file**: set `table_settings = <name>` in `[General]`
  (the name without `.ini`; a path to a file elsewhere also works).

## Keys and mouse

| Key or action | Does |
| --- | --- |
| Scroll | Zoom |
| Drag | Pan |
| Shift + drag | Measure |
| Escape | Clear the measurement |
| f | Fit the image in the window |
| t | Switch between whole sheet and cropped table |
| ← / → | Previous / next sheet |
| Drag a blue crop edge | Change that crop value (whole sheet) |
| Drop image files | Add sheets |

## Troubleshooting

**"bad token: open the link printed in the terminal"**: the page was opened
without the `#token=...` part of the link, or the viewer was restarted. Open
the link printed in the terminal (or in the dashboard log, `[TSR]`).

**"No table: the crop of the table is empty"**: the crop values cut off more
than the whole outline. Lower the crop values, or check in the whole-sheet
view that the outline was detected.

**The table crop is a fixed crop**: no outline smaller than
`max_table_width` × `max_table_height` was found. Check the black-and-white
view (step 1): the outer lines of the table must be complete. Or raise the
maximum table size if your tables are larger.

**No sheets in the list**: `full_datadir` of the default run settings does
not exist on your computer. Start the viewer with image paths, or add images
with **Add images…** or by dropping them onto the page.

**The first detection with rows is slow**: the row grouping loads the
transcription module once, which takes a few seconds. Later detections are
fast.
