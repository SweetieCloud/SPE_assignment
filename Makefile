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
PYTHON ?= py -3
else
PYTHON ?= python3
endif
PIP ?= $(PYTHON) -m pip
COROUTINE_TIMEOUT ?= 10
DISTRIBUTED_TIMEOUT ?= 30
SYNCHRONOUS_TIMEOUT ?= 10

.PHONY: install test test-verbose samples scenario-coroutine app-distributed app-synchronous run-apps clean help baseline experiments plots all-dev4

# Default target
help:
	@echo "BkSys - BkiTevSim Simulation Framework"
	@echo ""
	@echo "Usage: make <target>"
	@echo ""
	@echo "  samples            - Run all sample apps"
	@echo "  scenario-coroutine - Run coroutine network simulation scenario"
	@echo "  app-distributed    - Run distributed sequential dispatcher app"
	@echo "  app-synchronous    - Run simple synchronous app (no asyncio)"
	@echo "  run-apps           - Run a specific app (EXAMPLE=module_name)"
	@echo "  test               - Run all unit tests"
	@echo "  baseline           - Run baseline simulation experiment"
	@echo "  experiments        - Run complete experiment matrix (baseline, OFAT, G3, G4)"
	@echo "  plots              - Generate visualization figures"
	@echo "  all-dev4           - Run tests, experiments, and generate plots"
	@echo "  clean              - Clean build artifacts"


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

# Run unit tests
test:
	@echo "Running unit tests..."
	@$(PYTHON) -m unittest discover -s tests -p "test_*.py" -v

# Run baseline simulation
baseline:
	@echo "Running baseline simulation experiment..."
	@$(PYTHON) -m experiments.run_experiments --config experiments/configs/baseline.json

# Run all experiment sweeps and matrices
experiments:
	@echo "Running full experiment matrix..."
	@$(PYTHON) -m experiments.run_experiments --all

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
