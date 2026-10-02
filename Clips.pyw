"""Clips - clipboard history for Windows. Double-click to run; add --tray to start quietly."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from clips.app import main
except ImportError as e:
    import ctypes
    ctypes.windll.user32.MessageBoxW(
        None, f"Clips needs PySide6.\n\nInstall it with:\n    pip install PySide6-Essentials\n\n({e})", "Clips", 0x10)
    sys.exit(1)

sys.exit(main())
