from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk


APP_TITLE = "Copasty"
STATE_PATH = Path(__file__).with_name("copasty_state.json")
DEFAULT_TERMINAL_COLUMNS = 120
DEFAULT_WINDOW_COLUMNS = DEFAULT_TERMINAL_COLUMNS // 2
DEFAULT_TOOLBAR_ORDER = ["copy", "paste", "undo", "redo", "clear", "compact"]
TOOLBAR_BUTTONS = {
    "copy": {"label": "Copy", "symbol": "\uE8C8"},
    "paste": {"label": "Paste", "symbol": "\uE77F"},
    "undo": {"label": "Undo", "symbol": "\uE7A7"},
    "redo": {"label": "Redo", "symbol": "\uE7A6"},
    "clear": {"label": "Clear", "symbol": "\uE74D"},
    "compact": {"label": "Compact", "symbol": "\uE740"},
}
BUTTON_SIZE_OPTIONS = ("small", "medium", "large")
SMALL_ICON_FONT = ("Segoe Fluent Icons", 14)
SETTINGS_ICON = "\uE713"

COLORS = {
    "window_bg": "#161616",
    "panel_bg": "#161616",
    "editor_bg": "#111111",
    "editor_fg": "#f2f2f2",
    "status_fg": "#a9b0b8",
    "button_bg": "#242424",
    "button_fg": "#f2f2f2",
    "button_active": "#303030",
    "border": "#2a2a2a",
}

DEFAULT_STATE = {
    "always_on_top": True,
    "geometry": None,
    "font_size": 8,
    "compact_mode": False,
    "button_size": "medium",
    "hidden_buttons": [],
    "toolbar_order": list(DEFAULT_TOOLBAR_ORDER),
}

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_APP = 0x8000
WM_TRAYICON = WM_APP + 1
WM_SETICON = 0x0080
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
IDI_APPLICATION = 32512
IMAGE_ICON = 1
LR_DEFAULTSIZE = 0x00000040
LR_SHARED = 0x00008000
CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001
WS_OVERLAPPED = 0x00000000
WS_SYSMENU = 0x00080000
CW_USEDEFAULT = 0x80000000
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002
MF_STRING = 0x0000
ID_TRAY_TOGGLE = 1001
ID_TRAY_EXIT = 1002
ICON_SMALL = 0
LRESULT = getattr(wintypes, "LRESULT", ctypes.c_ssize_t)
HCURSOR = getattr(wintypes, "HCURSOR", wintypes.HANDLE)
HBRUSH = getattr(wintypes, "HBRUSH", wintypes.HANDLE)


def _loword(value: int) -> int:
    return value & 0xFFFF


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", HCURSOR),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

user32.DefWindowProcW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND


class WindowsTrayBridge:
    def __init__(self, on_toggle, on_exit) -> None:
        self._on_toggle = on_toggle
        self._on_exit = on_exit
        self._thread: threading.Thread | None = None
        self._hwnd: int | None = None
        self._class_name = f"CopastyTrayWindow{kernel32.GetCurrentProcessId()}"
        self._icon = None
        self._nid = NOTIFYICONDATAW()
        self._wndproc = WNDPROC(self._window_proc)
        self._ready = threading.Event()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_message_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)
        if not self._hwnd:
            raise RuntimeError("Could not initialize tray icon")

    def stop(self) -> None:
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _run_message_loop(self) -> None:
        hinstance = kernel32.GetModuleHandleW(None)
        wndclass = WNDCLASSW()
        wndclass.style = CS_HREDRAW | CS_VREDRAW
        wndclass.lpfnWndProc = self._wndproc
        wndclass.hInstance = hinstance
        wndclass.lpszClassName = self._class_name
        user32.RegisterClassW(ctypes.byref(wndclass))

        hwnd = user32.CreateWindowExW(
            0,
            self._class_name,
            self._class_name,
            WS_OVERLAPPED | WS_SYSMENU,
            0,
            0,
            CW_USEDEFAULT,
            CW_USEDEFAULT,
            None,
            None,
            hinstance,
            None,
        )
        self._hwnd = hwnd
        self._icon = user32.LoadImageW(None, ctypes.c_wchar_p("#32512"), IMAGE_ICON, 0, 0, LR_DEFAULTSIZE | LR_SHARED)
        if not self._icon:
            self._icon = user32.LoadIconW(None, IDI_APPLICATION)

        user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, self._icon)

        self._nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        self._nid.hWnd = hwnd
        self._nid.uID = 1
        self._nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        self._nid.uCallbackMessage = WM_TRAYICON
        self._nid.hIcon = self._icon
        self._nid.szTip = APP_TITLE
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid))

        self._ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _window_proc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_COMMAND:
            command = _loword(wparam)
            if command == ID_TRAY_TOGGLE:
                self._on_toggle()
            elif command == ID_TRAY_EXIT:
                self._on_exit()
            return 0
        if msg == WM_TRAYICON:
            if lparam == 0x0202:
                self._on_toggle()
            elif lparam == 0x0205:
                self._show_tray_menu(hwnd)
            return 0
        if msg == WM_CLOSE:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_tray_menu(self, hwnd: int) -> None:
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, ID_TRAY_TOGGLE, "Show / Hide")
        user32.AppendMenuW(menu, MF_STRING, ID_TRAY_EXIT, "Exit")
        point = POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(hwnd)
        user32.TrackPopupMenu(
            menu,
            TPM_LEFTALIGN | TPM_RIGHTBUTTON,
            point.x,
            point.y,
            0,
            hwnd,
            None,
        )
        user32.DestroyMenu(menu)


class CopastyApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.state = self._load_state()
        self._save_job: str | None = None
        self._settings_window: tk.Toplevel | None = None
        self._confirm_window: tk.Toplevel | None = None
        self._is_hidden = False
        self._shutting_down = False
        self.button_size = tk.StringVar(value=self._normalize_button_size(self.state["button_size"]))

        self.root.title(APP_TITLE)
        self.always_on_top = tk.BooleanVar(value=self.state["always_on_top"])
        self.compact_mode = tk.BooleanVar(value=self.state["compact_mode"])
        self.status_text = tk.StringVar(value="Ready")
        self.font_size = int(self.state["font_size"])
        self.toolbar_order = self._normalize_toolbar_order(self.state["toolbar_order"])
        self.hidden_buttons = self._normalize_hidden_buttons(self.state["hidden_buttons"])
        self._toolbar_buttons: dict[str, ttk.Button] = {}
        self._layout_listbox: tk.Listbox | None = None
        self._drag_start_x = 0
        self._drag_start_y = 0

        geometry = self.state["geometry"] or self._default_geometry()
        self.root.geometry(geometry)
        self.root.minsize(340, 220)
        self.root.attributes("-topmost", self.state["always_on_top"])
        self.root.configure(bg=COLORS["window_bg"])

        self._build_ui()
        self._apply_compact_mode()
        self._bind_events()

        self.tray_bridge = WindowsTrayBridge(
            on_toggle=lambda: self.root.after(0, self.toggle_visibility),
            on_exit=lambda: self.root.after(0, self.exit_application),
        )
        self.tray_bridge.start()
        self.status_text.set("Tray ready")

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Toolbar.TFrame", background=COLORS["panel_bg"])
        style.configure(
            "TButton",
            background=COLORS["button_bg"],
            foreground=COLORS["button_fg"],
            borderwidth=0,
            focusthickness=0,
            padding=(10, 6),
        )
        style.map(
            "TButton",
            background=[("active", COLORS["button_active"]), ("pressed", COLORS["button_active"])],
            foreground=[("active", COLORS["button_fg"]), ("pressed", COLORS["button_fg"])],
        )
        style.configure("ToolbarIcon.TButton", font=SMALL_ICON_FONT)
        style.map(
            "ToolbarIcon.TButton",
            background=[("active", COLORS["button_active"]), ("pressed", COLORS["button_active"])],
            foreground=[("active", COLORS["button_fg"]), ("pressed", COLORS["button_fg"])],
        )
        style.configure("Status.TLabel", background=COLORS["panel_bg"], foreground=COLORS["status_fg"])
        style.configure("Top.TCheckbutton", background=COLORS["panel_bg"], foreground=COLORS["button_fg"])
        style.map(
            "Top.TCheckbutton",
            background=[("active", COLORS["panel_bg"])],
            foreground=[("active", COLORS["button_fg"])],
        )

        self.outer = ttk.Frame(self.root, padding=(10, 10, 10, 0), style="Toolbar.TFrame")
        self.outer.pack(fill="both", expand=True)

        self.toolbar = ttk.Frame(self.outer, style="Toolbar.TFrame")
        self.toolbar.pack(fill="x", pady=(0, 8))

        self.toolbar_left = ttk.Frame(self.toolbar, style="Toolbar.TFrame")
        self.toolbar_left.pack(side="left", anchor="w")
        self.toolbar_right = ttk.Frame(self.toolbar, style="Toolbar.TFrame")
        self.toolbar_right.pack(side="right", anchor="e")

        self._build_toolbar_buttons()
        self.settings_button = ttk.Button(
            self.toolbar_right,
            text=SETTINGS_ICON,
            width=3,
            style="ToolbarIcon.TButton",
            command=self.open_settings,
        )
        self.settings_button.pack(side="right")

        ttk.Checkbutton(
            self.toolbar_right,
            text="Always on top",
            variable=self.always_on_top,
            command=self.toggle_on_top,
            style="Top.TCheckbutton",
        ).pack(side="right", padx=(0, 8))

        editor_frame = tk.Frame(
            self.outer,
            bg=COLORS["editor_bg"],
            bd=0,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        editor_frame.pack(fill="both", expand=True)

        self.text_area = tk.Text(
            editor_frame,
            wrap="word",
            undo=True,
            font=("Consolas", self.font_size),
            bg=COLORS["editor_bg"],
            fg=COLORS["editor_fg"],
            insertbackground=COLORS["editor_fg"],
            selectbackground="#3a3a3a",
            selectforeground=COLORS["editor_fg"],
            relief="flat",
            padx=0,
            pady=10,
            bd=0,
            highlightthickness=0,
        )
        self.text_area.pack(side="left", fill="both", expand=True)

        self.status = ttk.Label(self.outer, textvariable=self.status_text, style="Status.TLabel", anchor="w")
        self.status.pack(fill="x", pady=(8, 0), padx=0)

        self.status.bind("<ButtonPress-1>", self._start_drag)
        self.status.bind("<B1-Motion>", self._drag_window)

    def _build_toolbar_buttons(self) -> None:
        specs = {
            "copy": self.copy_to_clipboard,
            "paste": self.paste_clipboard,
            "undo": self.undo_text,
            "redo": self.redo_text,
            "clear": self.clear_text,
            "compact": self.toggle_compact_mode,
        }

        for child in self.toolbar_left.winfo_children():
            child.destroy()

        self._toolbar_buttons.clear()
        for key in self.toolbar_order:
            if key in self.hidden_buttons:
                continue
            meta = TOOLBAR_BUTTONS[key]
            if self.button_size.get() == "small":
                button = ttk.Button(
                    self.toolbar_left,
                    text=meta["symbol"],
                    width=3,
                    style="ToolbarIcon.TButton",
                    command=specs[key],
                )
                button.pack(side="left", padx=(0, 6), ipady=6)
            elif self.button_size.get() == "large":
                button = ttk.Button(self.toolbar_left, text=meta["label"], width=10, command=specs[key])
                button.pack(side="left", padx=(0, 8), ipady=4)
            else:
                button = ttk.Button(self.toolbar_left, text=meta["label"], command=specs[key])
                button.pack(side="left", padx=(0, 6))
            self._toolbar_buttons[key] = button

    def _bind_events(self) -> None:
        self.text_area.bind("<<Modified>>", self._on_text_changed)
        self.text_area.bind("<Control-MouseWheel>", self._on_ctrl_mousewheel)
        self.text_area.bind("<Control-a>", self._select_all_shortcut)
        self.text_area.bind("<Control-c>", self._copy_shortcut)
        self.text_area.bind("<Control-v>", self._paste_shortcut)
        self.text_area.bind("<Control-x>", self._cut_shortcut)
        self.text_area.bind("<Control-z>", self._undo_shortcut)
        self.text_area.bind("<Control-y>", self._redo_shortcut)
        self.root.bind("<Control-Shift-M>", self._toggle_compact_shortcut)
        self.root.bind("<Escape>", self._exit_compact_shortcut)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

    def paste_clipboard(self) -> None:
        try:
            clipboard_text = self.root.clipboard_get()
        except tk.TclError:
            self.status_text.set("Clipboard is empty")
            return

        self.text_area.focus_set()
        if self.text_area.get("1.0", "end-1c"):
            self.text_area.insert("insert", clipboard_text)
        else:
            self.text_area.insert("1.0", clipboard_text)
        self.text_area.see("insert")

        self.status_text.set("Pasted from clipboard")
        self._queue_save()

    def copy_to_clipboard(self) -> None:
        try:
            contents = self.text_area.get("sel.first", "sel.last")
        except tk.TclError:
            contents = self.text_area.get("1.0", "end-1c")
        if not contents:
            self.status_text.set("Nothing to copy")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(contents)
        self.root.update_idletasks()
        self.status_text.set("Copied to clipboard")

    def cut_to_clipboard(self) -> None:
        try:
            contents = self.text_area.get("sel.first", "sel.last")
            self.text_area.delete("sel.first", "sel.last")
        except tk.TclError:
            contents = self.text_area.get("1.0", "end-1c")
            self.text_area.delete("1.0", "end")

        self.root.clipboard_clear()
        self.root.clipboard_append(contents)
        self.status_text.set("Cut to clipboard")
        self._queue_save()

    def undo_text(self) -> None:
        try:
            self.text_area.edit_undo()
            self.status_text.set("Undo")
        except tk.TclError:
            self.status_text.set("Nothing to undo")

    def redo_text(self) -> None:
        try:
            self.text_area.edit_redo()
            self.status_text.set("Redo")
        except tk.TclError:
            self.status_text.set("Nothing to redo")

    def clear_text(self) -> None:
        if not self.text_area.get("1.0", "end-1c"):
            return
        if not self._ask_clear_confirmation():
            return
        self.text_area.delete("1.0", "end")
        self.status_text.set("Cleared")
        self._queue_save()

    def toggle_on_top(self) -> None:
        self.root.attributes("-topmost", self.always_on_top.get())
        self.status_text.set("Always on top enabled" if self.always_on_top.get() else "Always on top disabled")
        self._queue_save()

    def toggle_compact_mode(self) -> None:
        self.compact_mode.set(not self.compact_mode.get())
        self._apply_compact_mode()
        self.status_text.set("Compact mode enabled" if self.compact_mode.get() else "Compact mode disabled")
        self._queue_save()

    def open_settings(self) -> None:
        if self._is_hidden or not self.root.winfo_viewable():
            self.show_window()

        if self._settings_window and self._settings_window.winfo_exists():
            self._settings_window.deiconify()
            self._settings_window.lift()
            self._settings_window.focus_force()
            return

        window = tk.Toplevel(self.root)
        window.title("Settings")
        window.transient(self.root)
        window.resizable(False, False)
        window.configure(bg=COLORS["window_bg"])
        window.attributes("-topmost", True)
        self._settings_window = window
        self._position_popup_near_widget(window, self.settings_button, x_offset=-220, y_offset=8)

        frame = ttk.Frame(window, padding=12, style="Toolbar.TFrame")
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Edit layout", style="Status.TLabel", anchor="w").pack(fill="x")
        layout_row = ttk.Frame(frame, style="Toolbar.TFrame")
        layout_row.pack(fill="both", pady=(6, 0))

        listbox = tk.Listbox(
            layout_row,
            height=len(DEFAULT_TOOLBAR_ORDER),
            exportselection=False,
            bg=COLORS["editor_bg"],
            fg=COLORS["editor_fg"],
            selectbackground="#3a3a3a",
            selectforeground=COLORS["editor_fg"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            width=14,
        )
        listbox.pack(side="left")
        self._layout_listbox = listbox
        self._refresh_layout_listbox()

        layout_buttons = ttk.Frame(layout_row, style="Toolbar.TFrame")
        layout_buttons.pack(side="left", padx=(10, 0), fill="y")
        ttk.Button(layout_buttons, text="Move left", command=self._move_layout_left).pack(fill="x")
        ttk.Button(layout_buttons, text="Move right", command=self._move_layout_right).pack(fill="x", pady=(6, 0))
        ttk.Button(layout_buttons, text="Hide", command=self._toggle_hide_layout_item).pack(fill="x", pady=(6, 0))
        ttk.Button(layout_buttons, text="Reset", command=self._reset_layout).pack(fill="x", pady=(6, 0))

        ttk.Label(frame, text="Button size", style="Status.TLabel", anchor="w").pack(fill="x", pady=(10, 0))
        size_row = ttk.Frame(frame, style="Toolbar.TFrame")
        size_row.pack(fill="x", pady=(6, 0))
        for value, label in (("small", "Small"), ("medium", "Medium"), ("large", "Large")):
            ttk.Radiobutton(
                size_row,
                text=label,
                value=value,
                variable=self.button_size,
                command=self._toggle_button_size,
            ).pack(side="left", padx=(0, 10))

        buttons = ttk.Frame(frame, style="Toolbar.TFrame")
        buttons.pack(fill="x", pady=(12, 0))

        ttk.Button(buttons, text="Close", command=window.destroy).pack(side="left")
        ttk.Button(buttons, text="Hide to tray", command=self.hide_to_tray).pack(side="right")

    def _toggle_button_size(self) -> None:
        self._build_toolbar_buttons()
        self.status_text.set(f"Button size: {self.button_size.get()}")
        self._queue_save()

    def hide_to_tray(self) -> None:
        if self._shutting_down:
            return
        if self._settings_window and self._settings_window.winfo_exists():
            self._settings_window.destroy()
        if self._confirm_window and self._confirm_window.winfo_exists():
            self._confirm_window.destroy()
        self._save_state()
        self.root.withdraw()
        self._is_hidden = True

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.attributes("-topmost", self.always_on_top.get())
        self.root.lift()
        self.root.focus_force()
        self._is_hidden = False

    def toggle_visibility(self) -> None:
        if self._is_hidden or not self.root.winfo_viewable():
            self.show_window()
        else:
            self.hide_to_tray()

    def exit_application(self) -> None:
        self._shutting_down = True
        self._save_state()
        self.tray_bridge.stop()
        self.root.destroy()

    def _on_text_changed(self, _event: tk.Event) -> None:
        if self.text_area.edit_modified():
            self.text_area.edit_modified(False)
            self.status_text.set("Editing...")
            self._queue_save()

    def _select_all_shortcut(self, _event: tk.Event) -> str:
        if self.text_area.get("1.0", "end-1c"):
            self.text_area.focus_set()
            self.text_area.tag_add("sel", "1.0", "end-1c")
            self.text_area.mark_set("insert", "1.0")
            self.text_area.see("insert")
        return "break"

    def _on_ctrl_mousewheel(self, event: tk.Event) -> str:
        step = 1 if event.delta > 0 else -1
        new_size = max(8, min(40, self.font_size + step))
        if new_size == self.font_size:
            return "break"
        self.font_size = new_size
        self.text_area.configure(font=("Consolas", self.font_size))
        self.status_text.set(f"Zoom {self.font_size}pt")
        self._queue_save()
        return "break"

    def _copy_shortcut(self, _event: tk.Event) -> str:
        self.copy_to_clipboard()
        return "break"

    def _paste_shortcut(self, _event: tk.Event) -> str:
        self.paste_clipboard()
        return "break"

    def _cut_shortcut(self, _event: tk.Event) -> str:
        self.cut_to_clipboard()
        return "break"

    def _undo_shortcut(self, _event: tk.Event) -> str:
        self.undo_text()
        return "break"

    def _redo_shortcut(self, _event: tk.Event) -> str:
        self.redo_text()
        return "break"

    def _toggle_compact_shortcut(self, _event: tk.Event) -> str:
        self.toggle_compact_mode()
        return "break"

    def _exit_compact_shortcut(self, _event: tk.Event) -> str:
        if self.compact_mode.get():
            self.toggle_compact_mode()
            return "break"
        return ""

    def _apply_compact_mode(self) -> None:
        is_compact = self.compact_mode.get()
        self.root.overrideredirect(is_compact)
        self.outer.configure(padding=(6, 6, 6, 0) if is_compact else (10, 10, 10, 0))
        self.toolbar.pack_configure(pady=(0, 4) if is_compact else (0, 8))
        self.status.pack_configure(pady=(4, 0) if is_compact else (8, 0))
        self.root.attributes("-topmost", self.always_on_top.get())

    def _start_drag(self, event: tk.Event) -> None:
        if not self.compact_mode.get():
            return
        self._drag_start_x = event.x_root - self.root.winfo_x()
        self._drag_start_y = event.y_root - self.root.winfo_y()

    def _drag_window(self, event: tk.Event) -> None:
        if not self.compact_mode.get():
            return
        x = event.x_root - self._drag_start_x
        y = event.y_root - self._drag_start_y
        self.root.geometry(f"+{x}+{y}")

    def _refresh_layout_listbox(self, selected_index: int | None = None) -> None:
        if not self._layout_listbox or not self._layout_listbox.winfo_exists():
            return
        self._layout_listbox.delete(0, "end")
        for key in self.toolbar_order:
            label = TOOLBAR_BUTTONS[key]["label"]
            if key in self.hidden_buttons:
                label = f"{label} (hidden)"
            self._layout_listbox.insert("end", label)
        if selected_index is None and self.toolbar_order:
            selected_index = 0
        if selected_index is not None and self.toolbar_order:
            selected_index = max(0, min(selected_index, len(self.toolbar_order) - 1))
            self._layout_listbox.selection_set(selected_index)
            self._layout_listbox.activate(selected_index)

    def _selected_layout_index(self) -> int | None:
        if not self._layout_listbox or not self._layout_listbox.winfo_exists():
            return None
        selection = self._layout_listbox.curselection()
        if not selection:
            return None
        return int(selection[0])

    def _move_layout_left(self) -> None:
        index = self._selected_layout_index()
        if index is None or index == 0:
            return
        self.toolbar_order[index - 1], self.toolbar_order[index] = self.toolbar_order[index], self.toolbar_order[index - 1]
        self._build_toolbar_buttons()
        self._refresh_layout_listbox(index - 1)
        self.status_text.set("Moved toolbar item left")
        self._queue_save()

    def _move_layout_right(self) -> None:
        index = self._selected_layout_index()
        if index is None or index >= len(self.toolbar_order) - 1:
            return
        self.toolbar_order[index + 1], self.toolbar_order[index] = self.toolbar_order[index], self.toolbar_order[index + 1]
        self._build_toolbar_buttons()
        self._refresh_layout_listbox(index + 1)
        self.status_text.set("Moved toolbar item right")
        self._queue_save()

    def _reset_layout(self) -> None:
        self.toolbar_order = list(DEFAULT_TOOLBAR_ORDER)
        self.hidden_buttons = []
        self._build_toolbar_buttons()
        self._refresh_layout_listbox(0)
        self.status_text.set("Toolbar layout reset")
        self._queue_save()

    def _toggle_hide_layout_item(self) -> None:
        index = self._selected_layout_index()
        if index is None:
            return
        key = self.toolbar_order[index]
        if key in self.hidden_buttons:
            self.hidden_buttons.remove(key)
            self.status_text.set(f"Showed {TOOLBAR_BUTTONS[key]['label']}")
        else:
            self.hidden_buttons.append(key)
            self.status_text.set(f"Hid {TOOLBAR_BUTTONS[key]['label']}")
        self._build_toolbar_buttons()
        self._refresh_layout_listbox(index)
        self._queue_save()

    def _queue_save(self) -> None:
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(250, self._save_state)

    def _position_popup_near_widget(
        self,
        window: tk.Toplevel,
        widget: tk.Widget,
        *,
        x_offset: int = 0,
        y_offset: int = 0,
    ) -> None:
        self.root.update_idletasks()
        window.update_idletasks()
        x = widget.winfo_rootx() + x_offset
        y = widget.winfo_rooty() + widget.winfo_height() + y_offset
        x = max(0, x)
        y = max(0, y)
        window.geometry(f"+{x}+{y}")

    def _ask_clear_confirmation(self) -> bool:
        if self._confirm_window and self._confirm_window.winfo_exists():
            self._confirm_window.destroy()

        confirmed = tk.BooleanVar(value=False)
        window = tk.Toplevel(self.root)
        window.title("Confirm Clear")
        window.transient(self.root)
        window.resizable(False, False)
        window.configure(bg=COLORS["window_bg"])
        window.attributes("-topmost", True)
        self._confirm_window = window

        frame = ttk.Frame(window, padding=12, style="Toolbar.TFrame")
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Clear the current text?", style="Status.TLabel", anchor="w").pack(fill="x")

        actions = ttk.Frame(frame, style="Toolbar.TFrame")
        actions.pack(fill="x", pady=(12, 0))

        def confirm() -> None:
            confirmed.set(True)
            window.destroy()

        ttk.Button(actions, text="Clear", command=confirm).pack(side="left")
        ttk.Button(actions, text="Cancel", command=window.destroy).pack(side="left", padx=(6, 0))

        clear_button = self._toolbar_buttons.get("clear", self.root)
        self._position_popup_near_widget(window, clear_button, y_offset=8)
        window.grab_set()
        window.focus_force()
        window.wait_window()
        self._confirm_window = None
        return confirmed.get()

    def _default_geometry(self) -> str:
        font = tkfont.Font(family="Consolas", size=self.font_size)
        width = font.measure("0" * DEFAULT_WINDOW_COLUMNS) + 64
        return f"{width}x320+40+40"

    def _save_state(self) -> None:
        self._save_job = None
        state = {
            "always_on_top": self.always_on_top.get(),
            "geometry": self.root.geometry(),
            "font_size": self.font_size,
            "compact_mode": self.compact_mode.get(),
            "button_size": self.button_size.get(),
            "hidden_buttons": self.hidden_buttons,
            "toolbar_order": self.toolbar_order,
        }
        STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def _load_state(self) -> dict[str, object]:
        if not STATE_PATH.exists():
            return dict(DEFAULT_STATE)
        try:
            loaded = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return dict(DEFAULT_STATE)
        state = dict(DEFAULT_STATE)
        state.update({key: loaded.get(key, value) for key, value in DEFAULT_STATE.items()})
        return state

    def _normalize_toolbar_order(self, order: object) -> list[str]:
        if not isinstance(order, list):
            return list(DEFAULT_TOOLBAR_ORDER)
        normalized = [key for key in order if key in DEFAULT_TOOLBAR_ORDER]
        for key in DEFAULT_TOOLBAR_ORDER:
            if key not in normalized:
                normalized.append(key)
        return normalized

    def _normalize_button_size(self, value: object) -> str:
        if isinstance(value, str) and value in BUTTON_SIZE_OPTIONS:
            return value
        return "medium"

    def _normalize_hidden_buttons(self, value: object) -> list[str]:
        if not isinstance(value, list):
            return []
        return [key for key in value if key in DEFAULT_TOOLBAR_ORDER]


def main() -> None:
    root = tk.Tk()
    CopastyApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
