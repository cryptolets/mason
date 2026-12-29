Read `/ro/kb/guide.md` first. Find sweep settings that let the existing kernel meet all task constraints. Keep the implementation unchanged.

Use `mason submit` to evaluate the sweep. Stop at the first submission with `"status": "ok"`. If no configuration qualifies, identify the limiting constraint and try settings that directly address it. If similar configurations keep failing, explore a different combination of settings while time permits.
