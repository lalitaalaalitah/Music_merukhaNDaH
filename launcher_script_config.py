"""
Configuration settings for the latex project launcher script.
Defines paths, environment variables, and constants.
"""
__author__ = "lalitaalaalitah"
__developer__ = "lalitaalaalitah"
__website__ = "www.lalitaalaalitah.com"
__license__ = "MIT"

import os
import platform
from datetime import datetime as dt

VERSION = 38
#
NOW_TIME = dt.now().strftime("%Y%m%d_%H%M%S")
# Define constants
USER_DIR_PATH = os.path.expanduser("~")
DEVICE_NAME = platform.node()

# Preferred IDE/editor command (defaults to antigravity-ide with fallback to code)
DEFAULT_IDE = os.environ.get("OCR_TO_TEX_IDE", "antigravity-ide")

# Load environment variables
ENVIRON_DICT = os.environ
GITHUB_ROOT_DIR = ENVIRON_DICT.get("GITHUB_ROOT_DIR", "")
OLD_GITHUB_DIR_PATH = ENVIRON_DICT.get("OLD_GITHUB_ROOT_DIR", "")
USER_DATA_DIR_PATH = ENVIRON_DICT.get("USER_DATA_DIR", "")
ARCHIVE_DIR_PATH = ENVIRON_DICT.get("ARCHIVE_DIR_PATH", "")
SORTED_BOOKS_DIR = ENVIRON_DICT.get("SORTEDBOOK_DIR", "")
OLD_SORTED_BOOKS_DIR = ENVIRON_DICT.get("OLD_SORTEDBOOK_DIR", "")
OLDER_SORTED_BOOKS_DIR = ENVIRON_DICT.get("OLDER_SORTEDBOOK_DIR", "")

# Define paths
GIT_REPOSITORY_ROOT_FOR_OCR_TO_TEX_REPO = os.path.join(
    GITHUB_ROOT_DIR, "02_Sanskrit_Dev/00_LaTeX/19_OCR_to_independen_TeX_Project"
)

# Define gitwatch script path
GITWATCH_FILE_PATH = os.path.join(
    GITHUB_ROOT_DIR, "14_DevelopmentEnvs/02_VersioningSoftwares/00_gitwatch/gitwatch.sh"
)

# Define other constants
WORKSPACE_FILE_NAME_RAW = (
    "MacBook_workspace.code-workspace"
    if "MacBook" in DEVICE_NAME or "lalitaalaalitah-mbp.local" in DEVICE_NAME
    else "_workspace.code-workspace"
)

#
DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT = "files_for_launcher_py"
TEX_FILE_CONTAINER_PATH = (
    f"./{DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT}/tex_files_for_launcher.txt"
)
PDF_FILE_CONTAINER_PATH = (
    f"./{DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT}/pdf_files_for_launcher.txt"
)
PICKLE_FILE_PATH = (
    f"./{DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT}/root_dir_git_dir_dict_pickle"
)

def _resolve_templates_dir() -> str:
    """Dynamically resolves templates directory across local project bundle, python package, Nix store, and dev fallback."""
    # Tier 1: Local project files_for_launcher_py bundle
    local_dir = os.path.abspath(DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT)
    if os.path.exists(os.path.join(local_dir, "01_content_for_workspace_json.json")):
        return local_dir

    # Tier 2: Python package resources (importlib.resources)
    try:
        from importlib import resources
        pkg_dir = str(resources.files("ocr_to_tex.data.templates"))
        if os.path.exists(os.path.join(pkg_dir, "01_content_for_workspace_json.json")):
            return pkg_dir
    except Exception:
        pass

    # Tier 3: Nix Store / installed CLI binary resolution
    try:
        import shutil
        cli_bin = shutil.which("ocr_to_tex")
        if cli_bin:
            real_bin = os.path.realpath(cli_bin)
            prefix = os.path.dirname(os.path.dirname(real_bin))
            lib_dir = os.path.join(prefix, "lib")
            if os.path.exists(lib_dir):
                for root, dirs, files in os.walk(lib_dir):
                    if "01_content_for_workspace_json.json" in files:
                        return root
    except Exception:
        pass

    # Tier 4: Fallback to GitHub repo directory if present
    dev_dir = os.path.join(
        GIT_REPOSITORY_ROOT_FOR_OCR_TO_TEX_REPO,
        "ocr_to_tex_pkg/src/ocr_to_tex/data/templates"
    )
    return dev_dir

TEMPLATES_DIR = _resolve_templates_dir()
WORKSPACE_CONTENT_JSON_PATH = os.path.join(TEMPLATES_DIR, "01_content_for_workspace_json.json")

# Define clean aux script path
# CLEAN_AUX_SCRIPT_PATH = "/Users/lalitaalaalitah/MyScripts/clean_aux_for_this_project" # now handled by ocr_to_tex -ca

# =========================================================#
# PDF LAUNCHER SCRIPT.
#
# Define pdf viewer main script path
SCRIPT_PATH = os.path.join(
    GITHUB_ROOT_DIR,
    "06_PDF/00_PdfViewer_MadeWithPython/00_MainScript",
    "v33_pdfviewer_madewithpython_20250101.py",
)
CUSTOM_PDF_VIEWER = "/Applications/PDFViewerLL.app"
SHEBANG_FOR_PDF_VIEWER_SCRIPT = (
    # "#!/Users/lalitaalaalitah/.pyenv/versions/pdfviewer/bin/python"
    "#!/usr/bin/env -S uv run --script"
)

# example : /Volumes/14TB_EXOS_28102020/Github/05_OCR/01_OCR_to_independen_TeX_Project/02_tex_template/01_pdf_launcher_template/pdf_viewer_script_template.py
TEMPLATE_FOR_PDF_VIEWER_SCRIPT = os.path.join(
    TEMPLATES_DIR,
    "01_pdf_launcher_template",
    "pdf_viewer_script_template.py",
)

# Define backup directory
BACKUP_DIR = f"./{DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT}/backup/{NOW_TIME}"

# we create this file for tracking if the process is running.
PROCESS_RUNNING_FILE = ".process_running"

# Template for launcher plist.
TEMPLATE_PLIST = """
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.lalitaalaalitah.PROJECTNAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>open</string>
        <string>LAUNCH_AGENT_COMMAND_FILE</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>9</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
</dict>
</plist>
"""
