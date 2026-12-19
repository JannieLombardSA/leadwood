# How GPU Dashboard meets its coding and interface standards

The project follows a written coding standard and published GUI guidelines. Most rules
are checked by a program on every release, so they can't quietly slip.

## Checked automatically (`tools/check_standard.py`)

The release workflow and the test suite both run this check. A release can't be published
while it finds a problem.

| Rule | Where it applies |
|---|---|
| PEP 8 layout, lines of at most 79 characters | every Python file |
| A description on every module, class and function (PEP 257) | every Python file |
| Every function's description lists each argument (`Arguments:`, as `name -- what it is`) and what it gives back (`Returns:`) | every Python file |
| Every regular expression has a comment with an example of what it matches | every Python file |
| At most 3 parameters per function; more go in one object | e.g. `AppContext`, `WidgetCommands` |
| No conditional expression inside another; blocks nested at most 3 deep | every function |
| A parameter is never given a new value inside its function | every function |
| No colour values in code | colours live only in `resources/style/tokens.json` |
| No sentences in ViewModels or Views; every words key exists and is used | words live only in `resources/lang/en-GB.json` |

## Commenting

The project follows the commenting standard in the LL coding standard,
for every language (Python, QML, shell):

- **Every file** starts with a description of what it is for.
- **Every function, method and class** says what it does, every
  argument (with its unit, and what None means) and what it returns,
  including when something is missing or fails.
- **Comments explain why**, not what: every constant and magic number
  (where its value comes from), every regular expression (an example of
  what it matches), example lines of the command output the code reads,
  workarounds and the problem they avoid, and any order that matters.
- **Comments are kept true**: changed in the same commit as the code.

The first three points are enforced by `tools/check_standard.py`; the
rest is checked in review.

Example:

```python
def read_number(path, scale=1.0):
    """Read a number from a kernel file and convert its unit.

    The kernel writes whole numbers in small units (thousandths of a
    degree, microwatts), so `scale` turns them into everyday units.

    Arguments:
    path -- the file to read
    scale -- what to divide by, e.g. 1000 for millidegrees to °C

    Returns:
    The number divided by `scale`, or None if the file is missing or
    doesn't hold a whole number.
    """
```

## Built in by design

- **MVVM layers.** Models never import Qt and are unit-tested without a display. Views
  hold no logic; they show ViewModel state and pass clicks back.
- **Data in data files, not in code.** Words in `resources/lang/en-GB.json`, release notes in
  `resources/lang/whats-new.en-GB.json`, the reportable areas in `resources/report/areas.json`,
  colours and sizes in `resources/style/tokens.json`, the look in `resources/style/app.qss`.
- **Responsive layout.** No fixed column counts: pages use `views/responsive.py` (ResponsiveGrid for tiles and cards, ResponsiveRow for a sentence and its button or a row of buttons), so every page fits from the narrowest window (`min_width` in tokens.json) to a wide monitor without sideways scrolling. Column widths are style tokens.
- **One place for each thing.** One words file per language (a translation is a copy of the English one, and the tests check it has every key and placeholder), one style
  file with tokens, one theme service, one log set-up. A change is made once.
- **Logging.** Daily log files in `~/.local/state/gpu-dashboard/logs`, kept 14 days.
- **Errors never crash the app.** Slow work runs in the background; a failure becomes a
  sentence on screen and a line in the log.
- **Security.** App updates come only from this repository's releases and are checked
  against SHA-256 checksums. Drivers come only from the distribution's own repositories.
  Archives are unpacked safely and swapped in at once.

## Interface guidelines

| Guideline | How the app follows it |
|---|---|
| At most three text sizes | body, heading and display (big figures) only |
| No all-capital words | titles use sentence case |
| Readable line lengths | paragraphs are capped at about 60 characters per line |
| No blue for text or small objects | links use the text colour; graphs use aqua |
| At most seven colours, each with one meaning | data, good, warning, critical, secondary, hairline, highlight |
| Never colour alone | every status has an icon and a word |
| Explain missing data | a tile the card can't report says why |
| Feedback for anything longer than a moment | progress bars and live logs for updates |
| Keyboard use | Ctrl+1 to Ctrl+6 open the pages, F5 refreshes, Ctrl+Q quits |
| Numbers easy to compare | numbers in tables are right-aligned |
| Follow the desktop | uses the system's light or dark palette and fonts; the Plasma widget uses Plasma's theme colours |
