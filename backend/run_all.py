import subprocess
import sys

tests = [
    "verify_api.py",
    "verify_recommendations.py",
    "verify_meal_plans.py",
    "verify_conversational.py",
    "verify_phase9.py",
    "verify_phase10.py"
]

for test in tests:
    print(f"Running {test}...")
    result = subprocess.run([sys.executable, test])
    if result.returncode != 0:
        print(f"{test} failed!")
        # We don't exit so we can see all failures
