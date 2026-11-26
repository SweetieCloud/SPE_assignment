# Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM
#
# BKsyspeEvsim release
# Source Code License Grant: The authors hereby grant to Licensee
# personal permission to use and modify the Licensed Source Code
# for the sole purpose of studying while attending the course CO3007.
#
# Makefile for BkSys - BkiTevSim Simulation Framework
#

ifeq ($(OS),Windows_NT)
PYTHON ?= python
else
PYTHON ?= python3
endif
PIP ?= $(PYTHON) -m pip
COROUTINE_TIMEOUT ?= 10
DISTRIBUTED_TIMEOUT ?= 30
SYNCHRONOUS_TIMEOUT ?= 10

.PHONY: install test test-verbose verification samples scenario-coroutine app-distributed app-synchronous run-apps clean help baseline experiments plots all-dev4

# Default target
help:
	@echo "BkSys - BkiTevSim Simulation Framework"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "  install            - Install optional packages (pytest, matplotlib)"
	@echo "  samples            - Run all sample apps"
	@echo "  scenario-coroutine - Run coroutine network simulation scenario"
	@echo "  app-distributed    - Run distributed sequential dispatcher app"
	@echo "  app-synchronous    - Run simple synchronous app (no asyncio)"
	@echo "  run-apps           - Run a specific app (EXAMPLE=module_name)"
	@echo "  test               - Run all unit and integration tests"
	@echo "  verification       - Run G1 single-queue and Jackson verification (--long)"
	@echo "  baseline           - Run baseline simulation experiment"
	@echo "  experiments        - Run complete experiment matrix (baseline, OFAT, G3, G4)"
	@echo "  plots              - Generate visualization figures"
	@echo "  all-dev4           - Run tests, experiments, and generate plots"
	@echo "  clean              - Clean build artifacts"


# Install optional dependencies
install:
	@$(PIP) install -r requirements.txt

# Run samples
samples: scenario-coroutine app-distributed app-synchronous

# Run coroutine event loop example (network simulation)
scenario-coroutine:
	@echo "Running coroutine network simulation example..."
	@$(PYTHON) -c "import subprocess,sys; result=subprocess.run([sys.executable,'-m','scenarios.coroutine_network_sim'], timeout=$(COROUTINE_TIMEOUT)); sys.exit(result.returncode)"

# Run distributed sequential dispatcher app
app-distributed:
	@echo "Running distributed sequential dispatcher app..."
	@$(PYTHON) -c "import subprocess,sys; result=subprocess.run([sys.executable,'-m','apps.distributed_sequential_app'], timeout=$(DISTRIBUTED_TIMEOUT)); sys.exit(result.returncode)"

# Run simple synchronous app (no asyncio)
app-synchronous:
	@echo "Running simple synchronous app..."
	@$(PYTHON) -c "import subprocess,sys; result=subprocess.run([sys.executable,'-m','apps.synchronous_sequential_app'], timeout=$(SYNCHRONOUS_TIMEOUT)); sys.exit(result.returncode)"

# Run a specific example by module name (e.g., make run-apps EXAMPLE=coroutine_network_sim)
run-apps:
ifeq ($(strip $(EXAMPLE)),)
	$(error Usage: make run-apps EXAMPLE=<module_name>)
else
	@echo "Running example: $(EXAMPLE)..."
	@$(PYTHON) -m $(EXAMPLE)
endif

# Run unit and integration tests (uses pytest if installed, else stdlib unittest suites)
test:
	@echo "Running unit and integration tests..."
	@$(PYTHON) -c "import importlib.util, subprocess, sys; cmd = [sys.executable, '-m', 'pytest', '-v'] if importlib.util.find_spec('pytest') else [sys.executable, '-m', 'unittest', 'tests.test_network', 'tests.test_metrics', 'tests.test_workloads', 'tests.test_theory_crosscheck', '-v']; sys.exit(subprocess.call(cmd))"

# Run G1 single-queue & Jackson verification
verification:
	@echo "Running G1 verification (--long)..."
	@$(PYTHON) -m experiments.verification --long

# Run baseline simulation
baseline:
	@echo "Running baseline simulation experiment..."
	@$(PYTHON) -m experiments.run_experiments --config experiments/configs/baseline.json --output-dir results/baseline

# Run all experiment sweeps and matrices
experiments:
	@echo "Running full experiment matrix..."
	@$(PYTHON) -m experiments.run_experiments --all
	@$(PYTHON) -m experiments.run_experiments --config-dir experiments/configs/g2_peak --output-dir results/g2_peak

# Generate visualization plots
plots:
	@echo "Generating visualization figures..."
	@$(PYTHON) -m experiments.plots

# Run full Dev 4 workflow
all-dev4: test experiments plots
	@echo "Dev 4 workflow completed successfully."


# Clean build artifacts
clean:
	@$(PYTHON) -c "from pathlib import Path; import shutil; [shutil.rmtree(path) for path in Path('.').rglob('__pycache__') if path.is_dir() and not path.is_symlink()]; [path.unlink() for path in Path('.').rglob('*.pyc') if path.is_file()]; shutil.rmtree('.pytest_cache', ignore_errors=True)"
