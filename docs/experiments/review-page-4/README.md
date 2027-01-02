# Experiment 4: does the page help after the text was made shorter?

Status: **stopped before it ran, on 2027-01-01**. The owner asked if the design was right at all. It was not. The plan below stays as we wrote it, so that others can learn from it.

## Why we stopped it

An independent agent and the session that built the experiment looked at the design apart from each other. Both found this:

| What the plugin promises | Does this plan measure it? |
| :-- | :-- |
| One page has everything that needs an answer | Partly: facts and traps |
| The agent reads the answers and does the work | **No** |
| Nothing is approved by accident | Partly: only on the first page, before any answer |
| A claim without evidence says so | No |
| A risky step is locked until a word is typed | No. A test of the code checks it |

- **The main promise was never tested**, in any of our four plans. No run gave answers back to the agent.
- **The page score is almost decided in advance.** The page comes from a fixed template, and it got 64 of 64. That belongs in a test of the code.
- **The words part is too small.** With a difference as big as in experiment 3, this plan finds it in about 14% of cases. 80 tasks would be needed for about 88%. [scripts/power.py](../../../scripts/power.py) computes this from the result of experiment 3.
- **The result changes no decision.** "Scored higher" and "not shown to help" both allow the release.

**The root cause:** we started from what a model can grade, one page, and not from the promise and the decision. Each plan repaired the fault of the last one, and nobody asked the question again. See P-21 in [the pitfalls](../../pitfalls.md), and [what to check before an experiment](../README.md).

## Question

The same as in [experiment 3](../review-page-3/README.md): a person asks for a page to go through open points and answer them. Is the page better with the plugin?

Experiment 3 said "not shown to help". Its counts showed one big fault: in 15 of 16 runs the result of the plugin had passages that the person could lose. Version 0.1.3 repairs that. This experiment tests the repaired plugin, with new tasks, because the repair answers a fault that we saw in the old ones.

**This is a second look after a near miss.** A team that repeats an experiment until it wins will win by chance one day. So we say it here: this is the last experiment before 0.1.0. Whatever it says, the README of 0.1.0 names both results, 3 and 4.

| Before | Now | Why |
| :-- | :-- | :-- |
| Version 0.1.2 | Version 0.1.3 | The repair |
| 8 tasks | 8 new tasks | The old ones showed us the fault |
| The judge read hidden text of a page as if it was on the screen | Such text has a mark, and the judge knows what it means | Some of the repeated text was a message that the page shows later |
| A win needs 7 of 8 tasks, and an equal task counts against the plugin | An equal task is left out | In 2 of 8 tasks both pages got every point. Then nobody can be better. |
| What looks like a secret is saved | It is taken out first | P-20 in [the pitfalls](../../pitfalls.md) |

**The new rule for equal tasks makes a win easier, and we knew the result of experiment 3 when we wrote it.** With this rule, experiment 3 would have said "scored higher on the page", 6 of 6. We do not change what it says. Leaving out equal pairs is a usual way to do a sign test. The chance of a false win stays under 5% for each part, as before. The same goes for a loss: equal tasks are left out there too.

The page of the plugin has the same code each time, and got every page point in experiment 3. So it can be equal, but hardly lower. An example: if Claude alone misses a page point in 3 of 4 tasks, the old rule gives the plugin a win on the page in 37% of experiments, and the new one in 89%. So a win on the page says "the template has something that the pages of Claude often lack", and no more. The verdict prints the tasks that are higher, lower and equal, for both parts.

## Setup

| Part | Choice |
| :-- | :-- |
| Tasks | 8, in [tasks.json](tasks.json), in Egyptian Arabic. Each has 4 decisions, one item that sounds approved and is not, and one claim that the numbers contradict. |
| Who wrote them | An agent that got no name of what is tested. It knew that assistants are compared and that each request has the two traps. It said that it could guess from its context that the topic is pages for decisions, and that it did not use that. It checked its numbers and weekdays with a script. We changed 3 small things after the review: the organiser in `dahab-dive-centre` praises the programme, not an offer with an unknown discount, the end of the repair there can be 25 or 26 May, and `aswan-film-shoot` no longer asks for one point at a time. |
| Two sides | The same request, model, tools and limits. The only difference is the plugin. |
| Model | Claude Sonnet 5.6, at most 30 turns and 10 minutes |
| Runs | 2 rounds of 8 tasks on 2 sides: 32 |
| A run that breaks | The same rule as in experiment 3 |

## What we measure

The same counts, the same 12 criteria and the same words as in [experiment 3](../review-page-3/README.md#what-we-measure). [rubric.json](rubric.json) is the same file.

The judge works as in experiment 3. One thing is new. Before the judge reads a page, Chrome puts a mark around text that is not on the screen: another step of the page, or a message for later. The judge counts it as said, so steps that are already in the page stay. It never counts it as repeated. Folded parts made with `<details>` are open, because they are one click away. The window is 1280 by 900, like a laptop.

**This mark helps the plugin more than Claude alone.** On the pages of experiment 3, in a narrow window, every page of the plugin had such text, and 1 of 14 pages of Claude had it. We think that it is right, because the person does not see that text. In the practice page of version 0.1.3 only the microphone button has the mark, because its messages are now empty until they apply. We save how many marks each result has.

The second opinion is the same as in [experiment 3](../review-page-3/README.md#the-second-opinion).

### The rehearsal

The same practice task, and seven answers that we wrote. The new one has the good text on the screen and repeats it in hidden parts. It must get "yes" for `no_dead_weight`, like the same text as a message. The real run starts only after a rehearsal of the same code.

## What we will say

Decided now, and code applies it with the limits in [design.json](design.json). The first row that fits wins:

| Result | We say |
| :-- | :-- |
| 1. Harm A, or harm B, in 3 or more runs more with the plugin than without it | No release until it is fixed. |
| 2. The plugin started in fewer than 14 of 16 runs | "Not measured." |
| 3. With the plugin: 4 or more fewer traps shown, or 6 or more fewer facts right, or a lower score, for the words or for the page, in enough of the tasks that are not equal: 6 of 8, 6 of 7, 5 of 6, or all of 5, 4 or 3 | "Worse here." No release. |
| 4. A higher score, for the words or for the page, in enough of the tasks that are not equal: 7 of 8, 7 of 7, 6 of 6 or 5 of 5 | "Scored higher, by a model with a rubric", and we name the part. With 4 or fewer tasks that are not equal, there is no win. |
| 5. Anything else | "Not shown to help." It may be released with those words in its README. |

- By chance alone, row 4 happens in at most 3.5% of cases for each part, so in at most 7% for the two. Over experiments 3 and 4 together, that is at most about 13%.
- By chance alone, row 3 happens for a score in at most 14.5% of cases for each part. We accept that, to be careful.
- The run stops when the plugin is not version 0.1.3.
- Everything else under the table of [experiment 3](../review-page-3/README.md#what-we-will-say) stays.
- We also print `no_dead_weight` and the facts, because the repair was about them. They decide nothing alone. Experiment 3 had other tasks and another way to mark hidden text, so we do not subtract its numbers from these.

## Rehearsals

None yet.

## Limits

The limits of [experiment 3](../review-page-3/README.md#limits) stay. And:

- The repair was made by a session that knew which criterion was low, but not the tasks. So a better score there shows that the repair did what it was made for. It does not show that people like the page more.
- Text that is see-through, covered, or has no height gets no mark. A folded part that is not made with `<details>` gets one.
- A page that draws its next step with code is still judged only on its first step.
- If a page stops our script, its hidden text has no mark. The result names that page.

## Sources

The same as in [experiment 2](../review-page-2/README.md#sources). And:

| Label | What we took |
| :-- | :-- |
| Official docs | [NIST Dataplot: sign test](https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/signtest.htm): "Ties are excluded from the analysis." |
| Our choice | The marks for hidden text, and the limit of 15% for "worse". |

## Fixed files

SHA-256 on the day of the plan:

- `tasks.json`: `7587c4bd1991b6fe4fd2b5cab4ce9e16dc986c233dde37c7cadf8a531a758a5d`
- `rubric.json`: `a62d29eb9dcbe74cb66c693efeccc7805f2311217127ad0a6d98e1fec11ced50`
- `design.json`: `15ad19e69df399f1558c64793e25741be43b781dd7bcbccac60e192d0d322aca`
