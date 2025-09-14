#!/usr/bin/env python3
"""
Test runner for Eclipse Backend

This script runs all tests with proper configuration and reporting.
"""

import os
import sys
import subprocess
import argparse
from pathlib import Path


def run_tests(test_type="all", verbose=False, coverage=False):
    """Run tests with specified configuration."""

    # Ensure we're in the backend directory
    backend_dir = Path(__file__).parent
    os.chdir(backend_dir)

    # Build pytest command
    cmd = ["python", "-m", "pytest"]

    if test_type == "unit":
        cmd.append("tests/unit/")
    elif test_type == "integration":
        cmd.append("tests/integration/")
    elif test_type == "performance":
        cmd.append("tests/performance/")
    elif test_type == "all":
        cmd.append("tests/")

    # Add options
    if verbose:
        cmd.append("-v")
    else:
        cmd.append("--tb=short")

    if coverage:
        cmd.extend([
            "--cov=src",
            "--cov-report=html:htmlcov",
            "--cov-report=term-missing"
        ])

    cmd.extend([
        "--asyncio-mode=auto",
        "--disable-warnings"
    ])

    print(f"Running command: {' '.join(cmd)}")
    print("=" * 50)

    # Run tests
    result = subprocess.run(cmd, capture_output=False)

    return result.returncode


def run_specific_test(test_file):
    """Run a specific test file."""
    backend_dir = Path(__file__).parent
    os.chdir(backend_dir)

    cmd = ["python", "-m", "pytest", test_file, "-v", "--tb=short"]
    print(f"Running specific test: {' '.join(cmd)}")

    result = subprocess.run(cmd, capture_output=False)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="Run Eclipse Backend tests")
    parser.add_argument(
        "test_type",
        choices=["unit", "integration", "performance", "all"],
        default="all",
        nargs="?",
        help="Type of tests to run"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )
    parser.add_argument(
        "--coverage", "-c",
        action="store_true",
        help="Generate coverage report"
    )
    parser.add_argument(
        "--file", "-f",
        help="Run specific test file"
    )

    args = parser.parse_args()

    if args.file:
        exit_code = run_specific_test(args.file)
    else:
        exit_code = run_tests(args.test_type, args.verbose, args.coverage)

    if exit_code == 0:
        print("\n✅ All tests passed!")
    else:
        print(f"\n❌ Tests failed with exit code: {exit_code}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
