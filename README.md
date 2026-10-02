# Clips

Clipboard history for Windows. Everything you copy — text, links, colors, screenshots, files — searchable and one keystroke away, and pasted straight back into the app you were using. Everything stays on your PC.

<p align="center">
  <img src="docs/popup-dark.png" width="360" alt="Clips, dark theme">
  <img src="docs/popup-light.png" width="360" alt="Clips, light theme">
</p>

## How it works

1. Copy things as usual. Clips quietly keeps them.
2. Press **Alt+Shift+V** in any app. The popup opens at your mouse.
3. Type to search, then click a clip or press **Enter**. It's pasted into the app you came from.

## Features

- **Everything you copy:** text, links, colors (shown as swatches), images and screenshots (with thumbnails), and files copied in Explorer. Each clip shows which app it came from.
- **No duplicates:** copying something again moves it back to the top.
- **Fast search and filters:** All, Pinned, Text, Links, Images, Files. Search matches text, names and source app.
- **Paste your way:** Enter pastes with formatting, Shift+Enter as plain text (or the other way round, your choice). Ctrl+1–9 pastes the top nine instantly.
- **Pinned snippets:** pin a clip (Ctrl+P) to keep it forever. Name it and it becomes a snippet, like an address, an email reply or a SQL query. You can also edit a clip's text.
- **Private by design:**
  - Copies that password managers (KeePass, 1Password, Bitwarden…) mark as private are never recorded.
  - You can list apps to ignore and pause saving with one click.
  - Unpinned history expires after 30 days or 1,000 clips (adjustable).
- **Safe pasting:** the paste keystroke is only sent if the original app really has focus again, so nothing lands in the wrong window.
- **Looks at home:** Match Windows, Dark, Light, Midnight, Nord and Paper themes, six accent colors, and a tray icon. Can start with Windows.

<p align="center">
  <img src="docs/settings.png" width="380" alt="Settings">
</p>

## Install

Requires Windows 10/11 and [Python 3.10+](https://www.python.org/downloads/).

```powershell
git clone https://github.com/rizwanalimondal/clips.git
cd clips
pip install -r requirements.txt
```

Double-click `Clips.pyw`. It lives in the system tray; turn on **Settings → Start with Windows** so your history is always there.

## Shortcuts

| Keys | Action |
|---|---|
| `Alt+Shift+V` (anywhere) | Open / close Clips (changeable in Settings) |
| Type | Search |
| `↑` `↓` `PgUp` `PgDn` | Move through clips |
| `Enter` / `Shift+Enter` | Paste / paste the other way (plain vs formatted) |
| `Ctrl+1`–`9` | Paste that clip |
| `Tab` / `Shift+Tab` | Next / previous filter |
| `Ctrl+P` | Pin / unpin |
| `F2` | Name a clip |
| `Shift+Del` | Delete a clip |
| `Esc` | Close |

Right-click a clip for more: copy without pasting, edit, open link, show file in folder.

## Your data

History (SQLite) and images live in `%APPDATA%\Clips`. Nothing is sent anywhere. Errors, if any, go to `error.log` in the same folder.

## Project layout

```
Clips.pyw        entry point
clips/
  app.py         tray, global hotkey, pasting, toast, theme, single instance
  monitor.py     watches the clipboard and turns copies into clips
  store.py       SQLite history, search, filters, pruning
  popup.py       the popup: search, filters, list, keyboard
  settings.py    settings window
  theme.py       themes, accents, stylesheet, app icon
  widgets.py     custom-painted controls
  win32.py       clipboard privacy flags, focus, synthetic paste, hotkeys
```

## License

[MIT](LICENSE)
