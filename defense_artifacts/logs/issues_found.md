# Issues found during automated checks

- `python scripts/train_proxy_score_model.py` initially failed with:
  - `ModuleNotFoundError: No module named 'src'`
- Root cause:
  - script did not add project root to `sys.path` before importing `src.simulator`.
- Minimal fix applied:
  - added:
    - `PROJECT_ROOT = Path(__file__).resolve().parents[1]`
    - `if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0, str(PROJECT_ROOT))`
- Re-run result:
  - command passed successfully.

No seed CSV files were modified during these fixes.
