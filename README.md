# PC Cleaner

Phase 1 is a safety-first cleanup engine and CLI for Windows 10/11. It is dry-run by default, uses an allow-list for automatic cleaners, and sends user-selected files to the Recycle Bin.

## Run

```powershell
py -m pip install -e ".[test]"
py -m pccleaner.cli scan --system --json
py -m pccleaner.cli scan --files "$env:USERPROFILE\Downloads" --min-size 100MB --older-than 180
py -m pccleaner.cli clean --categories temp,thumbs --dry-run
py -m pccleaner.cli clean --categories temp,thumbs --yes
```

Launch the desktop GUI with:

```powershell
py -m pccleaner.ui.main
```

No network or telemetry is used.

