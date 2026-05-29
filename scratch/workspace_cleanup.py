"""
scratch/workspace_cleanup.py
=============================
Performs safety checks and permanently deletes redundant directories
and files identified in the implementation plan.
"""
import sys, os, shutil

sys.stdout.reconfigure(encoding="utf-8")

TARGET_DIRS = [
    "venv",
    "GUI_design",
    "contracts",
    "tmp_pdsh",
    "tmp_thinkstats",
    "data_acquisition",
    "infrastructure",
    "reports",
    "training_output",
    "training_results",
    "training_results_balanced",
    "training_results_fixed_v2",
    "logs",
    "runs"
]

TARGET_FILES = [
    "fix_duplication.py",
    "tag_checker.py",
    "test_pedagogical_suite.py",
    "test_vector_search.py",
    "restore_dashboard.py"
]

print("=== Resonance Engine Workspace Cleanup ===")
print("Scanning for target redundant files and folders...\n")

# 1. Verification of active core directories
CORE_DIRS = ["resoencoder", "web", "models", ".resonance_graph"]
for core in CORE_DIRS:
    if not os.path.exists(core):
        print(f"CRITICAL WARNING: Core directory {core} not found! Is this running in the correct root?")
        sys.exit(1)

# 2. Delete targeted directories
import stat
def remove_readonly(func, path, excinfo):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception as e:
        pass

deleted_dirs = 0
for d in TARGET_DIRS:
    if os.path.exists(d):
        try:
            print(f"  [DELETE] Removing directory: {d}/ ...")
            shutil.rmtree(d, onerror=remove_readonly)
            # If the directory still exists, try again
            if os.path.exists(d):
                shutil.rmtree(d, ignore_errors=True)
            if not os.path.exists(d):
                deleted_dirs += 1
            else:
                print(f"  [WARNING] Directory {d}/ could not be fully deleted.")
        except Exception as e:
            print(f"  [ERROR] Failed to delete {d}: {e}")
    else:
        print(f"  [SKIP] Directory already removed: {d}/")

# 3. Delete targeted files
deleted_files = 0
for f in TARGET_FILES:
    if os.path.exists(f):
        try:
            print(f"  [DELETE] Removing file: {f} ...")
            os.remove(f)
            deleted_files += 1
        except Exception as e:
            print(f"  [ERROR] Failed to delete {f}: {e}")
    else:
        print(f"  [SKIP] File already removed: {f}")

print("\n==========================================")
print(f"Cleanup finished successfully!")
print(f"  Directories deleted : {deleted_dirs}")
print(f"  Files deleted       : {deleted_files}")
print("==========================================")
