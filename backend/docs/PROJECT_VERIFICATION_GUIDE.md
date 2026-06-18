# Project Verification Guide

This document describes the master production verification script for the Smart Indian Meal Planning Agent backend.

## Purpose of `verify_project.py`
The `verify_project.py` script acts as the master verification gateway for the backend. It ensures the overall health of the project by sequentially executing all individual phase-specific and component-specific verification scripts. It is designed to fail fast—stopping at the first sign of an error—and provides a clear, production-style summary along with the execution time for performance tracking.

## Which Scripts It Executes
It runs the following verification scripts in sequential order:
1. `verify_api.py` - Verifies core API contracts, database models, and repository layers (Phases 1-6).
2. `verify_recommendations.py` - Verifies the recommendation engine and filtering logic (Phase 6).
3. `verify_meal_plans.py` - Verifies meal plan generation, macro aggregations, and ingredient scaling (Phase 7).
4. `verify_conversational.py` - Verifies the legacy fallback intent router (Phase 8).
5. `verify_phase9.py` - Verifies memory persistence, session logic, and context merging (Phase 9).
6. `verify_phase10.py` - Verifies the modern LangGraph state engine and AI graph workflows (Phase 10).

## How to Run It
Navigate to the `backend` directory and execute the script using your Python environment:
```bash
# Activate your virtual environment if necessary
cd backend
python verify_project.py
```

## How to Interpret the Output
- **Execution Log**: The script will print the execution status of each verification script as it runs, along with its individual execution time.
- **Failures**: If a script fails, execution stops immediately. The exact error output (stdout and stderr) of the failed script will be dumped to the console, along with its non-zero exit code.
- **Summary**: A clean summary block will be printed at the end showing exactly which modules passed and which failed.
- **Overall Status**: Indicates whether the project is healthy and ready for the next phase, or if issues must be fixed before proceeding.

## When It Should Be Run
You should run `verify_project.py` in the following scenarios:
1. **Before Commits**: Run locally to ensure your new code hasn't caused any regressions.
2. **CI/CD Pipelines**: The script returns a non-zero exit code upon failure, making it ideal for automated pipeline validation.
3. **Before Starting New Phases**: Ensure the master verification script passes before planning or implementing the next architectural phase.
4. **Before Deployment**: Run as a final sanity check before deploying the application to production.
