# Copasty

Copasty is a small Windows desktop scratchpad for temporary text, clipboard work, and always-on-top notes.

## Features

- Multiline text area with undo, redo, cut, copy, paste, and clear actions
- Always-on-top mode for a pinned desktop scratchpad
- Compact mode for a smaller floating window
- Windows tray integration with show, hide, and exit controls
- Toolbar layout settings to reorder buttons, hide buttons, and switch button sizes
- Auto-saves text, window size, pin state, compact mode, and toolbar settings into `copasty_state.json`

## Privacy

- Copasty persists your scratchpad contents locally in `copasty_state.json`
- `copasty_state.json` is ignored by Git and should not be committed
- Do not use the app for secrets you do not want stored on disk

## Run

```powershell
python app.py
```

If `python` points to a different install on your machine, `py app.py` also works.

## Windows launcher

You can start the app with the bundled batch file:

```powershell
run_copasty.bat
```

Create a shortcut to `run_copasty.bat` if you want to pin Copasty in Windows.
