.PHONY: test eval-test

test:
	pytest -q

eval-test:
	@if git ls-files --error-unmatch results/test_run.lock >/dev/null 2>&1; then \
		echo "ERROR: results/test_run.lock is already committed; test split is locked."; \
		exit 1; \
	fi
	@mkdir -p results
	@echo "Running locked test-split evaluation..."
	@date -u +"%Y-%m-%dT%H:%M:%SZ" > results/test_run.lock
	@echo "Wrote results/test_run.lock (commit this file after a valid test-split run)."