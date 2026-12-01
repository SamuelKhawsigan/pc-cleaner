# PC Cleaner

PC Cleaner is a Windows 10/11 desktop app for reviewing disk usage and choosing what to remove. Scan a drive once, then work through temporary files, games, and personal files. Every file in Drive Review starts on **Keep**.

## Run on Windows

From PowerShell with Git and uv installed, run the following commands. The project requires Python 3.11 or newer.

```powershell
git clone https://github.com/SamuelKhawsigan/pc-cleaner.git
cd pc-cleaner
uv venv --python 3.12
uv pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pccleaner.ui.main
```

If you already have the project and its dependencies installed, run the last command from the project folder.

## Find personal files

Open **My Files** to scan a folder with optional filters for minimum size, file age, extension and name. Enter extensions as a comma-separated list such as `.pdf, .zip`. Results can be sorted by clicking any table heading; sorting by Size is numeric.

## Review a drive

Open **Dashboard → Review a drive**, choose the drive, and click **Scan whole drive**. Use **Next category** to advance or the category menu to revisit earlier choices.

Quick Clean shows the current scan path, files processed, elapsed time and a cancel control. Since the scanner cannot know the total number of safe files before traversing the folders, its progress bar uses an indeterminate state while scanning.

| Review stage | What you can do |
| --- | --- |
| Temporary files and caches | Check individual files or select the whole temporary-file batch. |
| Games | Review loose game files individually. Recognized Steam, Epic, GOG and Xbox installation folders appear as single entries. Use **Open installed apps** or the launcher to uninstall a title. |
| Documents and other files | Check individual files using their name, size and containing folder. |

**Recycle checked files** opens a confirmation for the current category. Expand the details to inspect the paths before confirming. Files moved to the Windows Recycle Bin still occupy disk space until you empty it.

The **Report** page keeps a local action history. Recycled files can be restored from the Windows Recycle Bin using **Open Recycle Bin**; permanent deletions cannot be restored by PC Cleaner.

Drive Review skips protected locations, inaccessible entries, links and cloud placeholders. It rechecks each selected file before recycling it. **Quick Clean** is a separate workflow that permanently deletes approved cache files after confirmation.

## Keep folders safe

Open **Settings → Always keep these folders → Add folder** to exclude a folder from Drive Review and cleanup scans. Exclusions are saved locally and can be removed at any time. Add folders containing personal projects, game saves or other data you never want included in cleanup.

## Command line

```powershell
.\.venv\Scripts\python.exe -m pccleaner.cli scan --system --json
.\.venv\Scripts\python.exe -m pccleaner.cli scan --files "$env:USERPROFILE\Downloads" --min-size 100MB --older-than 180
.\.venv\Scripts\python.exe -m pccleaner.cli clean --categories temp --dry-run
```

Use `--dry-run` alone to preview a cleanup. The `--yes` flag enables permanent deletion. Action logs are stored in `%APPDATA%\PCCleaner\logs`.

## Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
```
