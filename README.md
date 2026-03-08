# Copasty

Small Windows desktop scratchpad for copying and pasting text while keeping the window pinned above everything else.

## Features

- Multiline text area for temporary notes or copied snippets
- `Paste`, `Copy`, and `Clear` actions
- `Always on top` toggle so it stays visible on the desktop
- Auto-saves text, window size, and pin state into `copasty_state.json`

## Run

```powershell
python app.py
```

If `python` points to a different install on your machine, `py app.py` also works.

## Optional Windows shortcut

Create a shortcut in the repo folder that targets:

```powershell
run_copasty.bat
```

Then pin that shortcut wherever you want in Windows.
