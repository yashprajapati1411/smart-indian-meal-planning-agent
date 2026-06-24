import subprocess
import sys
import time

# Force UTF-8 for Windows console
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# Scripts to execute sequentially with their display names
SCRIPTS = [
    ("verify_api.py", "API"),
    ("verify_recommendations.py", "Recommendation Engine"),
    ("verify_meal_plans.py", "Meal Planner"),
    ("verify_conversational.py", "Conversational API"),
    ("verify_phase9.py", "Memory & Sessions"),
    ("verify_phase10.py", "LangGraph"),
    ("verify_phase11.py", "Vector Search & Retrieval"),
    ("verify_phase12.py", "Agentic RAG (Phase 12)")
]

def print_header():
    print("=========================================")
    print(" SMART INDIAN MEAL PLANNING AGENT")
    print(" Production Verification")
    print("=========================================\n")

def print_footer(success: bool, total_time: float):
    print("\n-----------------------------------------")
    print("Overall Status:")
    if success:
        print("✓ PROJECT HEALTHY")
        print("✓ ALL PHASES (1-12) PASSED")
        print("✓ READY FOR NEXT PHASE")
    else:
        print("✗ PROJECT UNHEALTHY")
        print("✗ VERIFICATION FAILED")
        print("✗ FIX ISSUES BEFORE PROCEEDING")
    print(f"\nTotal Execution Time: {total_time:.2f}s")
    print("-----------------------------------------")

def run_verifications():
    print_header()

    total_start_time = time.time()
    results = []

    for script_file, display_name in SCRIPTS:
        print(f"Running {display_name} ({script_file})...")
        start_time = time.time()

        # Execute the script
        result = subprocess.run([sys.executable, script_file], capture_output=True, text=True)

        elapsed_time = time.time() - start_time

        if result.returncode == 0:
            print(f"✓ {display_name} - Passed in {elapsed_time:.2f}s\n")
            results.append((display_name, True, elapsed_time))
        else:
            print(f"✗ {display_name} - FAILED in {elapsed_time:.2f}s (Exit code: {result.returncode})\n")
            print("--- Error Output ---")
            print(result.stdout)
            print(result.stderr)
            print("--------------------\n")
            results.append((display_name, False, elapsed_time))
            break

    total_time = time.time() - total_start_time

    # Print clean summary
    print("\n=========================================")
    print(" Verification Summary")
    print("=========================================")
    for display_name, passed, elapsed in results:
        status = "✓" if passed else "✗"
        print(f"{status} {display_name} ({elapsed:.2f}s)")

    all_passed = all(r[1] for r in results) and len(results) == len(SCRIPTS)
    print_footer(all_passed, total_time)

    if not all_passed:
        sys.exit(1)

if __name__ == "__main__":
    run_verifications()
