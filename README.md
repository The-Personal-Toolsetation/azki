# azki

A lightweight, dark-themed **ASCII Whiteboard** written in pure Python (`tkinter`) with zero external dependencies, inspired by ASCIIFlow for my own personal use.

Draw clean Unicode box-drawing diagrams, flowcharts, and Gantt-style sketches directly on a monospace grid, with seamless line junctions and `.txt` import/export support.

---

## Features

- **Clean Diagramming Tools**
  - **`box` (`B`)**: Click and drag to draw crisp rectangular boxes (`┌─┐│└┘`) with automatic junction merging (`├ ┤ ┬ ┴ ┼`).
  - **`line` (`L`)**: Draw orthogonal lines with smart L-shaped routing (hold `Shift` to flip the bend direction).
  - **`arrow` (`A`)**: Draw orthogonal arrows with directional arrowheads (`▶ ◀ ▲ ▼`).
  - **`text` (`T`)**: Click any cell to type directly on the grid (`Enter` for newline, `Backspace` to erase, `Esc` to finish).
  - **`select` (`S`)**: Drag to select a region, drag inside to move it, `Delete`/`Backspace` to clear, or `Ctrl+C` / `Ctrl+X` / `Ctrl+V` to copy, cut, and paste.
- **Undo / Redo**: Full history stack (`Ctrl+Z` / `Ctrl+Y` or `[undo]` / `[redo]` in the toolbar).
- **Toggleable Grid & Panning**: Show or hide the grid (`G` or via `view` menu) and pan across the infinite canvas using right-click or middle-click drag.
- **Export & Live Whiteboard Sync**:
  - Open the `export` dialog to copy ASCII output to the clipboard, save to `.txt`, or edit ASCII text and apply it straight back onto the whiteboard.
- **CLI `.txt` Import & Export**: Load an existing `.txt` diagram on startup and save directly to an output `.txt` file via command-line arguments.
- **Zero Dependencies**: Built entirely with Python's standard library (`tkinter`).

---

## Requirements

- **Python 3.10+** (with `tkinter` enabled — included by default on Windows and macOS; on some Linux distros install via `sudo apt install python3-tk`).

---

## Getting Started

1. Clone the repository:

   ```bash
   git clone https://github.com/<your-username>/azki.git
   cd azki
   ```

2. Run the whiteboard:

   ```bash
   python ascii_whiteboard.py
   ```

   *(Replace `ascii_whiteboard.py` with your main script filename if renamed.)*

---

## CLI Usage

Import a `.txt` file onto the whiteboard on startup, and optionally specify an export `.txt` path:

```bash
# Import a diagram from a .txt file
python ascii_whiteboard.py --import diagram.txt

# Import from input.txt and export to output.txt (saved via Ctrl+S or on exit)
python ascii_whiteboard.py -i input.txt -o output.txt
```

### Arguments

| Flag | Description |
| :--- | :--- |
| `-i`, `--import <path>` | Import an ASCII/Unicode `.txt` file into the whiteboard at startup |
| `-o`, `--export <path>` | Set the target `.txt` file path for saving (`Ctrl+S` and auto-save on exit) |

---

## Keyboard Shortcuts & Controls

| Action | Shortcut / Control |
| :--- | :--- |
| Box tool | `B` |
| Select tool | `S` |
| Arrow tool | `A` |
| Line tool | `L` |
| Text tool | `T` |
| Flip elbow direction (`line` / `arrow`) | Hold `Shift` while dragging |
| Toggle grid ON / OFF | `G` |
| Pan canvas | Right-click or Middle-click drag |
| Undo / Redo | `Ctrl+Z` / `Ctrl+Y` |
| Copy / Cut / Paste selection | `Ctrl+C` / `Ctrl+X` / `Ctrl+V` |
| Delete selection | `Delete` or `Backspace` |
| Save to `--export` file (or Save As) | `Ctrl+S` |
| Clear selection / Exit text mode | `Esc` |

---

## License

GNU General Public License v3.0 (GPL-3.0).
