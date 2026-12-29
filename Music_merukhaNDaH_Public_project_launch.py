#!/usr/bin/env -S uv run --script
"""
Script to create project-specific launchers, tmux sessions, and Antigravity IDE workspaces.
Automates compilation with latexmk and sets up automatic git commit pipelines.
"""
__author__ = "lalitaalaalitah"
__developer__ = "lalitaalaalitah"
__website__ = "www.lalitaalaalitah.com"
__license__ = "MIT"

# %%
import argparse
import csv
import hashlib
import importlib
import json
import os
import pathlib
import pickle
import plistlib
import re
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from datetime import datetime as dt

VERSION = 38

LAUNCHER_FILE = f"v{VERSION}_latex_project_launcher_config"

# Create a unique session name based on current file name
SESSION_NAME = pathlib.Path(__file__).stem

try:
    import launcher_script_config as config
except ImportError:
    # import importlib.import_module(LAUNCHER_FILE) as config
    config = importlib.import_module(LAUNCHER_FILE)

xetex_to_lualatex_converter_script = os.path.join(
    config.GITHUB_ROOT_DIR,
    "02_Sanskrit_Dev/00_LaTeX/15_xetex_to_lualatex/move_from_xetex_to_lualatex_macros.py",
)


def resolve_ide_command(explicit_ide=None):
    """
    Resolves the IDE executable command.
    Checks: explicit argument -> OCR_TO_TEX_IDE -> config.DEFAULT_IDE -> auto-detection (antigravity-ide -> code -> open).
    """
    if explicit_ide and str(explicit_ide).strip():
        return str(explicit_ide).strip()

    env_ide = os.environ.get("OCR_TO_TEX_IDE", "").strip()
    if env_ide:
        return env_ide

    cfg_ide = getattr(config, "DEFAULT_IDE", None)
    if cfg_ide and str(cfg_ide).strip():
        candidate = str(cfg_ide).strip()
        if shutil.which(candidate):
            return candidate
        if "antigravity" in candidate:
            app_bin = "/Applications/Antigravity IDE.app/Contents/Resources/app/bin/antigravity-ide"
            if os.path.exists(app_bin):
                return f"'{app_bin}'"
        if "code" in candidate:
            code_bin = "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
            if os.path.exists(code_bin):
                return f"'{code_bin}'"
        return candidate

    # Default auto-detection: antigravity-ide first, then code, then open
    if shutil.which("antigravity-ide"):
        return "antigravity-ide"
    app_bin = "/Applications/Antigravity IDE.app/Contents/Resources/app/bin/antigravity-ide"
    if os.path.exists(app_bin):
        return f"'{app_bin}'"
    if shutil.which("code"):
        return "code"
    code_bin = "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
    if os.path.exists(code_bin):
        return f"'{code_bin}'"
    return "open"


# %%
def handle_arguments():
    """
    Handles the command-line arguments for project launching and background tasks.
    Returns a dictionary of the parsed arguments.
    """
    parser = argparse.ArgumentParser(description="Launch LaTeX project workspace and compilation pipeline.")

    parser.add_argument(
        "-e",
        "--EssentialTeXOnly",
        action="store_true",
        default=False,
        help="True or false: Do you want to launch only essential TeX files to avoid clutter?",
    )

    parser.add_argument(
        "--ide",
        type=str,
        default=None,
        help="Preferred IDE/editor executable (e.g. 'antigravity-ide', 'code'). Overrides DEFAULT_IDE in launcher_script_config.py.",
    )

    parser.add_argument(
        "-c",
        "--confirm",
        action="store_true",
        help="Confirm creation of launch agent",
    )

    parser.add_argument(
        "-t",
        "--time",
        type=str,
        default="9:00",
        help="Time of day to run the launch agent (HH:MM)",
    )

    parser.add_argument(
        "--no-thematic-watch",
        action="store_true",
        default=False,
        help="Disable automatic on-save विषयसूची index regeneration watcher.",
    )

    parser.add_argument(
        "--thematic-debounce",
        type=float,
        default=2.0,
        help="Seconds to wait after a .tex save before regenerating विषयसूची (default: 2.0).",
    )

    args = parser.parse_args()
    args = vars(args)

    hour, minute = arg_helper_for_launcher_time(args)
    args["hour"] = hour
    args["minute"] = minute

    return args


def arg_helper_for_launcher_time(args):
    time_str = args["time"]

    try:
        hour, minute = map(int, time_str.split(":"))
    except ValueError:
        print("Invalid time format. Please use HH:MM.")
        exit(1)

    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        print(
            "Invalid time. Hours must be between 0 and 23, minutes must be between 0 and 59."
        )
        exit(1)
    return hour, minute


# %%
def create_a_dir_if_needed(root: str, dir_name: str) -> str:
    """Creates a directory if it is not present.

    Args:
        root (str): Path to the root directory where you want to create this new subdirectory.
        dir_name (str): Subdirectory name to be created.

    Returns:
        str: Full path of the created subdirectory.
    """
    subdir_to_create_path: str = os.path.join(root, dir_name)

    # Check if the subdirectory does not exist
    if not os.path.isdir(subdir_to_create_path):
        try:
            os.makedirs(subdir_to_create_path)
        except Exception as e:
            print(f"Error creating directory {subdir_to_create_path}: {e}")
            return ""

    return subdir_to_create_path


# %%
def create_path_to_save_mainTeXFilePaths(
    project_dir_path: str, subdir_name: str
) -> str:
    """
    Creates a directory to save a list of TeX and PDF files.
    Returns the name of the LaTeX project directory.

    Args:
        project_dir_path (str): Path to the project directory.
        subdir_name (str): Name of the subdirectory to be created.

    Returns:
        str: Path to the created subdirectory.
    """
    subdir_path: str = create_a_dir_if_needed(project_dir_path, subdir_name)
    return subdir_path


# %%
def return_project_dir_name(project_dir_path: str) -> str:
    """
    Returns the name of the LaTeX project directory.

    Args:
        project_dir_path (str): Path to the project directory.

    Returns:
        str: Name of the LaTeX project directory.
    """
    # Get the name of the LaTeX project directory
    folder_name = os.path.basename(os.path.normpath(project_dir_path))
    print(f"{folder_name} is the name of this folder.")

    return folder_name


# %%
def create_workspace_file_in_dest_dir(
    project_dir_name,
    workspace_file_name_raw,
    project_dir_path,
    old_github_dir_path,
    github_root_dir,
    ide_cmd=None,
):
    """
    Creates a workspace file in the destination directory using the provided parameters.
    Launches the workspace file if it does not already exist.

    Args:
        project_dir_name (str): Name of the project directory.
        workspace_file_name_raw (str): Raw name of the workspace file.
        project_dir_path (str): Path to the project directory.
        # git_repository_root_for_ocr_to_tex_repo (str): Root path of the OCR to TeX repository.
        old_github_dir_path (str): Old GitHub directory path.
        github_root_dir (str): GitHub root directory path.
        ide_cmd (str, optional): Resolved IDE executable command.
    """
    workspace_file_name = project_dir_name + workspace_file_name_raw
    workspace_path = os.path.join(project_dir_path, workspace_file_name)

    # Read the source workspace JSON file
    workspace_content_json_path = config.WORKSPACE_CONTENT_JSON_PATH

    with open(workspace_content_json_path, "r") as json_file:
        data_to_enter_for_workspace_file = json.load(json_file)

    # Update the paths in the JSON data
    for item_json in data_to_enter_for_workspace_file.get("folders", []):
        if item_json.get("path") == ".":
            item_json["path"] = project_dir_path
        elif item_json["path"].startswith(old_github_dir_path):
            item_json["path"] = item_json["path"].replace(
                old_github_dir_path, github_root_dir
            )

    # Create the workspace file
    with open(workspace_path, "w") as workspace_file:
        json.dump(data_to_enter_for_workspace_file, workspace_file)

    if ide_cmd is None:
        ide_cmd = resolve_ide_command()

    print(f"Workspace path is: {workspace_path}")
    # os.system(f"open {workspace_path}")
    run_command_in_tmux(f"{ide_cmd} '{workspace_path}'; exit", "workspace_file")


# %%
def get_old_MainTeXFilePaths_in_a_list():
    """
    Retrieves a sorted list of main.tex file paths from a specified text file.
    Returns an empty list if the file does not exist.

    Returns:
        list: Sorted list of main.tex file paths.
    """
    tex_file_container_path = config.TEX_FILE_CONTAINER_PATH

    if os.path.isfile(tex_file_container_path):
        with open(tex_file_container_path, "r") as file:
            list_of_tex_files_raw = [line.strip() for line in file.readlines()]
    else:
        list_of_tex_files_raw = []

    list_of_tex_files_raw.sort()

    return list_of_tex_files_raw


# %%
def all_old_MainTeXPaths_donot_exist(list_of_tex_files_raw, list_of_tex_files):
    """
    Checks if each TeX file in the provided list exists.
    Appends existing file paths to the list_of_tex_files
    and returns True if any path does not exist.

    Args:
        list_of_tex_files_raw (list): List of raw TeX file paths.
        list_of_tex_files (list): List to append existing TeX file paths.

    Returns:
        bool: True if any path does not exist, False otherwise.
    """
    non_existent_path = False

    for tex_file_path in list_of_tex_files_raw:
        if os.path.isfile(tex_file_path):
            list_of_tex_files.append(tex_file_path)
        else:
            non_existent_path = True

    return non_existent_path


# %%
def backup_old_file_containing_MainTexPaths(now_time):
    """
    Backs up the current file containing old MainTeX file paths
    to a designated backup directory.
    The backup directory is created if it does not exist.

    Args:
        now_time (str): Current timestamp for backup naming.
    """
    backup_dir = config.BACKUP_DIR

    if not os.path.isdir(backup_dir):
        os.makedirs(backup_dir)

    # Backup the old file to the designated directory
    old_file_path = config.TEX_FILE_CONTAINER_PATH
    backup_file_path = os.path.join(
        backup_dir, f"tex_files_for_launcher_backedup_{now_time}.txt"
    )

    os.rename(old_file_path, backup_file_path)


# %%
def check_all_old_MainTeXPaths_n_backup_if_files_missing(
    list_of_tex_files_raw, now_time
):
    """
    Checks if the existing MainTeX file paths are valid.
    Backs up the file if any paths are missing
    and returns a sorted list of existing file paths.

    Args:
        list_of_tex_files_raw (list): List of raw TeX file paths.
        now_time (str): Current timestamp for backup naming.

    Returns:
        list: Sorted list of existing TeX file paths.
    """
    list_of_tex_files = []
    non_existent_path = False

    if list_of_tex_files_raw:
        non_existent_path = all_old_MainTeXPaths_donot_exist(
            list_of_tex_files_raw, list_of_tex_files
        )

        if non_existent_path:
            backup_old_file_containing_MainTexPaths(now_time)

    list_of_tex_files.sort()

    return list_of_tex_files


# %%
def create_a_new_list_of_MainTeXFilePaths_n_save(list_of_tex_files):
    """
    Creates a new list of main TeX file paths and saves it to a specified file.

    Args:
        list_of_tex_files (list): List of TeX file paths.

    Returns:
        list: Updated list of TeX file paths.
    """
    list_of_tex_files.sort()
    # Now find main tex file and add to the list if not already present.
    for each_file_1 in os.listdir("."):
        if each_file_1.endswith("_book.tex") and not each_file_1.endswith(
            "_Cover_book.tex"
        ):
            if each_file_1 not in list_of_tex_files:
                list_of_tex_files.append(each_file_1)
    #
    # write each _book.tex path to the file now.
    with open(config.TEX_FILE_CONTAINER_PATH, "w") as tffl:
        all_lines_separated_with_break = "\n".join(list_of_tex_files)
        tffl.write(all_lines_separated_with_break)
    #
    return list_of_tex_files


# %%
def _normalize_user_path(raw_path: str) -> str:
    """Strip surrounding whitespace and matching quotes from a pasted file/directory path."""
    cleaned = raw_path.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
        cleaned = cleaned[1:-1].strip()
    if cleaned and not os.path.exists(cleaned):
        unescaped = cleaned.replace("\\ ", " ")
        if os.path.exists(unescaped):
            return unescaped
    return cleaned


def load_old_pdf_list():
    """
    Loads a list of PDF file paths from a specified text file.
    Returns a boolean indicating if the PDF files are recorded and the list of PDF paths.

    Returns:
        tuple: A boolean indicating if the PDF files are recorded and the list of PDF paths.
    """
    list_of_pdf_paths = []
    pdf_files_recorded = False

    # Check if the file containing PDF paths exists
    if os.path.isfile(config.PDF_FILE_CONTAINER_PATH):
        pdf_files_recorded = True
        with open(config.PDF_FILE_CONTAINER_PATH, "r", encoding="utf-8") as file:
            list_of_pdf_paths = [_normalize_user_path(line) for line in file.readlines() if line.strip()]

    list_of_pdf_paths.sort()

    return pdf_files_recorded, list_of_pdf_paths


# %%
def restore_pdf_with_rsync(paths):
    OLD_ROOTS = ("/Volumes/20TB_WD_US_20230206/", "/Volumes/20TB_WD_US_20230206_r/")
    SERVER_USER_IP = "root@192.168.1.122"
    SERVER_ROOT = "/mnt/user/data/"
    NEW_DISK_ROOT = "/Volumes/Cablet_WD_2TB_20251206/"

    print(f"Starting restoration of {len(paths)} files...\n")
    restored_paths = []

    for original_path in paths:
        matched_old_root = next((r for r in OLD_ROOTS if original_path.startswith(r)), None)
        if matched_old_root:
            rel_path = os.path.relpath(original_path, matched_old_root)
        elif original_path.startswith(NEW_DISK_ROOT):
            rel_path = os.path.relpath(original_path, NEW_DISK_ROOT)
        else:
            print(f"Skipping: Path does not match OLD_ROOT or NEW_DISK_ROOT: {original_path}")
            continue

        rel_path = rel_path.rstrip("/")
        remote_src = f"{SERVER_USER_IP}:{os.path.join(SERVER_ROOT, rel_path)}"
        local_dest = os.path.join(NEW_DISK_ROOT, rel_path)
        local_dest_dir = os.path.dirname(local_dest)

        if os.path.exists(local_dest):
            print(f"Already exists locally, skipping rsync: {local_dest}")
            restored_paths.append(local_dest)
            continue

        os.makedirs(local_dest_dir, exist_ok=True)
        # Sync into parent directory (with trailing slash) so directories do not gain extra depth
        rsync_command = ["rsync", "-avzP", remote_src, local_dest_dir.rstrip("/") + "/"]
        print(f"Syncing: {rel_path}")

        try:
            subprocess.run(rsync_command, check=True)
            if os.path.exists(local_dest):
                restored_paths.append(local_dest)
        except subprocess.CalledProcessError as e:
            print(f"FAILED to sync: {rel_path}")
            print(f"Error: {e}")

    print("\nProcess Complete.")
    return restored_paths


# %%
def check_for_missing_pdf_and_correct_it(
    list_of_pdf_paths,
    old_github_dir_path,
    github_root_dir,
    older_sorted_books_dir,
    old_sorted_books_dir,
    sorted_books_dir,
):
    """
    Checks for missing PDF paths in the provided list and prompts the user for corrections.
    Returns a sorted list of corrected PDF paths.

    Args:
        list_of_pdf_paths (list): List of PDF file paths.
        old_github_dir_path (str): Old GitHub directory path.
        github_root_dir (str): GitHub root directory path.
        older_sorted_books_dir (str): Older sorted books directory path.
        old_sorted_books_dir (str): Old sorted books directory path.
        sorted_books_dir (str): Sorted books directory path.

    Returns:
        list: Sorted list of corrected PDF paths.
    """
    new_list_of_pdf = []
    print(f"Number of PDF paths: {len(list_of_pdf_paths)}")

    # Remove blank entries from the list
    list_of_pdf_paths = [item for item in list_of_pdf_paths if item.strip()]

    for each_path in list_of_pdf_paths:
        if not os.path.isfile(each_path) and not os.path.isdir(each_path):
            # Attempt to correct the path if it is not found
            if old_github_dir_path and each_path.startswith(old_github_dir_path):
                new_pdf_path = each_path.replace(old_github_dir_path, github_root_dir)
            elif old_sorted_books_dir and each_path.startswith(old_sorted_books_dir):
                new_pdf_path = each_path.replace(old_sorted_books_dir, sorted_books_dir)
            elif older_sorted_books_dir and each_path.startswith(older_sorted_books_dir):
                new_pdf_path = each_path.replace(
                    older_sorted_books_dir, sorted_books_dir
                )
            elif each_path.startswith("/Volumes/10TB-092018-BackUp/Edited/"):
                new_pdf_path = each_path.replace("/Volumes/10TB-092018-BackUp/Edited/", sorted_books_dir + "/")
            elif each_path.startswith("/Volumes/10TB-092018-BackUp/"):
                new_pdf_path = each_path.replace("/Volumes/10TB-092018-BackUp/", sorted_books_dir + "/")
            elif each_path.startswith("/Volumes/10TB/"):
                new_pdf_path = each_path.replace("/Volumes/10TB/", sorted_books_dir + "/")
            else:
                new_pdf_path = each_path

            # If still missing, check if sanitized version of the path exists under sorted_books_dir
            if not os.path.isfile(new_pdf_path) and not os.path.isdir(new_pdf_path) and sorted_books_dir:
                try:
                    import urllib.parse
                    def _san_part(s):
                        if "%" in s:
                            s = urllib.parse.unquote(s)
                        s = re.sub(r"[^\w\s.\-ऀ-ॿ]+", "-", s)
                        s = re.sub(r"[\s]+", "-", s)
                        s = re.sub(r"[-_]*_[-_]*", "_", s)
                        s = re.sub(r"-+", "-", s)
                        s = re.sub(r"_+", "_", s)
                        s = re.sub(r"[-_]+\.", ".", s)
                        s = re.sub(r"\.[-_]+", ".", s)
                        s = re.sub(r"\.+", ".", s)
                        return s.strip("-_")

                    rel = new_pdf_path.replace(sorted_books_dir, "").lstrip("/")
                    parts = [_san_part(p) for p in rel.split("/") if p]
                    if parts:
                        book_file = parts[-1]
                        book_dir = book_file[:-4] if book_file.endswith(".pdf") else book_file
                        cand1 = os.path.join(sorted_books_dir, *parts[:-1], book_dir, book_file)
                        cand2 = os.path.join(sorted_books_dir, *parts)

                        orig_dir = os.path.dirname(new_pdf_path)
                        orig_filename = os.path.basename(new_pdf_path)
                        cand3 = os.path.join(orig_dir, _san_part(orig_filename))

                        for cand in (cand1, cand2, cand3):
                            if os.path.exists(cand):
                                new_pdf_path = cand
                                print(f"✓ Found sanitized PDF path: {new_pdf_path}")
                                break
                except Exception as ex:
                    print(f"DEBUG: Error checking sanitized PDF candidate: {ex}")

            # If still missing, try to recover using the inlined helper logic
            if not os.path.isfile(new_pdf_path) and not os.path.isdir(new_pdf_path):
                print(f"Attempting to restore missing path using rsync helper: {new_pdf_path}")
                restored = restore_pdf_with_rsync([new_pdf_path])
                if not restored and new_pdf_path != each_path:
                    # Fallback to attempt restoring the original path if different
                    restored = restore_pdf_with_rsync([each_path])

                if restored and os.path.exists(restored[0]):
                    new_pdf_path = restored[0]
                    print(f"Successfully restored to: {new_pdf_path}")

            if not os.path.isfile(new_pdf_path) and not os.path.isdir(new_pdf_path):
                # Ask for new path if the original path is not valid
                user_provided_path = _normalize_user_path(
                    input(
                        f"This path is not present: {each_path}\nPlease enter the new path for the same PDF:\n"
                    )
                )
                if user_provided_path:
                    new_pdf_path = user_provided_path

            # Retain the old path if no new path is provided
            new_list_of_pdf.append(new_pdf_path if new_pdf_path else each_path)
        else:
            # If the PDF or directory path exists, keep it
            new_list_of_pdf.append(each_path)

    new_list_of_pdf.sort()
    return new_list_of_pdf


# %%
def save_new_pdf_path_list(new_list_of_pdf_paths):
    """
    Saves a sorted list of new PDF paths to a specified text file for future use.

    Args:
        new_list_of_pdf_paths (list): List of new PDF paths.
    """
    new_list_of_pdf_paths.sort()

    # Write the list of new PDF paths to the file
    with open(config.PDF_FILE_CONTAINER_PATH, "w", encoding="utf-8") as file:
        for index, each_new_pdf_path in enumerate(new_list_of_pdf_paths):
            # Write the path to the file with a line break
            # before each path, except for the first one
            if index == 0:
                file.write(each_new_pdf_path)
            else:
                file.write("\n" + each_new_pdf_path)


# %%
def create_pdf_list_from_scratch_n_save():
    """
    Prompts the user to input paths of PDF files related to the project
    and saves them to a specified text file for future use.

    Returns:
        tuple: A boolean indicating if the PDF files are recorded and the list of PDF paths.
    """
    # Create a list to store PDF paths
    list_of_pdf_paths = []

    # Continuously prompt the user for PDF paths until a blank entry is provided
    while True:
        input_pdf_name = _normalize_user_path(
            input(
                "Enter the path of a PDF file related to the project here.\nPress Enter only to stop this.\n"
            )
        )

        # Exit the loop if no new path was provided
        if input_pdf_name == "":
            break

        # Add the provided PDF path to the list
        list_of_pdf_paths.append(input_pdf_name)

    # Sort the list of PDF paths
    list_of_pdf_paths.sort()

    # Write the list of PDF paths to the file for future usage
    with open(config.PDF_FILE_CONTAINER_PATH, "w", encoding="utf-8") as file:
        for each_line in list_of_pdf_paths:
            file.write(each_line + "\n")

    # Return True to indicate that PDF files are now recorded
    return True, list_of_pdf_paths


# %%
def create_list_of_pdf_n_log_n_cmd_CreatedByLaTeX(
    list_of_tex_files, user_dir_path: str, project_dir_path: str
):
    """
    Generates a list of PDF paths, log file paths, and LaTeX command files for each .tex file provided.

    Args:
        list_of_tex_files (list): A list of main .tex files to process.
        user_dir_path (str): Path to the user directory.
        project_dir_path (str): Path to the project directory.

    Returns:
        tuple: A tuple containing:
            - List of PDF paths created by LaTeX.
            - List of corresponding log file paths.
            - List of command file names created for latexmk.
            - Dictionary mapping each .tex file to its PDF path, log path, and command file.
    """
    dict_MainTexFileName_listOfLists = {}
    list_of_pdf_paths_created_by_latex = []
    list_of_log_paths = []
    cmd_file_list = []
    cmd_temp_dir = tempfile.mkdtemp(prefix="ocr_to_tex_cmd_")

    # Iterate through each TeX file to create corresponding output paths and commands
    for idx, each_tex in enumerate(list_of_tex_files):
        outdir_ = os.path.join(user_dir_path, "FolderForTex")
        dir_for_tex_root, root_tex_file = project_dir_path, each_tex

        pdf_file_name = f"{os.path.splitext(root_tex_file)[0]}.pdf"
        log_file_name = f"{os.path.splitext(root_tex_file)[0]}.log"

        outdir_for_individual_project = os.path.join(outdir_, pdf_file_name[:-4], "")
        os.makedirs(outdir_for_individual_project, exist_ok=True)

        # If the directory exists, clean aux files specific to the project
        if os.path.isdir(outdir_for_individual_project):
            # os.system(f"{config.CLEAN_AUX_SCRIPT_PATH} {outdir_for_individual_project}")
            os.system(f"ocr_to_tex -ca {outdir_for_individual_project}")

        pdf_file_path = os.path.join(outdir_for_individual_project, pdf_file_name)
        log_file_path = os.path.join(outdir_for_individual_project, log_file_name)

        # Create the latexmk command
        cmd = (
            f"cd {dir_for_tex_root} && "
            f'latexmk -pvc -outdir="{outdir_for_individual_project}" '
            f"-lualatex -silent -synctex=1 -interaction=nonstopmode "
            f"{root_tex_file} && cp {pdf_file_path} {os.path.join(dir_for_tex_root, pdf_file_name)}; exit"
        )

        # Append the paths and commands to their respective lists
        list_of_pdf_paths_created_by_latex.append(pdf_file_path)
        list_of_log_paths.append(log_file_path)

        # Create command file in OS temp dir and auto-delete it on exit
        cmd_file_name = os.path.join(cmd_temp_dir, f"tempfile_{idx}.command")
        cmd_file_list.append(cmd_file_name)

        cleanup_trap = (
            f"trap 'rm -f {shlex.quote(cmd_file_name)}; "
            f"rmdir {shlex.quote(cmd_temp_dir)} 2>/dev/null || true' EXIT INT TERM\n"
        )
        with open(cmd_file_name, "w") as tfc:
            tfc.write(cleanup_trap + cmd)

        # Make the command file executable
        make_file_executable(cmd_file_name)

        # Map the .tex file to its respective paths and command
        dict_MainTexFileName_listOfLists[each_tex] = [
            pdf_file_path,
            log_file_path,
            cmd_file_name,
        ]

    return (
        list_of_pdf_paths_created_by_latex,
        list_of_log_paths,
        cmd_file_list,
        dict_MainTexFileName_listOfLists,
    )


# %%
def get_list_of_launchable_MainTexNames(launchOnlyEssentialTeX_bool, list_of_tex_files):
    """
    Filters the list of .tex files to return only those that are launchable based on specified criteria.

    Args:
        launchOnlyEssentialTeX_bool (bool): Flag indicating whether to filter for essential .tex files.
        list_of_tex_files (list): A list of .tex files to evaluate.

    Returns:
        list: A filtered list of launchable .tex file names.
    """
    # Sort the list of TeX files
    list_of_tex_files.sort()
    launch_cmd_for_these_MainTeX_Files = []

    # Determine which TeX files to launch based on the boolean flag
    if launchOnlyEssentialTeX_bool:
        # Filter out non-essential TeX files
        for each_mainTeX in list_of_tex_files:
            if not each_mainTeX.endswith(
                ("_Endnote_book.tex", "_Clean_book.tex", "_Cover_book.tex")
            ):
                launch_cmd_for_these_MainTeX_Files.append(each_mainTeX)
    else:
        # Include all TeX files if essential filtering is not required
        launch_cmd_for_these_MainTeX_Files = list_of_tex_files

    return launch_cmd_for_these_MainTeX_Files


# %%
def get_list_of_log_n_pdf_for_launchable_MainTeXFiles(
    launch_cmd_for_these_MainTeX_Files, dict_MainTexFileName_listOfLists
):
    """
    Retrieves lists of PDF, log, and command file paths for launchable MainTeX files.

    Args:
        launch_cmd_for_these_MainTeX_Files (list): List of MainTeX file names to be launched.
        dict_MainTexFileName_listOfLists (dict): Dictionary mapping MainTeX file names to their corresponding PDF, log, and command paths.

    Returns:
        tuple: Three lists containing the PDF paths, log paths, and command paths for the launchable MainTeX files.
    """
    # Initialize lists to store PDF, log, and command file paths
    list_of_launchable_pdfCreatedByMainTex = []
    list_of_launchable_log_CreatedByMainTex = []
    list_of_launchable_cmdPath_CreatedForMainTex = []

    # Iterate through each launchable MainTeX file and retrieve paths
    for each_launchable_MainTex in launch_cmd_for_these_MainTeX_Files:
        pdf_file_path = dict_MainTexFileName_listOfLists[each_launchable_MainTex][0]
        log_file_path = dict_MainTexFileName_listOfLists[each_launchable_MainTex][1]
        cmd_file_path = dict_MainTexFileName_listOfLists[each_launchable_MainTex][2]

        # Append paths to respective lists
        list_of_launchable_pdfCreatedByMainTex.append(pdf_file_path)
        list_of_launchable_log_CreatedByMainTex.append(log_file_path)
        list_of_launchable_cmdPath_CreatedForMainTex.append(cmd_file_path)

    return (
        list_of_launchable_pdfCreatedByMainTex,
        list_of_launchable_log_CreatedByMainTex,
        list_of_launchable_cmdPath_CreatedForMainTex,
    )


def create_or_attach_tmux_session() -> bool:
    """
    Creates a new tmux session or attaches to an existing one.

    Args:
        SESSION_NAME (str): Name of the tmux session to create or attach to.

    Returns:
        bool: True if session was created/attached successfully, False otherwise.
    """
    try:
        # Check if session exists
        check_session = subprocess.run(
            ["tmux", "has-session", "-t", SESSION_NAME], capture_output=True, text=True
        )

        if check_session.returncode != 0:
            # Create new session if it doesn't exist
            subprocess.run(
                ["tmux", "new-session", "-d", "-s", SESSION_NAME, "-n", "main"],
                check=True,
            )
            print(f"Created new tmux session: {SESSION_NAME}")
        else:
            print(f"Using existing tmux session: {SESSION_NAME}")

        return True
    except subprocess.CalledProcessError as e:
        print(f"Error managing tmux session: {e}")
        return False


def run_command_in_tmux(
    command: str, window_name: str | None, session_name: str = SESSION_NAME
) -> bool:
    """
    Executes a command in a tmux session window.

    Args:
        command (str): Command to execute
        window_name (str, optional): Name for the tmux window. If None, uses an auto-generated name
        session_name (str): Name of the tmux session to use. Defaults to SESSION_NAME

    Returns:
        bool: True if command was executed successfully, False otherwise
    """
    try:
        # Create or attach to session if it doesn't exist
        if not create_or_attach_tmux_session():
            return False

        # Generate window name if not provided
        if window_name is None:
            window_name = f"cmd_{int(time.time())}"

        # Clean window name - remove special characters
        window_name = re.sub(r"[^a-zA-Z0-9_-]", "_", window_name)

        # Check if window exists
        check_window = subprocess.run(
            ["tmux", "list-windows", "-t", session_name, "-F", "#{window_name}"],
            capture_output=True,
            text=True,
        )

        window_exists = window_name in check_window.stdout.split("\n")

        if not window_exists:
            try:
                # Create new window
                subprocess.run(
                    ["tmux", "new-window", "-t", session_name, "-n", window_name],
                    check=True,
                )

                # Set remain-on-exit to off (close when command finishes)
                subprocess.run(
                    [
                        "tmux",
                        "set-window-option",
                        "-t",
                        f"{session_name}:{window_name}",
                        "remain-on-exit",
                        "off",
                    ],
                    check=True,
                )

            except subprocess.CalledProcessError as e:
                print(f"Error creating tmux window: {e}")
                print(f"using existing window: {window_name}")
                window_name = "main"
                # return False

        # Send command to window
        subprocess.run(
            [
                "tmux",
                "send-keys",
                "-t",
                f"{session_name}:{window_name}",
                command,
                "C-m",
            ],
            check=True,
        )

        print(f"Command executed in tmux window '{window_name}': {command}")

        # if command was executed successfully, return True
        return True

    except subprocess.CalledProcessError as e:
        print(f"Error executing command in tmux: {e}")
        print(f"Falling back to direct execution: {command}")
        try:
            subprocess.run(shlex.split(command), check=True)
            return True
        except subprocess.CalledProcessError as e:
            print(f"Error executing fallback command: {e}")
            return False


def detach_tmux_session(session_name: str = SESSION_NAME) -> bool:
    """
    Detaches from the specified tmux session.

    Args:
        session_name (str): Name of the tmux session to detach from

    Returns:
        bool: True if successfully detached, False otherwise
    """
    try:
        # Check if we're attached to the session
        check_attached = subprocess.run(
            ["tmux", "list-clients", "-t", session_name], capture_output=True, text=True
        )

        if check_attached.returncode == 0 and check_attached.stdout.strip():
            # Detach from session if we're attached
            subprocess.run(["tmux", "detach-client", "-s", session_name], check=True)
            print(f"Detached from tmux session: {session_name}")
            return True

        return True  # Return True if we weren't attached (no need to detach)

    except subprocess.CalledProcessError as e:
        print(f"Error detaching from tmux session: {e}")
        return False


def launch_cmd_for_launchable_MainTexFiles(
    list_of_launchable_cmdPath_CreatedForMainTex,
):
    """
    Launches command files in a tmux session for the provided list of launchable MainTeX files.

    Args:
        list_of_launchable_cmdPath_CreatedForMainTex (list): List of command file paths to be executed.
    """
    # Sort the list of command paths
    list_of_launchable_cmdPath_CreatedForMainTex.sort()

    # Create or attach to tmux session
    if not create_or_attach_tmux_session():
        print("Failed to create tmux session. Exiting now....")
        exit()

    # Execute each command file in a new tmux window
    for idx, cmd_path in enumerate(list_of_launchable_cmdPath_CreatedForMainTex):
        window_name = f"latex_{idx}"
        command_to_run = f"sh {shlex.quote(cmd_path)}; exit"  # Ensure the window closes after command execution

        try:
            # Check if a window with the target name already exists
            check_window = subprocess.run(
                ["tmux", "list-windows", "-t", SESSION_NAME, "-F", "#{window_name}"],
                capture_output=True,
                text=True,
            )
            window_exists = window_name in check_window.stdout.split("\n")

            if not window_exists:
                # Create a new window if it doesn't exist
                subprocess.run(
                    ["tmux", "new-window", "-t", SESSION_NAME, "-n", window_name],
                    check=True,
                )

            # Send the command to the target window
            subprocess.run(
                [
                    "tmux",
                    "send-keys",
                    "-t",
                    f"{SESSION_NAME}:{window_name}",
                    command_to_run,
                    "C-m",
                ],
                check=True,
            )
            print(f"Command executed in tmux window '{window_name}': {command_to_run}")

        except subprocess.CalledProcessError as e:
            print(f"Error launching command in tmux for window '{window_name}': {e}")
            if e.stderr:
                print(f"Stderr: {e.stderr.strip()}")
            print(f"Falling back to regular launch for: {cmd_path}")
            os.system(f"open {shlex.quote(cmd_path)}")

    # After launching all commands, detach from the session
    try:
        subprocess.run(["tmux", "detach-client", "-s", SESSION_NAME], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Error detaching from tmux session: {e}")


# %%
def launch_file_or_dir_related_to_this_project(
    new_list_of_pdf_paths, timeToWait=0, launcher_fileName_prefix="", ide_cmd=None
):
    """
    Launches PDF, log, text, and directory files related to the project.

    Args:
        new_list_of_pdf_paths (list): List of file or directory paths to launch.
        timeToWait (int, optional): Time to wait between opening files. Default is 0.
        launcher_fileName_prefix (str, optional): Prefix for the launcher file name for custom PDF viewer.
        ide_cmd (str, optional): Resolved IDE executable command.
    """
    if ide_cmd is None:
        ide_cmd = resolve_ide_command()

    # Sort the list of PDF paths
    new_list_of_pdf_paths.sort()

    # Launch all files in the list
    for each_pdf in new_list_of_pdf_paths:
        # file_x, file_ext = os.path.splitext(each_pdf)
        file_ext = os.path.splitext(each_pdf)[1]

        if os.path.isfile(each_pdf):
            # Handle different file types
            if file_ext in [".log", ".txt", ".tex"]:
                run_command_in_tmux(
                    f"{ide_cmd} '{each_pdf}'; exit", f"agy_{os.path.basename(each_pdf)}"
                )
            elif file_ext == ".pdf":
                pass  # PDF handling will be done separately
            else:
                run_command_in_tmux(
                    f"open '{each_pdf}'; exit", f"agy_{os.path.basename(each_pdf)}"
                )
            time.sleep(timeToWait)

        elif os.path.isdir(each_pdf):
            # Open the directory
            run_command_in_tmux(
                f"open '{each_pdf}'; exit", f"agy_{os.path.basename(each_pdf)}"
            )
            time.sleep(timeToWait)

        else:
            print(f"Cannot find the {file_ext[1:]} file.")

    # If there are any PDF files, create a launcher for the custom PDF viewer
    if any(pdf_file.endswith(".pdf") for pdf_file in new_list_of_pdf_paths):
        launcher_file_to_open_pdf_in_custom_program = (
            create_launcher_file_to_open_pdf_in_custom_program(
                new_list_of_pdf_paths, launcher_fileName_prefix
            )
        )
        os.system(
            f"chmod +x {launcher_file_to_open_pdf_in_custom_program}"
        )  # Make the file executable
        # os.system(
        #     f"open {launcher_file_to_open_pdf_in_custom_program}"
        # )  # Open the launcher file
        run_command_in_tmux(
            # f"open '{launcher_file_to_open_pdf_in_custom_program}'; exit",
            f"'{launcher_file_to_open_pdf_in_custom_program}'; exit",
            "custom_pdf_launcher",
        )


# %%
def create_launcher_file_to_open_pdf_in_custom_program(
    pdf_list: list, launcher_fileName_prefix: str
):
    """
    Creates a launcher script to open PDF files in a custom program.

    Args:
        pdf_list (list): List of PDF file paths.
        launcher_fileName_prefix (str): Prefix for the launcher file name.

    Returns:
        str: Path to the created launcher command file.
    """
    # Display the list of PDFs and its length
    # print(f"PDF list:\n{pdf_list}")
    print(f"Length of pdf_list: {len(pdf_list)}")
    list_of_only_pdfs = [each_pdf for each_pdf in pdf_list if each_pdf.endswith(".pdf")]

    # Define the path to save the launcher command file
    filePath_to_save_launch_command = f"./{config.DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT}/{launcher_fileName_prefix}_pdf_launcher.command"

    # Read the template file
    template_content = load_a_file_content(config.TEMPLATE_FOR_PDF_VIEWER_SCRIPT)

    # Replace placeholders with actual values
    pdf_files_str = ",\n    ".join(repr(pdf) for pdf in list_of_only_pdfs)
    launcher_content = template_content.replace(
        "{SHEBANG_FOR_PDF_VIEWER_SCRIPT}", config.SHEBANG_FOR_PDF_VIEWER_SCRIPT
    )
    launcher_content = launcher_content.replace("{SCRIPT_PATH}", getattr(config, "SCRIPT_PATH", ""))
    custom_pdf_viewer_path = getattr(config, "CUSTOM_PDF_VIEWER", "/Applications/PDFViewerLL.app")

    if not os.path.exists(custom_pdf_viewer_path):
        # Try common automatic paths before prompting (prioritize real .app bundles over trampolines)
        common_paths = [
            "/Applications/PDFViewerLL.app",
            os.path.expanduser("~/Applications/Home Manager Apps/PDFViewerLL.app"),
            "/Applications/Nix Apps/PDFViewerLL.app",
            os.path.expanduser("~/Applications/Nix Apps/PDFViewerLL.app"),
            os.path.expanduser("~/Applications/Home Manager Trampolines/PDFViewerLL.app"),
        ]

        found_auto = False
        for path in common_paths:
            if os.path.exists(path):
                custom_pdf_viewer_path = path
                found_auto = True
                print(f"Automatically found PDF viewer at: {custom_pdf_viewer_path}")
                break

        if not found_auto:
            print(f"\n[WARNING] The configured PDF viewer was not found at '{getattr(config, 'CUSTOM_PDF_VIEWER', '/Applications/Nix Apps/PDFViewerLL.app')}'.")
            custom_pdf_viewer_path = _normalize_user_path(input("Please enter the correct absolute path to your PDF viewer/Skim app: "))
            while not os.path.exists(custom_pdf_viewer_path):
                print("That path also does not exist.")
                custom_pdf_viewer_path = _normalize_user_path(input("Please enter a valid absolute path: "))
            print(f"\nUsing '{custom_pdf_viewer_path}' for this run.")
            print("IMPORTANT: Please update CUSTOM_PDF_VIEWER in your ocr_to_tex configuration to avoid this prompt in the future.\n")

    launcher_content = launcher_content.replace("{CUSTOM_PDF_VIEWER}", custom_pdf_viewer_path)
    launcher_content = launcher_content.replace("{PDF_FILES}", pdf_files_str)

    old_pdf_launcher_content = load_a_file_content(filePath_to_save_launch_command)

    if not two_multiline_strings_same_or_not(
        launcher_content, old_pdf_launcher_content
    ):

        # Write the launcher content to the command file
        with open(filePath_to_save_launch_command, "w") as launcher_file:
            launcher_file.write(launcher_content)

    # Make the launcher file executable
    os.system(f"chmod +x {filePath_to_save_launch_command}")

    return filePath_to_save_launch_command


def load_a_file_content(file_path):
    """
    Loads the content of a file and returns it as a string.

    Args:
        file_path (str): Path of the file to load.

    Returns:
        str: Content of the file.
    """
    if os.path.isfile(file_path):
        with open(file_path, "r") as file:
            return file.read()
    return ""


def two_multiline_strings_same_or_not(str1, str2):
    """
    Compares two multiline strings and returns a boolean indicating if they are the same.

    Args:
        str1 (str): First multiline string to compare.
        str2 (str): Second multiline string to compare.

    Returns:
        bool: True if the strings are the same, False otherwise.
    """
    # Split the strings into lines
    lines1 = str1.splitlines()
    lines2 = str2.splitlines()

    # Compare the lines of both strings
    return lines1 == lines2


# %%
def get_launch_created_pdf_now_bool(list_of_pdf_paths_created_by_latex):
    """
    Waits for the specified PDF files to be created by LaTeX and returns a boolean indicating success.

    Args:
        list_of_pdf_paths_created_by_latex (list): List of PDF file paths created by LaTeX.

    Returns:
        bool: True if the PDF file is created, False otherwise.
    """
    # Sort the list of PDF paths
    list_of_pdf_paths_created_by_latex.sort()
    run_condition = False
    # Wait until each PDF related to the last TeX file is created by latexmk
    for pdf_file_path in list_of_pdf_paths_created_by_latex:
        # run_condition = False
        while_run_count = 0

        while not run_condition:
            if while_run_count > 0:
                print(f"Waiting for the file: {pdf_file_path}")

            while_run_count += 1

            # Check if the PDF file exists
            if os.path.isfile(pdf_file_path):
                print(f"File created: {pdf_file_path}")
                run_condition = True
            else:
                time.sleep(5)  # Wait before checking again

    return run_condition


# %%
def get_rootDir_gitDir_dict_raw():
    """
    Retrieves the root directory and corresponding .git directory from a pickle file.

    Returns:
        dict: A dictionary containing the root folder path as the key and
        the corresponding .git folder path as the value.
        Returns an empty dictionary if the pickle file does not exist.
    """
    # define the path to the pickle file
    pickle_file_path = config.PICKLE_FILE_PATH

    # Check if the pickle file exists
    if os.path.isfile(pickle_file_path):
        # Load the dictionary from the pickle file
        with open(pickle_file_path, "rb") as file:
            root_dir_git_dir_dict_raw = pickle.load(file)

        # Extract the git root path and corresponding .git directory
        # git_root_path = list(root_dir_git_dir_dict_raw.keys())[0]
        # GitDir = root_dir_git_dir_dict_raw[git_root_path]
    else:
        # Return an empty dictionary if the pickle file does not exist
        root_dir_git_dir_dict_raw = {}

    return root_dir_git_dir_dict_raw


# %%
def update_the_rootDir_gitDir_dict(root_dir_git_dir_dict_raw):
    """
    Validates and updates the root directory and corresponding .git directory.

    Args:
        root_dir_git_dir_dict_raw (dict): A dictionary containing root folder paths as keys
                                            and their corresponding .git folder paths as values.

    Returns:
        dict: A new dictionary containing only valid paths where both the root and .git directories exist.
    """
    # Initialize a new dictionary to store valid paths
    root_dir_git_dir_dict = {}

    # Iterate over each key-value pair in the raw dictionary
    for project_dir_path, git_path in root_dir_git_dir_dict_raw.items():
        # Check if both paths are valid directories
        if os.path.isdir(project_dir_path) and os.path.isdir(git_path):
            root_dir_git_dir_dict[project_dir_path] = git_path

    return root_dir_git_dir_dict


# %%
def try_to_update_rootDir_gitDir_dict(project_dir_path, root_dir_git_dir_dict):
    """
    Attempts to find and update the root directory and its corresponding .git directory.

    Args:
        project_dir_path (str): The path of the root directory where the search for .git starts.
        root_dir_git_dir_dict (dict): A dictionary to be updated with valid root and .git paths.

    Returns:
        tuple: A tuple containing a boolean indicating if the .git directory was found,
        the updated dictionary, the path of the found .git directory,
        and the root directory path.
    """
    DirToFindDotGitDirIn = project_dir_path
    count_while_2 = 0
    GotGitPath = False
    GitDir = None  # Initialize GitDir

    # Loop to find the .git directory in the current directory and its parents
    while True:
        print(f"Searching for .git in: {DirToFindDotGitDirIn}")
        ProbableGitPath = os.path.join(DirToFindDotGitDirIn, ".git")

        if os.path.isdir(ProbableGitPath):
            GitDir = ProbableGitPath  # Set GitDir to the found .git directory
            root_dir_git_dir_dict[DirToFindDotGitDirIn] = GitDir
            GotGitPath = True
            break
        else:
            # Move up to the parent directory
            DirToFindDotGitDirIn = str(
                pathlib.Path(DirToFindDotGitDirIn).parent.absolute()
            )
            print(f"Updated directory to search: {DirToFindDotGitDirIn}")

        count_while_2 += 1
        if count_while_2 > 5:  # Limit search to 5 parent directories
            break

    print(f"Git directory found: {GotGitPath}")
    print(f"GitDir: {GitDir}")
    print(f"Root path: {DirToFindDotGitDirIn}")

    return GotGitPath, root_dir_git_dir_dict, GitDir, DirToFindDotGitDirIn


# %%
def create_new_git_repo(root_dir_git_dir_dict, root_repository_path):
    """
    Creates a new Git repository in the specified directory if one does not already exist.

    Args:
        root_dir_git_dir_dict (dict): A dictionary containing paths of root directories and their corresponding .git directories.
        root_repository_path (str): The path where the new Git repository will be created.

    Returns:
        str: The path of the newly created Git repository.
    """
    print(
        "I could not find the .git directory in the LaTeX project root and its 5 parents."
    )
    git_root_path = root_repository_path

    print(f"Now creating a Git repository in: {git_root_path}")

    # Initialize a new Git repository
    # os.system(
    #     f"cd '{git_root_path}' && git init && git add . && git commit -m 'initial commit'"
    # )
    run_command_in_tmux(
        f"cd '{git_root_path}' && git init && git add . && git commit -m 'initial commit'; exit",
        "git_watch",
    )

    # use github cli to create a new remote repo.
    _base_dir_name = os.path.basename(os.path.normpath(git_root_path))
    _default_remote_name = re.sub(r"^\d+_", "", _base_dir_name) or _base_dir_name
    remote_repo_name = (
        input(f"please enter a name for remote repo on github.com [{_default_remote_name}]: ").strip()
        or _default_remote_name
    )

    description_for_remote_repo = input(
        "please enter a small description for your remote repo.\n"
    )

    homepage_url = "https://www.lalitaalaalitah.com"

    github_username = "lalitaalaalitah"

    # os.system(
    #     f"cd '{git_root_path}' && gh repo create --private '{github_username}/{remote_repo_name}' --add-readme --description '{description_for_remote_repo}' --homepage '{homepage_url}' --push --source . --remote=upstream"
    # )
    run_command_in_tmux(
        f"cd '{git_root_path}' && gh repo create '{github_username}/{remote_repo_name}' --private --description '{description_for_remote_repo}' --homepage '{homepage_url}' --push --source . --remote=origin ; exit",
        "github_repo_create",
    )

    # push to repo.
    # os.system(f"cd '{git_root_path}' && git push -u origin HEAD:main")
    run_command_in_tmux(
        f"cd '{git_root_path}' && git push -u origin HEAD:main; exit", "git_push"
    )

    # Set the path to the .git directory
    GitDir = os.path.join(git_root_path, ".git")
    if not GitDir.endswith("/"):
        GitDir = os.path.join(GitDir, "")

    # Add the new Git repository path to the dictionary
    if git_root_path not in root_dir_git_dir_dict:
        root_dir_git_dir_dict[git_root_path] = GitDir

    return git_root_path


# updated with Gemini Flash 2.0 locally.
def create_n_launch_gitwatch_cmd(
    root_dir_git_dir_dict,
    git_root_path,
    github_root_dir,
    pdf_paths_list=None,
    project_dir_name="",
):
    """
    Creates and launches a gitwatch command for monitoring a Git repository using subprocess.

    Args:
        root_dir_git_dir_dict (dict): A dictionary containing paths of root directories and their corresponding .git directories.
        git_root_path (str): The path of the Git root directory to monitor.
        github_root_dir (str) : The path of GitHub dir on my disk where I keep all repositories.
        gitwatch_file_path (str): The absolute path of the gitwatch file. defined in config file as config.GITWATCH_FILE_PATH
        pdf_paths_list (list): Optional list of PDF paths to back up session log files on exit.
        project_dir_name (str): Project directory name.

    Returns:
        None
    """
    github_user = "lalitaalaalitah"
    # Extract the Git directory path from the provided dictionary
    GitDir_1 = root_dir_git_dir_dict[git_root_path]

    # define the path to the gitwatch script
    gitwatch_file = (
        config.GITWATCH_FILE_PATH
    )  # Modified to take the file path as parameter

    # define command options
    wait_time_in_seconds = " -s 5"
    mention_all_changed_lines_in_color = " -l 0"

    # Change the working directory to the git root path
    os.chdir(git_root_path)

    # Attempt to get the remote URL of the repository
    remote_url_cmd = "git config --get remote.origin.url"
    split_remote_url_cmd = shlex.split(remote_url_cmd)

    NoRemoteURL = False
    remote_url = ""
    try:
        remote_url_raw = subprocess.check_output(split_remote_url_cmd)
        remote_url = remote_url_raw.decode("utf-8").strip()
        print(f"Remote URL found: {remote_url}")

    except subprocess.CalledProcessError as e:
        print(f"Error: {e}. No remote URL was found or some error occurred.")
        NoRemoteURL = True

    # Construct the gitwatch command based on the presence of a remote URL
    if not NoRemoteURL and any(
        each_url in remote_url
        for each_url in (
            f"https://github.com/{github_user}/",
            f"git@github.com:{github_user}",
        )
    ):
        git_watch_cmd = [
            gitwatch_file,
            *shlex.split(wait_time_in_seconds),
            "-g",
            GitDir_1,
            *shlex.split(mention_all_changed_lines_in_color),
            "-r",
            remote_url,
            git_root_path,
        ]
    else:
        git_watch_cmd = [
            gitwatch_file,
            *shlex.split(wait_time_in_seconds),
            "-g",
            GitDir_1,
            *shlex.split(mention_all_changed_lines_in_color),
            git_root_path,
        ]

    print(f"Executing: {' '.join(git_watch_cmd)}")

    process = None
    try:
        # process = subprocess.Popen(
        #     git_watch_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        # )

        run_command_in_tmux(f'{" ".join(git_watch_cmd)}; exit', "gitwatch")

        # Create the .process_running file at the start for tracking if the process is running.
        with open(config.PROCESS_RUNNING_FILE, "w") as f:
            f.write("gitwatch process running")

    except subprocess.CalledProcessError as e:
        print(f"Error executing gitwatch command: {e}")
        print("running gitwatch command in subprocess.Popen")

        process = subprocess.Popen(
            git_watch_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )

        # Create the .process_running file at the start for tracking if the process is running.
        with open(config.PROCESS_RUNNING_FILE, "w") as f:
            f.write("gitwatch process running")

        while True:
            output = process.stdout.readline()
            if output == b"" and process.poll() is not None:
                break
            if output:
                # print(output.strip().decode())
                print(output.decode("utf-8").strip())

        if process.returncode != 0:
            error = process.stderr.read().decode()
            print(f"gitwatch command failed with error:\n{error}")

    except FileNotFoundError:
        print(f"Error: gitwatch file not found at {gitwatch_file}")
    except KeyboardInterrupt:
        print("\nInterrupted by user. Terminating gitwatch process...")
        if process:
            # Send SIGINT to the process to request it to terminate
            process.send_signal(signal.SIGINT)
            # Wait for process to terminate (using communicate since we don't need the output)
            process.communicate()
        print("gitwatch process terminated.")

    except Exception as e:
        print(f"An error occurred while running the gitwatch command: {e}")
    finally:
        # Always delete the .process_running file in the finally block to make sure it is done in any case
        if os.path.exists(config.PROCESS_RUNNING_FILE):
            os.remove(config.PROCESS_RUNNING_FILE)

        # Save PDFViewer log state for this project
        if pdf_paths_list:
            backup_pdfviewer_session_state(git_root_path, pdf_paths_list)

        # Run interactive session wrap-up prompt
        run_session_wrapup_interactive(git_root_path, project_dir_name)


# %%
def get_pdf_file_hash(pdf_path):
    """Generates MD5 hash for PDF file content matching PDFViewer implementation."""
    hasher = hashlib.md5()
    try:
        with open(pdf_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception:
        return hashlib.md5(str(pdf_path).encode()).hexdigest()


def backup_pdfviewer_session_state(project_dir_path, pdf_paths_list):
    """Backs up PDFViewer log files for the project's PDFs into files_for_launcher_py/session_backup/pdfviewer_logs/."""
    log_dir = os.path.expanduser("~/pdfviewer_logs")
    if not os.path.exists(log_dir) or not pdf_paths_list:
        return

    backup_dir = os.path.join(
        project_dir_path, "files_for_launcher_py", "session_backup", "pdfviewer_logs"
    )
    os.makedirs(backup_dir, exist_ok=True)

    for pdf_path in pdf_paths_list:
        if not os.path.exists(pdf_path):
            continue
        pdf_hash = get_pdf_file_hash(pdf_path)
        log_file_name = f"{pdf_hash}_last_page.txt"
        src_log = os.path.join(log_dir, log_file_name)
        if os.path.exists(src_log):
            dst_log = os.path.join(backup_dir, log_file_name)
            shutil.copy2(src_log, dst_log)
            print(f"[Session Backup] Saved PDF log state: {log_file_name}")


def restore_pdfviewer_session_state(project_dir_path, pdf_paths_list):
    """Restores PDFViewer log files from files_for_launcher_py/session_backup/pdfviewer_logs/ to ~/pdfviewer_logs/ if missing."""
    backup_dir = os.path.join(
        project_dir_path, "files_for_launcher_py", "session_backup", "pdfviewer_logs"
    )
    if not os.path.exists(backup_dir) or not pdf_paths_list:
        return

    log_dir = os.path.expanduser("~/pdfviewer_logs")
    os.makedirs(log_dir, exist_ok=True)

    for pdf_path in pdf_paths_list:
        pdf_hash = get_pdf_file_hash(pdf_path)
        log_file_name = f"{pdf_hash}_last_page.txt"
        backup_log = os.path.join(backup_dir, log_file_name)
        target_log = os.path.join(log_dir, log_file_name)

        if os.path.exists(backup_log):
            if not os.path.exists(target_log) or os.path.getmtime(backup_log) > os.path.getmtime(target_log):
                shutil.copy2(backup_log, target_log)
                print(f"[Session Restore] Restored PDF log state: {log_file_name}")


def run_session_wrapup_interactive(project_dir_path, book_name="", ide_cmd=None):
    """Interactive CLI menu prompted when gitwatch session finishes."""
    print("\n" + "=" * 64)
    print("           PROJECT SESSION WRAP-UP & PROGRESS TRACKER")
    print("=" * 64)
    print("1. Record Progress for a Shloka (Updates CSV matrix)")
    print("2. Open Subject Sequence Index (00_*_विषयप्रवृत्तिक्रमसङ्ग्रहः.md)")
    print("3. Exit Session")

    try:
        choice = input("\nSelect choice (1-3) [default: 3]: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting session wrap-up.")
        return

    if choice == "1":
        _interactive_update_csv(project_dir_path, book_name)
        try:
            op2 = input("\nWould you also like to open the subject index file? (y/N): ").strip().lower()
            if op2 == "y":
                _open_subject_index_file(project_dir_path, book_name, ide_cmd=ide_cmd)
        except (EOFError, KeyboardInterrupt):
            pass
    elif choice == "2":
        _open_subject_index_file(project_dir_path, book_name, ide_cmd=ide_cmd)
    else:
        print("Exiting project session wrap-up.")


def _open_subject_index_file(project_dir_path, book_name="", ide_cmd=None):
    target_file = None
    for item in os.listdir(project_dir_path):
        if item.endswith("विषयप्रवृत्तिक्रमसङ्ग्रहः.md"):
            target_file = os.path.join(project_dir_path, item)
            break

    if not target_file and book_name:
        target_file = os.path.join(project_dir_path, f"00_{book_name}_विषयप्रवृत्तिक्रमसङ्ग्रहः.md")

    if target_file and os.path.exists(target_file):
        print(f"Opening {os.path.basename(target_file)}...")
        if ide_cmd is None:
            ide_cmd = resolve_ide_command()
        try:
            clean_cmd = ide_cmd.strip("'\"")
            if shutil.which(clean_cmd):
                subprocess.Popen([clean_cmd, target_file])
            else:
                subprocess.Popen(["open", target_file])
        except Exception as e:
            print(f"Could not open file: {e}")
    else:
        print(f"Subject index file not found in {project_dir_path}")


def _interactive_update_csv(project_dir_path, book_name=""):
    csv_file = None
    for item in os.listdir(project_dir_path):
        if item.endswith("Progress_Tracking.csv"):
            csv_file = os.path.join(project_dir_path, item)
            break

    if not csv_file and book_name:
        csv_file = os.path.join(project_dir_path, f"00_{book_name}_Progress_Tracking.csv")

    if not csv_file or not os.path.exists(csv_file):
        print(f"Progress Tracking CSV file not found in {project_dir_path}")
        return

    try:
        shloka_input = input("Enter Shloka Number updated (e.g. 1 to 43): ").strip()
    except (EOFError, KeyboardInterrupt):
        return

    if not shloka_input.isdigit():
        print("Invalid shloka number.")
        return
    shloka_no = int(shloka_input)

    print("\nSelect updated stage status:")
    print("1. Stage 1 (Mulam Completed)")
    print("2. Stage 2 (Tika Formatting Completed)")
    print("3. Stage 3 (Anvaya Commentary Completed)")
    print("4. Stage 4 (Vishaya Index Completed)")
    print("5. Stage 5 (All Stages Completed)")
    try:
        stage_choice = input("Select stage (1-5) [default: 5]: ").strip() or "5"
        notes = input("Enter Notes / Next Action for this shloka: ").strip()
    except (EOFError, KeyboardInterrupt):
        return

    today_str = dt.now().strftime("%Y-%m-%d")

    rows = []
    headers = [
        "Shloka_No",
        "Mulam_Status",
        "Tika_OCR_Status",
        "Tika_Formatting_Status",
        "Anvaya_Status",
        "Vishaya_Index_Status",
        "Last_Updated",
        "Notes_Next_Action",
    ]

    with open(csv_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames:
            headers = list(reader.fieldnames)
        for r in reader:
            rows.append(r)

    found = False
    for r in rows:
        if r.get("Shloka_No") == str(shloka_no):
            found = True
            if stage_choice == "1":
                r["Mulam_Status"] = "Completed"
            elif stage_choice == "2":
                r["Mulam_Status"] = "Completed"
                r["Tika_Formatting_Status"] = "Completed"
            elif stage_choice == "3":
                r["Mulam_Status"] = "Completed"
                r["Tika_Formatting_Status"] = "Completed"
                r["Anvaya_Status"] = "Completed"
            elif stage_choice == "4":
                r["Vishaya_Index_Status"] = "Completed"
            else:
                r["Mulam_Status"] = "Completed"
                r["Tika_OCR_Status"] = "Completed"
                r["Tika_Formatting_Status"] = "Completed"
                r["Anvaya_Status"] = "Completed"
                r["Vishaya_Index_Status"] = "Completed"

            r["Last_Updated"] = today_str
            if notes:
                r["Notes_Next_Action"] = notes
            break

    if not found:
        new_row = {
            "Shloka_No": str(shloka_no),
            "Mulam_Status": "Completed" if stage_choice in ["1", "2", "3", "5"] else "Pending",
            "Tika_OCR_Status": "Completed" if stage_choice in ["2", "3", "5"] else "Pending",
            "Tika_Formatting_Status": "Completed" if stage_choice in ["2", "3", "5"] else "Pending",
            "Anvaya_Status": "Completed" if stage_choice in ["3", "5"] else "Pending",
            "Vishaya_Index_Status": "Completed" if stage_choice in ["4", "5"] else "Pending",
            "Last_Updated": today_str,
            "Notes_Next_Action": notes or "Proceed to next shloka",
        }
        rows.append(new_row)

    with open(csv_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\n[✓] Successfully updated Shloka {shloka_no} in {os.path.basename(csv_file)}!")


# %%
def pickle_rootDir_gitDir_dict_(root_dir_git_dir_dict):
    """
    Pickles the dictionary containing root directory paths and their corresponding .git directory paths.

    Args:
        root_dir_git_dir_dict (dict): A dictionary where keys are root directory paths and values are corresponding .git directory paths.
    """
    # define the path for the pickle file
    pickle_file_path = config.PICKLE_FILE_PATH

    # Open the file in write-binary mode and dump the dictionary
    with open(pickle_file_path, "wb") as tffl:
        pickle.dump(root_dir_git_dir_dict, tffl)

    print(f"Successfully pickled the dictionary to {pickle_file_path}.")


# %%
def determine_project_dir_path(git_repo_path):
    """
    Determine the root path of the LaTeX project based on the execution context.

    Args:
        git_repo_path (str): Path to the Git repository.

    Returns:
        str: The determined root path of the LaTeX project.
    """
    if git_repo_path != str(pathlib.Path(__file__).parent.absolute()):
        return str(pathlib.Path(__file__).parent.absolute())
    else:
        return (
            input(
                f"Enter the root path of the TeX Project,\nIt must have the main TeX file.\n"
            ).rstrip("/")
            + "/"
        )


def is_gitwatch_running():
    """
    Checks if the .process_running file exists in the given directory,
    indicating a running gitwatch process.

    Returns:
        bool: True if the file exists (process running), False otherwise
    """
    process_running_file = os.path.join(config.PROCESS_RUNNING_FILE)
    return os.path.exists(process_running_file)


def make_file_executable(file_path: pathlib.Path | str):
    """
    Makes a file readable, writable, and executable by user using pathlib and os modules.

    Args:
        file_path: A pathlib.Path object or string path representing the file.
    """
    # Get the current file's mode (permissions)
    mode = pathlib.Path(file_path).stat().st_mode
    # Add user read/write and execute bits for user, group, and others
    mode |= stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    # Change the file's mode with the new mode
    os.chmod(file_path, mode)


def create_launch_agent_command_file(launch_agent_command_file_name, project_dir_path):
    # python script : launcher script for all latex project related files.
    launcher_python_script_path = str(pathlib.Path(__file__).absolute())

    # write the command to a .command file inside the project dir.
    with open(launch_agent_command_file_name, "w") as lacf:
        lacf.write(f"{launcher_python_script_path} -e true")

    # make the file executable.
    # launch_agent_command_file = os.path.join(project_dir_path, launch_agent_command_file_name)
    launch_agent_command_file = pathlib.Path(launch_agent_command_file_name).absolute()
    make_file_executable(launch_agent_command_file)

    return str(launch_agent_command_file)


def load_launchagent(launchagent_plist: str) -> bool:
    try:
        result = subprocess.run(
            ["launchctl", "load", "-Fw", f"{launchagent_plist}"],
            check=True,  # Check for non-zero exit code (error)
            capture_output=True,  # Capture output for debugging
            text=True,  # Decode the output as text
        )
        print(f"Successfully loaded {launchagent_plist}")
        print("Output:", result.stdout)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error loading {launchagent_plist}")
        print(f"Error: {e}")
        print("Output:", e.output)
        print("Error:", e.stderr)
        return False
    except Exception as e:
        print(f"Error loading {launchagent_plist}: {e}")
        return False


def create_launch_agent(
    project_dir_path,
    project_dir_name,
    hour=9,
    minute=0,
    output_dir="~/Library/LaunchAgents",
):
    """
    Creates a custom launch agent plist file.

    Args:
        project_dir_name (str): The name of the project directory.
        hour (int): The hour (0-23) when the script should run.
        minute (int): The minute (0-59) when the script should run.
        run_at_load (bool): If True, the agent will run when the user logs in.
        output_dir (str): The directory where the plist file should be created.

    Returns:
        str: The full path to the created plist file, or None if there is an error.
    """
    try:
        # load launch agent plist template from config file.
        # print(f"plist template from config file\t:\n{config.TEMPLATE_PLIST}")

        # print("loading template now...")
        plist_data = {}
        try:
            # Remove leading and trailing whitespace from the plist content
            plist_content = config.TEMPLATE_PLIST.strip()

            # Now, encode only the plist content to bytes
            plist_data = plistlib.loads(plist_content.encode())
        except Exception as x:
            print(x)

        # Use a consistent label format
        label = f"com.lalitaalaalitah.{project_dir_name}"

        plist_data["Label"] = label

        # Use absolute path to script for ProgramArguments, and use the same python interpreter from plist.
        # plist_data["ProgramArguments"][1] = str(
        #     pathlib.Path(__file__).absolute()
        # )  # replace the path with current file absolute path
        launch_agent_command_file_name = f"{project_dir_name}_launch_agent.command"

        launch_agent_command_file = create_launch_agent_command_file(
            launch_agent_command_file_name, project_dir_path
        )

        plist_data["ProgramArguments"][
            1
        ] = launch_agent_command_file  # replace the path with current file absolute path

        plist_data["StartCalendarInterval"] = {"Hour": hour, "Minute": minute}

        output_dir = os.path.expanduser(output_dir)
        os.makedirs(
            output_dir, exist_ok=True
        )  # Use makedirs for simpler directory creation

        plist_path = os.path.join(
            output_dir, f"{label}.plist"
        )  # Use the constructed label

        # print(f"plist\t:\n{plist_data}")
        #
        if not os.path.exists(plist_path):
            print(f"creating launch agent now at\t:\t{plist_path}")
            with open(plist_path, "wb") as fp:
                plistlib.dump(plist_data, fp)

            # load launchagent.
            load_launchagent(plist_path)

        return plist_path
    except Exception as e:
        print(f"Error creating launch agent: {e}")
        return None


# def convert_from_xelatex_to_lualatex(project_dir_path):
#     """ Converts the main TeX file from xelatex to lualatex."""
#     convert_bool : bool = input(
#         "Do you want to convert the main TeX file from xelatex to lualatex? (yes/no): "
#     ).strip().lower() == "yes"
#     if convert_bool:
#         subprocess.run(
#             [xetex_to_lualatex_converter_script, project_dir_path], check=True
#         )
def convert_from_xelatex_to_lualatex(project_dir_path):
    """
    Converts the main TeX file from xetex to lualatex if not already converted.
    Logs successful conversion to a hidden file to avoid repeated prompts.
    """
    if os.path.exists(os.path.join(project_dir_path, "02_project_config.tex")):
        print("Project uses lalitaalaalitah-edition (native LuaLaTeX).")
        return

    lualatex_log_file = os.path.join(project_dir_path, ".lualatex_converted")

    if os.path.exists(lualatex_log_file):
        print("Project already converted to LuaLaTeX.")
        return

    convert_bool: bool = (
        input(
            "Do you want to convert the main TeX file from xetex to lualatex? (yes/no): "
        )
        .strip()
        .lower()
        == "yes"
    )
    if convert_bool:
        try:
            subprocess.run(
                [xetex_to_lualatex_converter_script, project_dir_path], check=True
            )
            print("Successfully converted to LuaLaTeX.")
            # Create the hidden log file
            with open(lualatex_log_file, "w") as f:
                f.write(f"Converted on {dt.now().isoformat()}")
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"Error during LuaLaTeX conversion: {e}")


# %%
def launch_thematic_index_watcher(project_dir_path, debounce=2.0):
    """Launch timed on-save विषयसूची_generator.py watcher in a tmux window if configured."""
    root = pathlib.Path(project_dir_path)
    candidates = sorted(root.glob("*/00_tagging_system_plan/विषयसूची_generator.py"))
    if not candidates:
        return False
    gen_script = candidates[0]
    cmd = f"python3 {shlex.quote(str(gen_script))} --root {shlex.quote(str(root))} --watch --debounce {debounce}"
    print(f"Launching on-save विषयसूची watcher (debounce={debounce}s): {gen_script.relative_to(root)}")
    return run_command_in_tmux(cmd, "thematic_index")


def main():
    """
    Main function to execute the script.
    """
    # Assign constants to variables
    now_time = config.NOW_TIME
    user_dir_path = config.USER_DIR_PATH
    device_name = config.DEVICE_NAME
    github_root_dir = config.GITHUB_ROOT_DIR
    old_github_dir_path = config.OLD_GITHUB_DIR_PATH
    user_data_dir_path = config.USER_DATA_DIR_PATH
    archive_dir_path = config.ARCHIVE_DIR_PATH
    sorted_books_dir = config.SORTED_BOOKS_DIR
    old_sorted_books_dir = config.OLD_SORTED_BOOKS_DIR
    older_sorted_books_dir = config.OLDER_SORTED_BOOKS_DIR
    workspace_file_name_raw = config.WORKSPACE_FILE_NAME_RAW
    git_repository_root_for_ocr_to_tex_repo = (
        config.GIT_REPOSITORY_ROOT_FOR_OCR_TO_TEX_REPO
    )
    dir_to_save_files_needed_for_this_project = (
        config.DIR_TO_SAVE_FILES_NEEDED_FOR_THIS_PROJECT
    )

    print(device_name)
    print(user_data_dir_path)
    print(archive_dir_path)

    project_dir_path = determine_project_dir_path(
        git_repository_root_for_ocr_to_tex_repo
    )
    project_dir_name = return_project_dir_name(project_dir_path)
    print(f"project_dir_name\t:\t{project_dir_name}")

    os.chdir(project_dir_path)

    # exit if the project was already launched and not stopped.
    if is_gitwatch_running():
        print("gitwatch is already running in this directory.")
        exit()
    #
    print("running this project now...")
    #
    # convert from xelatex to lualatex if needed.
    convert_from_xelatex_to_lualatex(project_dir_path)

    # handle args.
    dict_of_args = handle_arguments()
    print(dict_of_args)

    ide_cmd = resolve_ide_command(dict_of_args.get("ide"))
    print(f"Using IDE command: {ide_cmd}")

    launch_only_essential_tex = dict_of_args["EssentialTeXOnly"]
    confirm_create = dict_of_args["confirm"]
    launch_hour = dict_of_args["hour"]
    launch_minute = dict_of_args["minute"]

    # create launch agent for this project if confirmed with argparse.
    if confirm_create:
        create_launch_agent(
            project_dir_path, project_dir_name, launch_hour, launch_minute
        )

    create_path_to_save_mainTeXFilePaths(
        project_dir_path, dir_to_save_files_needed_for_this_project
    )

    # exit()

    # create a new tmux session for this project.
    # Create tmux session first before running any commands
    if not create_or_attach_tmux_session():
        print("Failed to create/attach tmux session. Exiting...")
        return

    create_workspace_file_in_dest_dir(
        project_dir_name,
        workspace_file_name_raw,
        project_dir_path,
        old_github_dir_path,
        github_root_dir,
        ide_cmd=ide_cmd,
    )

    list_of_tex_files_raw = get_old_MainTeXFilePaths_in_a_list()

    list_of_tex_files = check_all_old_MainTeXPaths_n_backup_if_files_missing(
        list_of_tex_files_raw, now_time
    )

    list_of_tex_files = create_a_new_list_of_MainTeXFilePaths_n_save(list_of_tex_files)

    pdf_file_are_recorded_bool, list_of_pdf_paths = load_old_pdf_list()

    if pdf_file_are_recorded_bool:
        new_list_of_pdf_paths = check_for_missing_pdf_and_correct_it(
            list_of_pdf_paths,
            old_github_dir_path,
            github_root_dir,
            older_sorted_books_dir,
            old_sorted_books_dir,
            sorted_books_dir,
        )
        save_new_pdf_path_list(new_list_of_pdf_paths)
    else:
        pdf_file_are_recorded_bool, new_list_of_pdf_paths = (
            create_pdf_list_from_scratch_n_save()
        )

    # Restore PDFViewer log state from local project session backup if missing
    restore_pdfviewer_session_state(project_dir_path, new_list_of_pdf_paths)

    dict_MainTexFileName_listOfLists = create_list_of_pdf_n_log_n_cmd_CreatedByLaTeX(
        list_of_tex_files, user_dir_path, project_dir_path
    )[3]

    launch_cmd_for_these_MainTeX_Files = get_list_of_launchable_MainTexNames(
        launch_only_essential_tex, list_of_tex_files
    )

    (
        list_of_launchable_pdfCreatedByMainTex,
        list_of_launchable_log_CreatedByMainTex,
        list_of_launchable_cmdPath_CreatedForMainTex,
    ) = get_list_of_log_n_pdf_for_launchable_MainTeXFiles(
        launch_cmd_for_these_MainTeX_Files, dict_MainTexFileName_listOfLists
    )

    print(
        f"\nOpening total {len(list_of_launchable_cmdPath_CreatedForMainTex)} cmd-s created by LaTeX\n"
    )
    launch_cmd_for_launchable_MainTexFiles(list_of_launchable_cmdPath_CreatedForMainTex)

    print(f"\nOpening total {len(new_list_of_pdf_paths)} project related PDFs\n")
    launch_file_or_dir_related_to_this_project(
        new_list_of_pdf_paths, 2, "project_related", ide_cmd=ide_cmd
    )

    launch_created_pdf_now_bool = get_launch_created_pdf_now_bool(
        list_of_launchable_pdfCreatedByMainTex
    )
    # if launch_created_pdf_now_bool:
    #     print(
    #         f"\nOpening total {len(list_of_launchable_pdfCreatedByMainTex)} PDFs created by LaTeX\n"
    #     )
    #     launch_file_or_dir_related_to_this_project(
    #         list_of_launchable_pdfCreatedByMainTex, 2, "created_by_LaTeX", ide_cmd=ide_cmd
    #     )

    print(
        f"\nOpening total {len(list_of_launchable_log_CreatedByMainTex)} log files created by LaTeX\n"
    )
    launch_file_or_dir_related_to_this_project(
        list_of_launchable_log_CreatedByMainTex, 1, ide_cmd=ide_cmd
    )

    if not dict_of_args.get("no_thematic_watch", False):
        launch_thematic_index_watcher(
            project_dir_path,
            debounce=dict_of_args.get("thematic_debounce", 2.0),
        )

    # Add detach session call here after all files are launched
    print("\nDetaching from tmux session...")
    if not detach_tmux_session():
        print("Warning: Failed to detach from tmux session")

    root_dir_git_dir_dict_raw = get_rootDir_gitDir_dict_raw()
    root_dir_git_dir_dict = update_the_rootDir_gitDir_dict(root_dir_git_dir_dict_raw)

    git_root_path = project_dir_path
    print(f"git_root_path\t:\t{git_root_path}")
    if project_dir_path not in root_dir_git_dir_dict:
        got_git_path, root_dir_git_dir_dict, git_dir, git_root_path = (
            try_to_update_rootDir_gitDir_dict(project_dir_path, root_dir_git_dir_dict)
        )
        print(f"GotGitPath\t:\t{got_git_path}")

        if not got_git_path:
            git_root_path = create_new_git_repo(root_dir_git_dir_dict, project_dir_path)
            print(f"git_root_path\t:\t{git_root_path}")

        pickle_rootDir_gitDir_dict_(root_dir_git_dir_dict)

    create_n_launch_gitwatch_cmd(
        root_dir_git_dir_dict,
        git_root_path,
        github_root_dir,
        new_list_of_pdf_paths,
        project_dir_name,
    )


if __name__ == "__main__":
    main()
