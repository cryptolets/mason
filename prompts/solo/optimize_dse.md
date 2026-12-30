Read `/ro/kb/guide.md` first. Optimize both the existing HLS C++ code and the permitted sweep settings for the task objective.

Choose valid initial settings in `/work/sweep.yaml` and measure the original design with `mason submit` before editing the code. Resolve failures and treat the first design that meets all constraints as the score to beat. Use the measurements to decide whether the largest gain is likely to come from the architecture, the settings or both.

Pursue improvements across submissions. If tuning stalls, challenge the architecture while there is time to evaluate an alternative. Revisit the settings after each architectural change and compare the results with your best qualifying design. If you finish early, explain why the strongest remaining idea is unlikely to help within the time left.
