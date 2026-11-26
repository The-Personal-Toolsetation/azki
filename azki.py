import argparse
import os
import platform
import sys
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox


# Bitmask for box-drawing junctions: N=1, E=2, S=4, W=8
N, E, S, W = 1, 2, 4, 8

CHAR_TO_MASK = {
  "│": N | S,
  "─": E | W,
  "┌": E | S,
  "┐": S | W,
  "└": N | E,
  "┘": N | W,
  "├": N | E | S,
  "┤": N | S | W,
  "┬": E | S | W,
  "┴": N | E | W,
  "┼": N | E | S | W,
}

MASK_TO_CHAR = {
  N: "│",
  S: "│",
  N | S: "│",
  E: "─",
  W: "─",
  E | W: "─",
  E | S: "┌",
  S | W: "┐",
  N | E: "└",
  N | W: "┘",
  N | E | S: "├",
  N | S | W: "┤",
  E | S | W: "┬",
  N | E | W: "┴",
  N | E | S | W: "┼",
}

# Theme colors matching the screenshot
BG_COLOR = "#23272e"
GRID_COLOR = "#313640"
TOOLBAR_BG = "#23272e"
TOOLBAR_BORDER = "#5c6370"
TEXT_COLOR = "#e6edf3"
MUTED_TEXT = "#abb2bf"
ACCENT_BLUE = "#61afef"
ACTIVE_GREEN = "#98c379"
REDO_RED = "#e06c75"
PREVIEW_COLOR = "#61afef"
SELECT_FILL = "#2c3e50"
SELECT_BORDER = "#61afef"
CURSOR_COLOR = "#98c379"


class AsciiWhiteboardApp:
  def __init__(self, root: tk.Tk, import_path: str | None = None, export_path: str | None = None):
    self.root = root
    self.root.title("af - ASCII Whiteboard (azki)")
    self.root.geometry("1200x800")
    self.root.configure(bg=BG_COLOR)

    self.import_path = import_path
    self.export_path = export_path
    self.modified = False

    # Sparse 2D grid: (col, row) -> single character
    self.cells: dict[tuple[int, int], str] = {}
    self.undo_stack: list[dict[tuple[int, int], str]] = []
    self.redo_stack: list[dict[tuple[int, int], str]] = []

    # View & grid settings
    self.show_grid = True
    self.pan_x = 0
    self.pan_y = 0

    # Font & cell geometry
    self.mono_font = self._pick_monospace_font()
    self.cell_w = max(8, self.mono_font.measure("M"))
    self.cell_h = max(16, self.mono_font.metrics("linespace"))

    # Tool state: box, select, arrow, line, text (draw removed as requested)
    self.current_tool = "select"
    self.drag_start: tuple[int, int] | None = None
    self.drag_current: tuple[int, int] | None = None
    self.preview_cells: dict[tuple[int, int], str] = {}
    self.shift_held = False
    self.last_mouse_cell: tuple[int, int] | None = None

    # Selection state
    self.selection_rect: tuple[int, int, int, int] | None = None  # (c1, r1, c2, r2)
    self.moving_selection = False
    self.move_origin: tuple[int, int] | None = None
    self.move_offset = (0, 0)
    self.lifted_cells: dict[tuple[int, int], str] = {}
    self.clipboard_cells: dict[tuple[int, int], str] = {}

    # Text input state
    self.text_cursor: tuple[int, int] | None = None
    self.text_start_col: int = 0
    self.text_session_pushed_undo = False

    # Panning state
    self.panning = False
    self.pan_mouse_start = (0, 0)
    self.pan_grid_start = (0, 0)

    self._build_ui()
    self._bind_events()

    if self.import_path:
      self.load_from_file(self.import_path, push_undo=False)

    self._update_toolbar_styles()
    self._update_status()
    self.redraw()

  def _pick_monospace_font(self) -> tkfont.Font:
    system = platform.system()
    candidates = (
      ["Consolas", "Cascadia Mono", "Courier New"]
      if system == "Windows"
      else ["Menlo", "Monaco", "Courier New"]
      if system == "Darwin"
      else ["DejaVu Sans Mono", "Ubuntu Mono", "Liberation Mono", "Courier New"]
    )
    available = set(tkfont.families(self.root))
    for name in candidates:
      if name in available:
        return tkfont.Font(family=name, size=12)
    f = tkfont.nametofont("TkFixedFont").copy()
    f.configure(size=12)
    return f

  def _build_ui(self):
    # Main drawing canvas
    self.canvas = tk.Canvas(
      self.root,
      bg=BG_COLOR,
      highlightthickness=0,
      cursor="arrow",
    )
    self.canvas.pack(fill=tk.BOTH, expand=True)

    # Bottom subtle status bar
    self.status_var = tk.StringVar()
    self.status_bar = tk.Label(
      self.root,
      textvariable=self.status_var,
      bg="#1c2026",
      fg=MUTED_TEXT,
      anchor="w",
      padx=10,
      pady=3,
      font=(self.mono_font.cget("family"), 9),
    )
    self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)

    # Floating top toolbar:
    # af | files | box select arrow line text | export | [undo] [redo] | view | help
    self.toolbar_frame = tk.Frame(
      self.root,
      bg=TOOLBAR_BG,
      highlightbackground=TOOLBAR_BORDER,
      highlightthickness=1,
      padx=8,
      pady=4,
    )
    self.toolbar_frame.place(relx=0.5, y=14, anchor="n")

    tb_font = (self.mono_font.cget("family"), 11)
    tb_bold = (self.mono_font.cget("family"), 11, "bold")
    self.tb_font = tb_font
    self.tb_bold = tb_bold

    def add_sep():
      lbl = tk.Label(self.toolbar_frame, text="|", bg=TOOLBAR_BG, fg=TOOLBAR_BORDER, font=tb_font, padx=6)
      lbl.pack(side=tk.LEFT)

    def make_btn(text, command, fg=MUTED_TEXT, font=tb_font, padx=4):
      lbl = tk.Label(
        self.toolbar_frame,
        text=text,
        bg=TOOLBAR_BG,
        fg=fg,
        font=font,
        padx=padx,
        cursor="hand2",
      )
      lbl.pack(side=tk.LEFT)
      lbl.bind("<Button-1>", lambda e: command())
      lbl.bind("<Enter>", lambda e, w=lbl: w.configure(bg="#2c313c"))
      lbl.bind("<Leave>", lambda e, w=lbl: w.configure(bg=TOOLBAR_BG))
      return lbl

    # Brand
    make_btn("af", self.show_help, fg=ACCENT_BLUE, font=tb_bold, padx=4)
    add_sep()

    # Files menu button
    self.files_btn = make_btn("files", self._show_files_menu)
    add_sep()

    # Tools (draw removed; box, select, arrow, line, text kept)
    self.tool_buttons: dict[str, tk.Label] = {}
    for tool in ("box", "select", "arrow", "line", "text"):
      self.tool_buttons[tool] = make_btn(tool, lambda t=tool: self.set_tool(t))
    add_sep()

    # Export
    make_btn("export", self.show_export_dialog)
    add_sep()

    # Undo / Redo
    self.undo_btn = make_btn("[undo]", self.undo, fg=ACTIVE_GREEN)
    self.redo_btn = make_btn("[redo]", self.redo, fg=REDO_RED)
    add_sep()

    # View
    self.view_btn = make_btn("view", self._show_view_menu)
    add_sep()

    # Help
    make_btn("help", self.show_help)

    # Popup menus
    self.files_menu = tk.Menu(self.root, tearoff=0, bg="#282c34", fg=TEXT_COLOR, activebackground="#3e4451")
    self.files_menu.add_command(label="New / Clear Whiteboard", command=self.clear_whiteboard)
    self.files_menu.add_separator()
    self.files_menu.add_command(label="Paste ASCII from Clipboard (Ctrl+V)", command=self.paste_selection)
    self.files_menu.add_separator()
    self.files_menu.add_command(label="Import .txt into Whiteboard...", command=self.import_file_dialog)
    self.files_menu.add_command(label="Export Whiteboard to .txt...", command=self.export_file_dialog)
    self.files_menu.add_command(label="Save (Ctrl+S)", command=self.save_current_export)
    self.files_menu.add_separator()
    self.files_menu.add_command(label="Exit", command=self.on_close)

    self.view_menu = tk.Menu(self.root, tearoff=0, bg="#282c34", fg=TEXT_COLOR, activebackground="#3e4451")
    self.view_menu.add_command(label="Toggle Grid (G)", command=self.toggle_grid)
    self.view_menu.add_command(label="Reset Pan (0, 0)", command=self.reset_pan)

  def _bind_events(self):
    self.canvas.bind("<Configure>", lambda e: self.redraw())
    self.canvas.bind("<ButtonPress-1>", self.on_left_down)
    self.canvas.bind("<B1-Motion>", self.on_left_drag)
    self.canvas.bind("<ButtonRelease-1>", self.on_left_up)
    self.canvas.bind("<Motion>", self.on_mouse_move)

    # Pan with middle or right mouse button
    for btn in ("2", "3"):
      self.canvas.bind(f"<ButtonPress-{btn}>", self.on_pan_start)
      self.canvas.bind(f"<B{btn}-Motion>", self.on_pan_drag)
      self.canvas.bind(f"<ButtonRelease-{btn}>", self.on_pan_end)

    # Mouse wheel scrolling: vertical pan (wheel) & horizontal pan (Shift + wheel)
    self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
    self.canvas.bind("<Shift-MouseWheel>", self.on_shift_mouse_wheel)
    # Linux X11 wheel events
    self.canvas.bind("<Button-4>", lambda e: self._scroll_pan(dy=-3, horizontal=bool(e.state & 0x1)))
    self.canvas.bind("<Button-5>", lambda e: self._scroll_pan(dy=3, horizontal=bool(e.state & 0x1)))
    self.canvas.bind("<Shift-Button-4>", lambda e: self._scroll_pan(dy=-3, horizontal=True))
    self.canvas.bind("<Shift-Button-5>", lambda e: self._scroll_pan(dy=3, horizontal=True))

    self.root.bind("<KeyPress>", self.on_key_press)
    self.root.bind("<KeyRelease>", self.on_key_release)
    self.root.bind("<Control-z>", lambda e: self.undo())
    self.root.bind("<Control-y>", lambda e: self.redo())
    self.root.bind("<Control-Z>", lambda e: self.redo())
    self.root.bind("<Control-c>", lambda e: self.copy_selection())
    self.root.bind("<Control-x>", lambda e: self.cut_selection())
    self.root.bind("<Control-v>", lambda e: self.paste_selection())
    self.root.bind("<Control-s>", lambda e: self.save_current_export())
    self.root.protocol("WM_DELETE_WINDOW", self.on_close)

  # ------------------------------------------------------------------
  # Mouse Wheel Panning
  # ------------------------------------------------------------------
  def _scroll_pan(self, dy: int, horizontal: bool):
    if horizontal:
      step_x = 4 if dy > 0 else -4
      self.pan_x += step_x
    else:
      self.pan_y += dy
    self._update_status()
    self.redraw()

  def on_mouse_wheel(self, event):
    if abs(event.delta) >= 120:
      steps = -int(event.delta / 120) * 3
    else:
      steps = -2 if event.delta > 0 else 2
    self._scroll_pan(dy=steps, horizontal=bool(event.state & 0x1))

  def on_shift_mouse_wheel(self, event):
    if abs(event.delta) >= 120:
      steps = -int(event.delta / 120) * 3
    else:
      steps = -2 if event.delta > 0 else 2
    self._scroll_pan(dy=steps, horizontal=True)

  # ------------------------------------------------------------------
  # Menus & Tool switching
  # ------------------------------------------------------------------
  def _show_files_menu(self):
    x = self.files_btn.winfo_rootx()
    y = self.files_btn.winfo_rooty() + self.files_btn.winfo_height() + 4
    self.files_menu.tk_popup(x, y)

  def _show_view_menu(self):
    x = self.view_btn.winfo_rootx()
    y = self.view_btn.winfo_rooty() + self.view_btn.winfo_height() + 4
    self.view_menu.entryconfigure(0, label=f"Grid: {'ON' if self.show_grid else 'OFF'} (G)")
    self.view_menu.tk_popup(x, y)

  def set_tool(self, tool: str):
    if tool == self.current_tool:
      return
    self._finish_text_mode()
    if tool != "select":
      self.selection_rect = None
    self.current_tool = tool
    self.set_tool_cursor()
    self._update_toolbar_styles()
    self._update_status()
    self.redraw()

  def _update_toolbar_styles(self):
    for name, lbl in self.tool_buttons.items():
      if name == self.current_tool:
        lbl.configure(fg=ACTIVE_GREEN, font=self.tb_bold)
      else:
        lbl.configure(fg=MUTED_TEXT, font=self.tb_font)

    self.undo_btn.configure(fg=ACTIVE_GREEN if self.undo_stack else "#5c6370")
    self.redo_btn.configure(fg=REDO_RED if self.redo_stack else "#5c6370")

  def toggle_grid(self):
    self.show_grid = not self.show_grid
    self._update_status()
    self.redraw()

  def reset_pan(self):
    self.pan_x = 0
    self.pan_y = 0
    self._update_status()
    self.redraw()

  # ------------------------------------------------------------------
  # Undo / Redo
  # ------------------------------------------------------------------
  def push_undo(self):
    self.undo_stack.append(self.cells.copy())
    if len(self.undo_stack) > 100:
      self.undo_stack.pop(0)
    self.redo_stack.clear()
    self.modified = True
    self._update_toolbar_styles()

  def undo(self):
    self._finish_text_mode()
    if not self.undo_stack:
      return
    self.redo_stack.append(self.cells.copy())
    self.cells = self.undo_stack.pop()
    self.selection_rect = None
    self.modified = True
    self._update_toolbar_styles()
    self.redraw()

  def redo(self):
    self._finish_text_mode()
    if not self.redo_stack:
      return
    self.undo_stack.append(self.cells.copy())
    self.cells = self.redo_stack.pop()
    self.selection_rect = None
    self.modified = True
    self._update_toolbar_styles()
    self.redraw()

  # ------------------------------------------------------------------
  # Coordinate helpers
  # ------------------------------------------------------------------
  def pixel_to_cell(self, x: int, y: int) -> tuple[int, int]:
    col = (x // self.cell_w) + self.pan_x
    row = (y // self.cell_h) + self.pan_y
    return int(col), int(row)

  def cell_to_pixel(self, col: int, row: int) -> tuple[int, int]:
    x = (col - self.pan_x) * self.cell_w
    y = (row - self.pan_y) * self.cell_h
    return x, y

  # ------------------------------------------------------------------
  # Geometry & Box-drawing merging
  # ------------------------------------------------------------------
  @staticmethod
  def _merge_char(existing: str | None, add_mask: int) -> str:
    old_mask = CHAR_TO_MASK.get(existing, 0) if existing else 0
    combined = old_mask | add_mask
    return MASK_TO_CHAR.get(combined, existing or " ")

  def _build_box_cells(self, p1: tuple[int, int], p2: tuple[int, int]) -> dict[tuple[int, int], str]:
    c1, r1 = min(p1[0], p2[0]), min(p1[1], p2[1])
    c2, r2 = max(p1[0], p2[0]), max(p1[1], p2[1])
    if c1 == c2 and r1 == r2:
      return {}
    out: dict[tuple[int, int], str] = {}
    if c1 == c2:
      for r in range(r1, r2 + 1):
        mask = (N if r > r1 else 0) | (S if r < r2 else 0)
        out[(c1, r)] = self._merge_char(self.cells.get((c1, r)), mask)
      return out
    if r1 == r2:
      for c in range(c1, c2 + 1):
        mask = (W if c > c1 else 0) | (E if c < c2 else 0)
        out[(c, r1)] = self._merge_char(self.cells.get((c, r1)), mask)
      return out

    for c in range(c1, c2 + 1):
      for r in (r1, r2):
        mask = 0
        if c > c1:
          mask |= W
        if c < c2:
          mask |= E
        if c in (c1, c2):
          mask |= S if r == r1 else N
        out[(c, r)] = self._merge_char(self.cells.get((c, r)), mask)

    for r in range(r1 + 1, r2):
      for c in (c1, c2):
        out[(c, r)] = self._merge_char(self.cells.get((c, r)), N | S)
    return out

  def _orthogonal_path(self, p1: tuple[int, int], p2: tuple[int, int], flip_elbow: bool) -> list[tuple[int, int]]:
    c1, r1 = p1
    c2, r2 = p2
    if p1 == p2:
      return [p1]

    h_first = abs(c2 - c1) >= abs(r2 - r1)
    if flip_elbow:
      h_first = not h_first

    path = [p1]
    cur_c, cur_r = c1, r1
    if h_first:
      step_c = 1 if c2 > c1 else -1
      while cur_c != c2:
        cur_c += step_c
        path.append((cur_c, cur_r))
      step_r = 1 if r2 > r1 else -1
      while cur_r != r2:
        cur_r += step_r
        path.append((cur_c, cur_r))
    else:
      step_r = 1 if r2 > r1 else -1
      while cur_r != r2:
        cur_r += step_r
        path.append((cur_c, cur_r))
      step_c = 1 if c2 > c1 else -1
      while cur_c != c2:
        cur_c += step_c
        path.append((cur_c, cur_r))
    return path

  @staticmethod
  def _dir_mask(a: tuple[int, int], b: tuple[int, int]) -> int:
    dc, dr = b[0] - a[0], b[1] - a[1]
    if dc == 1:
      return E
    if dc == -1:
      return W
    if dr == 1:
      return S
    if dr == -1:
      return N
    return 0

  def _build_line_cells(
    self, p1: tuple[int, int], p2: tuple[int, int], is_arrow: bool = False
  ) -> dict[tuple[int, int], str]:
    path = self._orthogonal_path(p1, p2, self.shift_held)
    if len(path) < 2:
      return {}
    out: dict[tuple[int, int], str] = {}
    last_idx = len(path) - 1
    for i, pt in enumerate(path):
      if is_arrow and i == last_idx:
        prev = path[i - 1]
        dc, dr = pt[0] - prev[0], pt[1] - prev[1]
        if dc == 1:
          out[pt] = "▶"
        elif dc == -1:
          out[pt] = "◀"
        elif dr == 1:
          out[pt] = "▼"
        elif dr == -1:
          out[pt] = "▲"
      else:
        mask = 0
        if i > 0:
          mask |= self._dir_mask(pt, path[i - 1])
        if i < last_idx:
          mask |= self._dir_mask(pt, path[i + 1])
        out[pt] = self._merge_char(self.cells.get(pt), mask)
    return out

  # ------------------------------------------------------------------
  # Mouse interaction
  # ------------------------------------------------------------------
  def on_mouse_move(self, event):
    col, row = self.pixel_to_cell(event.x, event.y)
    self.last_mouse_cell = (col, row)
    self._update_status(col, row)

  def on_left_down(self, event):
    self.canvas.focus_set()
    col, row = self.pixel_to_cell(event.x, event.y)
    self.last_mouse_cell = (col, row)

    if self.current_tool == "text":
      self._finish_text_mode()
      self.text_cursor = (col, row)
      self.text_start_col = col
      self.text_session_pushed_undo = False
      self.redraw()
      return

    if self.current_tool == "select":
      if self.selection_rect and self._in_rect(col, row, self.selection_rect):
        self.moving_selection = True
        self.move_origin = (col, row)
        self.move_offset = (0, 0)
        c1, r1, c2, r2 = self.selection_rect
        self.lifted_cells = {}
        for (c, r), ch in list(self.cells.items()):
          if c1 <= c <= c2 and r1 <= r <= r2:
            self.lifted_cells[(c, r)] = ch
        return
      else:
        self.selection_rect = (col, row, col, row)
        self.drag_start = (col, row)
        self.drag_current = (col, row)
        self.redraw()
        return

    # box, line, arrow
    self.drag_start = (col, row)
    self.drag_current = (col, row)
    self.preview_cells = {}
    self.redraw()

  def on_left_drag(self, event):
    col, row = self.pixel_to_cell(event.x, event.y)
    self.last_mouse_cell = (col, row)
    self._update_status(col, row)

    if self.current_tool == "select":
      if self.moving_selection and self.move_origin:
        dc = col - self.move_origin[0]
        dr = row - self.move_origin[1]
        self.move_offset = (dc, dr)
        self.redraw()
        return
      if self.drag_start:
        self.drag_current = (col, row)
        c1, r1 = self.drag_start
        self.selection_rect = (min(c1, col), min(r1, row), max(c1, col), max(r1, row))
        self.redraw()
        return

    if self.drag_start and self.current_tool in ("box", "line", "arrow"):
      self.drag_current = (col, row)
      if self.current_tool == "box":
        self.preview_cells = self._build_box_cells(self.drag_start, self.drag_current)
      elif self.current_tool == "line":
        self.preview_cells = self._build_line_cells(self.drag_start, self.drag_current, is_arrow=False)
      elif self.current_tool == "arrow":
        self.preview_cells = self._build_line_cells(self.drag_start, self.drag_current, is_arrow=True)
      self.redraw()

  def on_left_up(self, event):
    if self.current_tool == "select":
      if self.moving_selection:
        dc, dr = self.move_offset
        if (dc, dr) != (0, 0) and self.lifted_cells:
          self.push_undo()
          for pos in self.lifted_cells:
            self.cells.pop(pos, None)
          for (c, r), ch in self.lifted_cells.items():
            self.cells[(c + dc, r + dr)] = ch
          c1, r1, c2, r2 = self.selection_rect
          self.selection_rect = (c1 + dc, r1 + dr, c2 + dc, r2 + dr)
        self.moving_selection = False
        self.move_origin = None
        self.move_offset = (0, 0)
        self.lifted_cells = {}
        self.redraw()
        return
      self.drag_start = None
      self.drag_current = None
      self.redraw()
      return

    if self.drag_start and self.preview_cells:
      self.push_undo()
      self.cells.update(self.preview_cells)
    self.drag_start = None
    self.drag_current = None
    self.preview_cells = {}
    self.redraw()

  def on_pan_start(self, event):
    self.panning = True
    self.pan_mouse_start = (event.x, event.y)
    self.pan_grid_start = (self.pan_x, self.pan_y)
    self.canvas.configure(cursor="fleur")

  def on_pan_drag(self, event):
    if not self.panning:
      return
    dx = (event.x - self.pan_mouse_start[0]) // self.cell_w
    dy = (event.y - self.pan_mouse_start[1]) // self.cell_h
    self.pan_x = self.pan_grid_start[0] - dx
    self.pan_y = self.pan_grid_start[1] - dy
    self._update_status()
    self.redraw()

  def on_pan_end(self, event):
    self.panning = False
    self.set_tool_cursor()

  def set_tool_cursor(self):
    cursor_map = {
      "box": "crosshair",
      "line": "crosshair",
      "arrow": "crosshair",
      "select": "arrow",
      "text": "xterm",
    }
    self.canvas.configure(cursor=cursor_map.get(self.current_tool, "crosshair"))

  # ------------------------------------------------------------------
  # Keyboard & Selection / External Clipboard actions
  # ------------------------------------------------------------------
  def _finish_text_mode(self):
    self.text_cursor = None
    self.text_session_pushed_undo = False

  def on_key_release(self, event):
    if event.keysym in ("Shift_L", "Shift_R"):
      self.shift_held = False

  def on_key_press(self, event):
    if event.keysym in ("Shift_L", "Shift_R"):
      self.shift_held = True
      return

    # Ignore shortcuts with Ctrl/Meta here (handled by dedicated bindings)
    if event.state & 0x4:
      return

    # Text typing mode
    if self.current_tool == "text" and self.text_cursor is not None:
      col, row = self.text_cursor
      if event.keysym == "Escape":
        self._finish_text_mode()
        self.redraw()
        return
      if event.keysym == "Return":
        self.text_cursor = (self.text_start_col, row + 1)
        self.redraw()
        return
      if event.keysym == "BackSpace":
        if not self.text_session_pushed_undo:
          self.push_undo()
          self.text_session_pushed_undo = True
        new_col = col - 1
        self.cells.pop((new_col, row), None)
        self.text_cursor = (new_col, row)
        self.modified = True
        self.redraw()
        return
      if event.keysym in ("Left", "Right", "Up", "Down"):
        dc = -1 if event.keysym == "Left" else 1 if event.keysym == "Right" else 0
        dr = -1 if event.keysym == "Up" else 1 if event.keysym == "Down" else 0
        self.text_cursor = (col + dc, row + dr)
        self.redraw()
        return
      if event.char and event.char.isprintable():
        if not self.text_session_pushed_undo:
          self.push_undo()
          self.text_session_pushed_undo = True
        self.cells[(col, row)] = event.char
        self.text_cursor = (col + 1, row)
        self.modified = True
        self.redraw()
        return

    # Global hotkeys when not typing text
    key_lower = event.keysym.lower()
    if key_lower == "g":
      self.toggle_grid()
    elif event.keysym in ("Delete", "BackSpace") and self.selection_rect:
      self.delete_selection()
    elif event.keysym == "Escape":
      self.selection_rect = None
      self.redraw()
    elif key_lower == "b":
      self.set_tool("box")
    elif key_lower == "s":
      self.set_tool("select")
    elif key_lower == "a":
      self.set_tool("arrow")
    elif key_lower == "l":
      self.set_tool("line")
    elif key_lower == "t":
      self.set_tool("text")

  @staticmethod
  def _in_rect(col: int, row: int, rect: tuple[int, int, int, int]) -> bool:
    c1, r1, c2, r2 = rect
    return c1 <= col <= c2 and r1 <= row <= r2

  def delete_selection(self):
    if not self.selection_rect:
      return
    c1, r1, c2, r2 = self.selection_rect
    targets = [(c, r) for (c, r) in self.cells if c1 <= c <= c2 and r1 <= r <= r2]
    if targets:
      self.push_undo()
      for pos in targets:
        self.cells.pop(pos, None)
      self.redraw()

  def copy_selection(self):
    if not self.selection_rect:
      return
    c1, r1, c2, r2 = self.selection_rect
    self.clipboard_cells = {
      (c - c1, r - r1): ch
      for (c, r), ch in self.cells.items()
      if c1 <= c <= c2 and r1 <= r <= r2
    }
    # Also copy selected ASCII block to the system clipboard
    lines: list[str] = []
    for r in range(r1, r2 + 1):
      row_str = "".join(self.cells.get((c, r), " ") for c in range(c1, c2 + 1)).rstrip()
      lines.append(row_str)
    ascii_text = "\n".join(lines)
    self.root.clipboard_clear()
    self.root.clipboard_append(ascii_text)

  def cut_selection(self):
    self.copy_selection()
    self.delete_selection()

  @staticmethod
  def _parse_ascii_to_relative_cells(text: str) -> dict[tuple[int, int], str]:
    raw: dict[tuple[int, int], str] = {}
    for dr, raw_line in enumerate(text.splitlines()):
      line = raw_line.expandtabs(4)
      for dc, ch in enumerate(line):
        if ch != " " and ch != "\r":
          raw[(dc, dr)] = ch
    if not raw:
      return {}
    min_dc = min(c for c, _ in raw)
    min_dr = min(r for _, r in raw)
    return {(c - min_dc, r - min_dr): ch for (c, r), ch in raw.items()}

  def paste_selection(self):
    # Prefer system clipboard so external ASCII diagrams can be pasted directly
    cells_to_paste: dict[tuple[int, int], str] = {}
    try:
      sys_text = self.root.clipboard_get()
      if isinstance(sys_text, str) and sys_text.strip():
        cells_to_paste = self._parse_ascii_to_relative_cells(sys_text)
    except tk.TclError:
      pass

    if not cells_to_paste:
      cells_to_paste = self.clipboard_cells
    if not cells_to_paste:
      return

    # Determine target top-left cell
    if self.current_tool == "text" and self.text_cursor is not None:
      base_c, base_r = self.text_cursor
      self._finish_text_mode()
    elif self.selection_rect is not None:
      c1, r1, c2, r2 = self.selection_rect
      if c1 == c2 and r1 == r2:
        base_c, base_r = c1, r1
      else:
        base_c, base_r = c1 + 2, r1 + 2
    elif self.last_mouse_cell is not None:
      base_c, base_r = self.last_mouse_cell
    else:
      base_c, base_r = self.pan_x + 4, self.pan_y + 4

    self.push_undo()
    max_dc = max(c for c, _ in cells_to_paste)
    max_dr = max(r for _, r in cells_to_paste)
    for (dc, dr), ch in cells_to_paste.items():
      self.cells[(base_c + dc, base_r + dr)] = ch

    self.set_tool("select")
    self.selection_rect = (base_c, base_r, base_c + max_dc, base_r + max_dr)
    self.redraw()

  # ------------------------------------------------------------------
  # Serialization (Export / Import ASCII)
  # ------------------------------------------------------------------
  def to_ascii_text(self) -> str:
    if not self.cells:
      return ""
    min_c = min(c for c, _ in self.cells)
    max_c = max(c for c, _ in self.cells)
    min_r = min(r for _, r in self.cells)
    max_r = max(r for _, r in self.cells)

    lines: list[str] = []
    for r in range(min_r, max_r + 1):
      row_chars = [self.cells.get((c, r), " ") for c in range(min_c, max_c + 1)]
      lines.append("".join(row_chars).rstrip())
    return "\n".join(lines)

  def load_ascii_text(self, text: str, offset: tuple[int, int] = (0, 0), push_undo: bool = True):
    if push_undo:
      self.push_undo()
    self.cells.clear()
    ox, oy = offset
    for r, raw_line in enumerate(text.splitlines()):
      line = raw_line.expandtabs(4)
      for c, ch in enumerate(line):
        if ch != " " and ch != "\r":
          self.cells[(ox + c, oy + r)] = ch
    if not push_undo:
      self.modified = False
    self._update_toolbar_styles()
    self.redraw()

  def load_from_file(self, path: str, push_undo: bool = True):
    try:
      with open(path, "r", encoding="utf-8") as f:
        content = f.read()
      self.load_ascii_text(content, offset=(0, 0), push_undo=push_undo)
      self.import_path = path
      self._update_status()
    except Exception as exc:
      messagebox.showerror("Import Error", f"Failed to import '{path}':\n{exc}")

  def save_to_file(self, path: str):
    try:
      parent = os.path.dirname(os.path.abspath(path))
      if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)
      with open(path, "w", encoding="utf-8") as f:
        f.write(self.to_ascii_text())
      self.export_path = path
      self.modified = False
      self._update_status()
    except Exception as exc:
      messagebox.showerror("Export Error", f"Failed to export '{path}':\n{exc}")

  def clear_whiteboard(self):
    if self.cells:
      self.push_undo()
      self.cells.clear()
      self.selection_rect = None
      self.text_cursor = None
      self.redraw()

  def import_file_dialog(self):
    path = filedialog.askopenfilename(
      title="Import ASCII .txt into Whiteboard",
      filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
    )
    if path:
      self.load_from_file(path, push_undo=True)

  def export_file_dialog(self):
    initial = os.path.basename(self.export_path) if self.export_path else "whiteboard.txt"
    path = filedialog.asksaveasfilename(
      title="Export Whiteboard to .txt",
      defaultextension=".txt",
      initialfile=initial,
      filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
    )
    if path:
      self.save_to_file(path)

  def save_current_export(self):
    if self.export_path:
      self.save_to_file(self.export_path)
    else:
      self.export_file_dialog()

  # ------------------------------------------------------------------
  # Export / Import Whiteboard Dialog & Help
  # ------------------------------------------------------------------
  def show_export_dialog(self):
    win = tk.Toplevel(self.root)
    win.title("Export / Import Whiteboard")
    win.geometry("760x540")
    win.configure(bg=BG_COLOR)
    win.transient(self.root)

    info = tk.Label(
      win,
      text="ASCII Output (you can copy, save to .txt, or paste/edit & apply back onto the whiteboard):",
      bg=BG_COLOR,
      fg=MUTED_TEXT,
      anchor="w",
      padx=12,
      pady=8,
    )
    info.pack(fill=tk.X)

    txt = tk.Text(
      win,
      bg="#1c2026",
      fg=TEXT_COLOR,
      insertbackground=TEXT_COLOR,
      font=self.mono_font,
      wrap="none",
      padx=10,
      pady=10,
    )
    txt.insert("1.0", self.to_ascii_text())
    txt.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 10))

    btn_bar = tk.Frame(win, bg=BG_COLOR, pady=8)
    btn_bar.pack(fill=tk.X, padx=12)

    def copy_clip():
      content = txt.get("1.0", "end-1c")
      self.root.clipboard_clear()
      self.root.clipboard_append(content)
      info.configure(text="Copied ASCII art to clipboard!", fg=ACTIVE_GREEN)

    def apply_to_board():
      content = txt.get("1.0", "end-1c")
      self.load_ascii_text(content, offset=(0, 0), push_undo=True)
      info.configure(text="Applied ASCII text onto whiteboard!", fg=ACTIVE_GREEN)

    def save_txt():
      self.export_file_dialog()
      if self.export_path:
        info.configure(text=f"Saved to {self.export_path}", fg=ACTIVE_GREEN)

    for label, cmd, fg in [
      ("Copy to Clipboard", copy_clip, ACCENT_BLUE),
      ("Apply to Whiteboard", apply_to_board, ACTIVE_GREEN),
      ("Save .txt...", save_txt, TEXT_COLOR),
      ("Close", win.destroy, REDO_RED),
    ]:
      b = tk.Button(
        btn_bar,
        text=label,
        command=cmd,
        bg="#2c313c",
        fg=fg,
        activebackground="#3e4451",
        activeforeground=fg,
        relief=tk.FLAT,
        padx=12,
        pady=5,
        cursor="hand2",
      )
      b.pack(side=tk.LEFT, padx=(0, 8))

  def show_help(self):
    help_text = (
      "azki - ASCII Whiteboard (af style)\n\n"
      "Tools:\n"
      "  box  (B) : Click & drag to draw boxes\n"
      "  select (S) : Drag to select, drag inside to move, Del to delete,\n"
      "         Ctrl+C / Ctrl+X / Ctrl+V to copy/cut/paste\n"
      "  arrow  (A) : Click & drag to draw orthogonal arrows (Shift flips bend)\n"
      "  line   (L) : Click & drag to draw orthogonal lines (Shift flips bend)\n"
      "  text   (T) : Click cell & type text (Enter = newline, Esc = finish)\n\n"
      "Navigation & Controls:\n"
      "  Mouse Wheel     : Scroll whiteboard Up / Down\n"
      "  Shift + Mouse Wheel : Scroll whiteboard Left / Right\n"
      "  Right/Middle drag   : Pan whiteboard freely\n"
      "  G           : Show ON/OFF grid\n"
      "  Ctrl+V        : Paste external ASCII from clipboard onto whiteboard\n"
      "  Ctrl+Z / Y      : Undo / Redo\n"
      "  Ctrl+S        : Save to --export file (or Save As)\n"
    )
    messagebox.showinfo("Help - azki ASCII Whiteboard", help_text)

  def on_close(self):
    if self.export_path and self.modified:
      self.save_to_file(self.export_path)
    self.root.destroy()

  # ------------------------------------------------------------------
  # Rendering
  # ------------------------------------------------------------------
  def _update_status(self, col: int | None = None, row: int | None = None):
    pos = f"({col}, {row})" if col is not None else f"pan=({self.pan_x}, {self.pan_y})"
    grid_str = "ON" if self.show_grid else "OFF"
    file_info = ""
    if self.import_path:
      file_info += f" | in: {self.import_path}"
    if self.export_path:
      file_info += f" | out: {self.export_path}"
    self.status_var.set(f"Tool: {self.current_tool} | {pos} | Grid: {grid_str}{file_info}")

  def _draw_cell_glyph(self, col: int, row: int, ch: str, color: str):
    x0, y0 = self.cell_to_pixel(col, row)
    cx = x0 + self.cell_w / 2
    cy = y0 + self.cell_h / 2
    x1 = x0 + self.cell_w
    y1 = y0 + self.cell_h

    # Crisp vector rendering for box-drawing characters so lines join seamlessly
    if ch in CHAR_TO_MASK:
      mask = CHAR_TO_MASK[ch]
      lw = 1.6
      if (mask & N) and (mask & S):
        self.canvas.create_line(cx, y0, cx, y1, fill=color, width=lw, capstyle=tk.PROJECTING)
      elif mask & N:
        self.canvas.create_line(cx, y0, cx, cy, fill=color, width=lw, capstyle=tk.PROJECTING)
      elif mask & S:
        self.canvas.create_line(cx, cy, cx, y1, fill=color, width=lw, capstyle=tk.PROJECTING)

      if (mask & W) and (mask & E):
        self.canvas.create_line(x0, cy, x1, cy, fill=color, width=lw, capstyle=tk.PROJECTING)
      elif mask & W:
        self.canvas.create_line(x0, cy, cx, cy, fill=color, width=lw, capstyle=tk.PROJECTING)
      elif mask & E:
        self.canvas.create_line(cx, cy, x1, cy, fill=color, width=lw, capstyle=tk.PROJECTING)
      return

    # Crisp vector rendering for arrowheads
    if ch in ("▶", "►"):
      self.canvas.create_polygon(
        x0 + 2, cy - 4, x1 - 1, cy, x0 + 2, cy + 4, fill=color, outline=color
      )
      return
    if ch in ("◀", "◄"):
      self.canvas.create_polygon(
        x1 - 2, cy - 4, x0 + 1, cy, x1 - 2, cy + 4, fill=color, outline=color
      )
      return
    if ch == "▲":
      self.canvas.create_polygon(
        cx - 4, y1 - 3, cx, y0 + 2, cx + 4, y1 - 3, fill=color, outline=color
      )
      return
    if ch == "▼":
      self.canvas.create_polygon(
        cx - 4, y0 + 3, cx, y1 - 2, cx + 4, y0 + 3, fill=color, outline=color
      )
      return

    self.canvas.create_text(cx, cy, text=ch, fill=color, font=self.mono_font)

  def redraw(self):
    self.canvas.delete("all")
    w = self.canvas.winfo_width()
    h = self.canvas.winfo_height()
    if w <= 1 or h <= 1:
      return

    cols_vis = (w // self.cell_w) + 2
    rows_vis = (h // self.cell_h) + 2

    # 1. Draw grid if enabled
    if self.show_grid:
      for c in range(cols_vis):
        x = c * self.cell_w
        self.canvas.create_line(x, 0, x, h, fill=GRID_COLOR)
      for r in range(rows_vis):
        y = r * self.cell_h
        self.canvas.create_line(0, y, w, y, fill=GRID_COLOR)

    # 2. Selection highlight rectangle
    if self.selection_rect:
      c1, r1, c2, r2 = self.selection_rect
      dc, dr = self.move_offset if self.moving_selection else (0, 0)
      sx1, sy1 = self.cell_to_pixel(c1 + dc, r1 + dr)
      sx2, sy2 = self.cell_to_pixel(c2 + dc + 1, r2 + dr + 1)
      self.canvas.create_rectangle(
        sx1, sy1, sx2, sy2, fill=SELECT_FILL, outline=SELECT_BORDER, dash=(4, 2), stipple="gray25"
      )

    # 3. Compose visible cells
    min_c, max_c = self.pan_x - 1, self.pan_x + cols_vis
    min_r, max_r = self.pan_y - 1, self.pan_y + rows_vis

    hidden_positions = set(self.lifted_cells.keys()) if self.moving_selection else set()

    for (c, r), ch in self.cells.items():
      if (c, r) in hidden_positions or (c, r) in self.preview_cells:
        continue
      if min_c <= c <= max_c and min_r <= r <= max_r:
        self._draw_cell_glyph(c, r, ch, TEXT_COLOR)

    # Lifted selection cells while dragging
    if self.moving_selection and self.lifted_cells:
      dc, dr = self.move_offset
      for (c, r), ch in self.lifted_cells.items():
        nc, nr = c + dc, r + dr
        if min_c <= nc <= max_c and min_r <= nr <= max_r:
          self._draw_cell_glyph(nc, nr, ch, PREVIEW_COLOR)

    # Live tool preview
    for (c, r), ch in self.preview_cells.items():
      if min_c <= c <= max_c and min_r <= r <= max_r:
        self._draw_cell_glyph(c, r, ch, PREVIEW_COLOR)

    # 4. Text cursor highlight
    if self.current_tool == "text" and self.text_cursor is not None:
      tc, tr = self.text_cursor
      tx0, ty0 = self.cell_to_pixel(tc, tr)
      self.canvas.create_rectangle(
        tx0, ty0, tx0 + self.cell_w, ty0 + self.cell_h, outline=CURSOR_COLOR, width=2
      )


def parse_args(argv: list[str]) -> argparse.Namespace:
  parser = argparse.ArgumentParser(description="azki - ASCII Whiteboard (af-style) with CLI txt import/export.")
  parser.add_argument("-i", "--import", dest="import_file", help="Import ASCII .txt file into whiteboard on startup")
  parser.add_argument("-o", "--export", dest="export_file", help="Export ASCII .txt file path (Ctrl+S & on exit)")
  return parser.parse_args(argv)


def main():
  args = parse_args(sys.argv[1:])
  root = tk.Tk()
  app = AsciiWhiteboardApp(root, import_path=args.import_file, export_path=args.export_file)
  root.mainloop()


if __name__ == "__main__":
  main()