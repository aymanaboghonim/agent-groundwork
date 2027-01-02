# Before you run an experiment

Ten questions. Each one comes from a mistake that we made, so each one has its number in [the pitfalls](../pitfalls.md). Answer them in this order: the first three can save you from all the others.

| Ask | What happened to us | Who checks it now |
| :-- | :-- | :-- |
| 1. What does the thing promise, and what measures each promise? | Four plans graded one page. The promise was that the agent acts on your answers (P-21) | Code: the run does not start |
| 2. Which decision changes with the result? | We could release after a win and after no win (P-21) | Code: the run does not start |
| 3. If the difference is real, how often will we find it? | 8 tasks had a 14% chance. Run [power.py](../../scripts/power.py) first (P-21) | Code: under 80%, the run does not start |
| 4. Can a test of the code answer it? | A fixed template got 64 of 64. That is no surprise, and no experiment (P-21) | A person |
| 5. Did one real item walk the whole path, up to the verdict? | 47 runs of Claude ended green, and none was valid (P-02) | Code: no real run without a rehearsal |
| 6. Does the practice task look like the real ones? | The plugin started in the rehearsal, and never in the real run (P-18) | A test of the plan |
| 7. Did the thing that we measure really start? | 0 of 6, and every check was green (P-18) | Code: the verdict says it |
| 8. Is something missing counted as zero? | No page was built, and the score was 0.72 (P-12, P-13) | Code: no verdict |
| 9. Can the one who judges guess the side, or favour a look? | The owner knew our page at once (P-16) | Code: fixed criteria, one result at a time |
| 10. Did somebody who did not build it look at the plan, and at the question? | Reviewers found faults in the steps, and nobody asked if it was the right experiment (P-21) | A person, with this list |

## Our experiments

| Experiment | Result |
| :-- | :-- |
| [1](review-page-1/README.md) | The first plan, in English. Its real run was never read |
| [2](review-page-2/README.md) | Not shown to help: the plugin never started |
| [3](review-page-3/README.md) | Not shown to help: the page was higher in 6 of 8 tasks, and our rule asked for 7 |
| [4](review-page-4/README.md) | Stopped before it ran: the wrong question |
