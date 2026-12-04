import subprocess
import sys
import time

STEPS = [
    ("Fetch Hoos Involved data", "fetch_hoos_involved.py"),
    ("Classify & enrich service organizations", "filter_service_orgs.py"),
    ("Build dashboard HTML", "build_dashboard.py"),
]


def main() -> None:
    pipeline_start = time.time()
    for step_label, script_name in STEPS:
        print(f"\n=== {step_label} ({script_name}) ===")
        step_start = time.time()
        result = subprocess.run([sys.executable, script_name], check=False)
        elapsed = time.time() - step_start
        if result.returncode != 0:
            print(
                f"\nERROR: '{script_name}' exited with code {result.returncode} "
                f"after {elapsed:.1f}s. Stopping pipeline."
            )
            sys.exit(result.returncode)
        print(f"--- Finished {script_name} in {elapsed:.1f}s ---")

    total_elapsed = time.time() - pipeline_start
    print(f"\nAll pipeline steps completed in {total_elapsed:.1f}s.")


if __name__ == "__main__":
    main()