# Ghostie ♡ — Little Ghost, Big Memory.

A small Windows companion for keeping a local copy of Discord notification previews. Ghostie has no Discord login, token, server bot, client hooks or network client. It reads Windows notifications with the access Windows grants to the current app.

![Strawberry Milk dashboard in demo mode](docs/dashboard.png)
![Message detail in demo mode](docs/detail.png)

## Open Ghostie

For the compact source widget, run `.\.venv\Scripts\pythonw.exe .\main.py` in the project directory. Keep this folder and its virtual environment in place for sign-in. The installed EXE retains its previous interface until rebuilt.

Drag the header to move the 300 × 340 widget. Ghostie remembers its position and pin setting. The frameless Windows tool window stays out of the taskbar and Alt+Tab. It starts behind regular windows unless pinned. When Show Desktop (Win+D) covers the widget, Ghostie moves back above the desktop without taking focus. A widget hidden in the tray stays hidden.

On a machine where the development package is registered, use **Start → Ghostie**. Leave the registered `dist\GhostieApp` folder in place. If Ghostie is already in the tray, opening it from Start brings it back.

1. If Windows asks, review the notification permission. Windows grants access to notifications across apps. Ghostie checks the source before reading text, then processes only matching Discord notifications. You can decline and use demo mode.
2. Open the gear and set **Display name** to your name as shown in Discord notification previews. The default is Karu. Add comma-separated **Extra names** for other handles or nicknames. Save. Choose a specific edition if you have multiple Discord clients.
3. Allow desktop notifications in Discord, in Windows **System → Notifications**, and for the relevant server and channel. Confirm a new notification actually appears in Windows while Ghostie is awake. Desktop Discord may suppress alerts when a conversation is open.
4. Check **Settings → Notifications** for access and listener state. **Events** means event subscription succeeded, with a fallback check every five seconds. **Polling** means Windows allows enumeration and Ghostie checks about every 1.5 seconds. In either case a notification must still be available when the snapshot is taken.
5. For an end-to-end check, have a friend mention one of your configured names in a channel you normally get desktop notifications from. Check the saved card, then dismiss the Windows notification. The local card should remain. A message can arrive without a Windows notification.

**Try it privately** with **Try demo mode** on the empty dashboard or at the bottom of Settings. It stops the current live session and loads fictional pings in memory. **+ Ping** simulates a capture, including the optional chime. Demo has separate preferences, disabled startup controls and a visible banner. Sample records reset when leaving demo. **Exit demo** loads live settings and follows the saved monitoring preference. You can also start a demo directly from PowerShell.

```powershell
.\dist\Ghostie.exe --demo
```

## What the cards mean

| Setting | What is saved |
| --- | --- |
| Direct only | A visible @name matching your display name or an extra name. |
| Likely mentions | Direct matches, English phrases like “mentioned you”, and optionally @here or @everyone. This is the default. |
| All Discord | Every nonempty text toast from the chosen Discord source. This can include DMs, ordinary posts and non-message alerts. Other alerts are labeled **Possible**. |

**Likely** means a visible cue matched. A quoted name, group tag or text in a title can be misleading. **Possible** means there was no matching cue. **Captured** means the preview was stored. Windows cannot establish whether the underlying message was ever edited or deleted. Ghostie cannot retrieve anything deleted before capture, open Discord history or expand truncated previews. Some Discord notifications omit names, @tags, channels, server names or message text.

The source filter accepts exact display names and known Windows application IDs for Discord, Discord PTB and Discord Canary. Browser notifications, alternative clients and other sources are excluded. The detector recognizes layouts such as `Mika (#lounge, Cloud Club)` or `Mika in #lounge (Cloud Club)`. Unrecognized headers are kept as titles without assigning guessed metadata. A title-only notification uses that visible text as the card content. Animal portraits are decorative placeholders. The creation time is Windows' notification timestamp, displayed in local time.

## Everyday controls

- Select the envelope for all pings, tulip for today, bow for unread or heart for favorites. Search within the filter and scroll for older pings. Counts cover the whole history.
- Opening a ping marks it read. Scroll the message, toggle read status, favorite, copy or delete the local record. Back restores the search, filter and scroll position.
- **Pause** ends the listener session. **Resume** begins a fresh one. Ghostie skips alerts that predate the session, including alerts from time spent paused, in demo, logged out or with Ghostie closed. Changing detection settings starts a new session when active.
- **Show system tray icon** is optional. Use **Quit Ghostie** in Settings or **Ctrl+Q** to exit.
- **Ctrl+F** focuses search. **Ctrl+,** opens Settings. **Esc** clears search or goes back without saving. The settings **Save** button persists theme, display, capture, startup and retention preferences. The back arrow discards edits. Export and clear buttons act immediately after their own prompts.
- **Start monitoring when Ghostie opens** controls the next launch. **Launch on Windows startup** is separate and off by default. The registered package uses the declared Windows startup task. Source and standalone builds use a per-user Run entry pointing to this copy. Windows can disable launch independently under Apps → Startup.
- Choose Strawberry Milk, Lavender Dream, Matcha Cloud or Midnight Ghost. Animations, sound, always-on-top and tray behavior are independent. A sleeping or hidden window uses fewer animation updates.

## Local data and privacy

SQLite records and JSON preferences are stored in plain text under your Windows account. No app-specific encryption or password is provided. Keep your account and files private. Avoid cloud-synced folders if you want data to remain on the machine. Windows clipboard history or sync settings may apply when you choose **Copy**.

| How you launch | Data location |
| --- | --- |
| Start menu package | `%LOCALAPPDATA%\Packages\<Ghostie package family>\LocalState\data` |
| Standalone `dist\Ghostie.exe` | `%LOCALAPPDATA%\Ghostie\data` |
| Source | `data` beside `main.py`, or the package data above when linked through `data/package-family.txt` |

When sharing package history, back up the data before uninstalling the package. Windows may remove its local files.

Each launch type has its own history. Ghostie creates `mentions.db` and `settings.json` on first live launch, plus `demo-settings.json` when needed. User records, settings and exports are excluded from source control and build inputs. The two event identifiers used for deduplication are Windows notification ID and creation time. Only new matched notifications are inserted. Dismissing the original never deletes a local record.

**Retention** defaults to Forever. Choosing 7, 30, 90 or 365 days removes older captures, including favorites, on save, startup and the first maintenance check after local midnight. Shortening the period requires confirmation. **Clear all pings** removes the current mode's records after confirmation. It leaves settings, Windows alerts and exported files alone.

**Export CSV** and **Export JSON** save all local records to the path you choose, regardless of the current filter. The initial folder is Documents for registered apps or `exports` under the source or standalone home. UTC times use ISO 8601. CSV includes a UTF-8 BOM and prefixes cells starting with spreadsheet formula characters, including @, with an apostrophe. JSON preserves the original strings. Export to a private folder outside package storage before uninstalling.

## Install from source

Use Windows 10 build 17763 or later or Windows 11 for the supplied development package. The listener API itself dates to [Windows 10 build 14393](https://learn.microsoft.com/en-us/uwp/api/windows.ui.notifications.management.usernotificationlistener). This build was exercised on Windows 11 x64 with CPython 3.12.10, Tk 8.6 and SQLite 3.49.1. Use standard 64-bit CPython 3.11–3.14 with Tcl/Tk, pip and venv. Other Python versions require matching native wheels. No administrator privileges are needed to run Ghostie.

Run in the project directory in PowerShell. Using the environment's interpreter directly avoids any need to change script execution policy.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe main.py --demo
```

The [pinned dependencies](requirements.txt) include CustomTkinter 5.2.2, darkdetect 0.8.0, Pillow 12.2.0, pystray 0.19.5, six 1.17.0, PyInstaller 6.20.0 and Python/WinRT 3.2.1. SQLite, Tk, JSON, CSV and winsound come with standard Windows Python. [Python/WinRT's management module](https://pypi.org/project/winrt-Windows.UI.Notifications.Management/3.2.1/) supplies the listener projection. The original artwork and chime are already included. Run `.\.venv\Scripts\python.exe art.py` to regenerate them. The wordmark uses [Nunito](https://github.com/google/fonts/tree/main/ofl/nunito), distributed with its [SIL Open Font License](assets/fonts/OFL.txt).

For a read-only source probe and a source launch, run

```powershell
.\.venv\Scripts\python.exe notification_listener.py
.\.venv\Scripts\python.exe main.py
```

The probe checks access and, if allowed, tests enumeration without reading text or saving data. It never prompts. The UI requests access on the Tk thread if needed. A standalone process can have different access from the registered package. Microsoft documents a [manifest capability and user authorization](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/app-notifications/notification-listener). Use the registered application for that path.

## Build Ghostie.exe

Quit Ghostie through the tray before replacing its files. Run

```powershell
.\build.bat
```

The batch file checks dependencies, runs the standard tests, builds an unsigned windowed PyInstaller executable at `dist\Ghostie.exe`, and stages a development layout in `dist\GhostieApp`. The executable includes images, fonts, sound, native WinRT projections and Tk resources. It runs without Python installed. Running the EXE by itself does not apply the package capability.

If this machine is already configured for local development, register the layout for the current user and launch **Ghostie** from Start.

```powershell
Add-AppxPackage -Register .\dist\GhostieApp\AppxManifest.xml -ErrorAction Stop
Get-AppxPackage -Name Ghostie.LittleGhost | Select-Object Version, Status, InstallLocation
```

The [packaging guide](packaging/README.md) covers Developer Mode prerequisites, updates, safe removal and a signed MSIX distribution build. Registration is a development workflow. The project never changes Windows policy, installs a certificate, or signs on the user's behalf.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:GHOSTIE_UI_TESTS = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:\GHOSTIE_UI_TESTS
```

The first pass exercises storage, recognition, permissions, event and polling paths, startup logic and preferences. The second includes Tk interactions with temporary data, mocked notification and startup APIs, all four themes and widget cleanup. These tests do not log real notifications or change startup.

For an optional native integration check after package registration, install the test-only XML binding and run

```powershell
.\.venv\Scripts\python.exe -m pip install winrt-Windows.Data.Xml.Dom==3.2.1
$family = (Get-AppxPackage -Name Ghostie.LittleGhost).PackageFamilyName
.\.venv\Scripts\python.exe tests\windows_toast.py $family
```

This emits one silent, short-lived Ghostie toast and checks the title, body and timestamp using an authorized Python listener. It never impersonates Discord or saves a record. If unpackaged Python lacks notification access, use the Start menu app and the manual Discord check above.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Access denied, canceled or unavailable | Open Windows Settings → Privacy & security → Notifications on Windows 11, or Privacy → Notifications on Windows 10. Check notification access and Ghostie's permission. Use **Retry** or **Check access**. A prior denial can require a manual change. Managed policy may prevent access. |
| Monitoring is active but nothing arrives | Confirm that a new Discord alert is in Windows Notification Center. Check Windows notifications, Do not disturb, Discord desktop alerts, server mutes, the selected Discord edition and your name as rendered. Try All Discord briefly if you are comfortable saving every Discord preview. |
| Missed or partial messages | The source may suppress, redact, group, truncate, replace or remove previews before enumeration. A rapidly dismissed alert may never be available. There is no backfill or recovery from Discord. |
| App disappeared | Look in the tray overflow area or open the same copy from Start. Use Ctrl+Q for a full exit. |
| Different records after relaunch | Check which launch type you used and whether the Demo banner is visible. Each data location is separate. |
| Windows startup stays off | Enable the app in Windows Apps → Startup if allowed. A different source or standalone copy can own the same Run entry. Disable it from that copy first. |
| Storage or export failed | Check free disk space and write access, close files held open by another app, and retry. Preserve a copy of the data folder before attempting repairs. Invalid preferences start paused until you save replacements. |
| Rebuild cannot replace Ghostie.exe | Quit the tray copy. Check the installed location and follow the versioned update procedure in the packaging guide. |

## Code map

- `main.py` coordinates Tk, monitoring sessions, demo samples, exports and tray events. `instance.py` brings an already running companion forward.
- `notification_listener.py` handles WinRT access and background monitoring. `mention_detector.py` filters application metadata and classifies visible text. `database.py` owns SQLite and exports.
- `dashboard.py`, `mascot.py`, `settings.py`, `themes.py` and `utils.py` render the interface. `tray_manager.py` and `startup.py` integrate with Windows.
- `config.py` resolves data and asset paths. `art.py` generates the art and sound. `packaging/` contains the manifest and staging script. `tests/` holds automated and optional native checks.
