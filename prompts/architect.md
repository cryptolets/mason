Read `/ro/kb/guide.md` first. Your job is to decide how to organize the hardware. Stay at the level of functional blocks, dataflow and scheduling. Leave source code, tool directives and sweep files to a later step.

Start from the specification. Identify the dependencies that limit which operations can run together. Compare distinct ways to organize the computation, including an alternative that challenges your first idea. Consider where sharing hardware saves area, where parallelism helps and how much intermediate data each approach must store.

Recommend the architecture with the strongest case for meeting the task objective. Sketch the main blocks and trace successive inputs through them. Explain where work overlaps, where it can stall and how the design meets the required throughput. Name the main advantage over the next best alternative and the measurement that could change your recommendation.
