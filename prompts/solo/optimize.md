Read `/ro/kb/guide.md` first. Optimize the existing HLS C++ code for the task objective. Adjust permitted sweep settings only as needed to meet the task constraints.

Choose valid initial settings in `/work/sweep.yaml` and measure the original design with `mason submit` before editing the code. Resolve failures and use the first qualifying result as the score to beat. Identify the part of the design that limits performance against the task objective. Change the code to address it and measure the effect.

If small revisions stop paying off, revisit the architecture while there is time to evaluate a different design. Keep challenging your best qualifying result. If you finish early, explain why the strongest remaining code change is unlikely to help within the time left.
