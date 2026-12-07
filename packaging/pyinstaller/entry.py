"""PyInstaller entry point: the same CLI/GUI dispatcher as the `local-transcriptor` command."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from localtranscriptor.__main__ import main

    sys.exit(main())
