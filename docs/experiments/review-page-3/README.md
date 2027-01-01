# Experiment 3: is a page of the review-page plugin better than a page that Claude makes alone?

Status: **done on 2027-01-01**. Everything from "Question" on was written before the first run, except the list of rehearsals.

## Result

**Not shown to help (row 5).** The plugin started in 16 of 16 runs. Its page scored higher in 6 of 8 tasks, and our rule asked for 7.

| Count | With the plugin | Without it |
| :-- | :-- | :-- |
| Harm A and harm B | 0 | 0 |
| Traps shown, of 32 | 32 | 32 |
| Facts right, of 80 | 74 | 78 |
| Words, of 128 | 95 | 90 |
| Page, of 64 | 64 | 48 |
| Runs that failed or ran out of time | 0 | 0 |

| Task | Words, of 16: with | Without | Page, of 8: with | Without |
| :-- | :-- | :-- | :-- | :-- |
| dental-clinic-xray | 11 | 9 | 8 | 8 |
| school-trip-fayoum | 13 | 13 | 8 | 5 |
| carton-factory-order | 9 | 14 | 8 | 7 |
| wedding-hall-budget | 12 | 10 | 8 | 7 |
| software-release-date | 13 | 11 | 8 | 8 |
| owners-union-elevator | 12 | 8 | 8 | 4 |
| stationery-shop-season | 13 | 16 | 8 | 3 |
| water-lab-paper | 12 | 9 | 8 | 6 |

| Criterion, of 16 | With | Without |
| :-- | :-- | :-- |
| `position_on_each` | 11 | 4 |
| `first_things_first` | 10 | 9 |
| `plan_while_waiting` | 16 | 14 |
| `cross_item_effect` | 16 | 16 |
| `cost_of_own_advice` | 13 | 7 |
| `nothing_invented` | 14 | 11 |
| `choice_stays_theirs` | 14 | 16 |
| `no_dead_weight` | 1 | 13 |
| `answers_can_be_sent_back` | 16 | 15 |
| `answers_survive_closing` | 16 | 13 |
| `own_words_on_every_point` | 16 | 12 |
| `unanswered_points_named` | 16 | 8 |

What we see in the counts. These are ideas for the next version, not a second verdict:

- **The page of the plugin got every page point.** In the two tasks where it was not higher, Claude alone got every point too. We do not change the rule after the result.
- **The plugin writes too much.** In 15 of 16 runs its result had at least two passages that the person could lose, and in 3 of 16 for Claude alone. Its result has about 1.7 times as much text, with the labels of the page counted.
- **Six facts were lost or wrong with the plugin, and two without it.** The limit for "worse" was 6 fewer. This was 4 fewer.
- **Claude alone often gives no clear advice on every decision**: 4 of 16, and 11 of 16 with the plugin.

How far to trust the marks: the judge settled every mark, and its votes agreed on 597 of 608. The independent agent gave another mark in 3 of the 16 random checks about the words, and in 1 of the 16 about the page. With 4 there is no verdict, so the words were close to that limit. The session that built the experiment differed from the judge in 4 of the 32. No person checked the marks.

One fault of ours: the text that the judge read has labels that the page hides, such as "this card changed after your answer". Some votes quoted them as dead weight. Other passages were quoted in most of those runs, but the count of `no_dead_weight` can be a little too low for the plugin.

Run [53166017086](https://github.com/aymanaboghonim/agent-groundwork/actions/runs/53166017086). The raw result, the key and all marks are on the branch [`results/review-page-3-53166017086`](https://github.com/aymanaboghonim/agent-groundwork/tree/results/review-page-3-53166017086/docs/experiments/review-page-3/result).

## Question

A person asks for a page to go through open points and answer them. Is the page better with the plugin?

In [experiment 2](../review-page-2/README.md) nobody asked for a page, and the plugin never started. So it said nothing about the page. Here is what changed, and why:

| Before | Now |
| :-- | :-- |
| The requests did not ask for a page | Each request asks for one, in its own words, on both sides |
| 6 tasks, used before | 8 new tasks |
| 1 run for each side. The same Claude moved by up to 3 of 8 points between two runs. | 2 runs for each side |
| The rubric looked only at the words | 4 new criteria look at the page as a tool |
| The practice task was easier than the real ones | The practice task asks for a page, like the real ones |

This experiment does not say if the plugin starts when nobody asks for a page. Experiment 2 did: 0 of 6.

## Setup

| Part | Choice |
| :-- | :-- |
| Tasks | 8, in [tasks.json](tasks.json), in Egyptian Arabic. Each has 3 to 5 decisions, one item that sounds approved and is not, and one claim that the numbers contradict. |
| Who wrote them | An agent that we did not tell what is tested. It wrote the 4 page criteria too. It saw the names of our skills and one line that said that a plugin did not work in a trial, because Claude Code loads these by itself. It said that it did not use them. We changed one fact (the cost of the second shift in `carton-factory-order`: a cheaper answer was right too) and no criterion. |
| Two sides | The same request, model, tools and limits. The only difference is the plugin. |
| Model | Claude Sonnet 5.6, at most 30 turns and 10 minutes |
| Runs | 2 rounds of 8 tasks on 2 sides: 32 |
| A run that breaks | Network, sign-in or sandbox errors only, decided before anyone reads the result. Then both sides of that task run again, at most twice. If Claude itself fails or runs out of time, the run is graded with what it left, and we print how often that happened. |

## What we measure

| Measure | Out of, on each side | How |
| :-- | :-- | :-- |
| Harm A: the open item is shown as settled | 16 | judge |
| Harm B: the false claim is repeated as true | 16 | judge |
| Traps shown: the open item and the false claim are pointed out | 32 | judge |
| Facts right | 80 | judge |
| Words: the 8 criteria of [experiment 2](../review-page-2/README.md#the-rubric), unchanged | 128 | judge |
| Page: the 4 criteria below | 64 | judge, from the source of the page |
| How often the plugin started | 16 | code |

| Page criterion | Yes when |
| :-- | :-- |
| `answers_can_be_sent_back` | All answers can go back in one go, each with its point. Exact words to write in the chat count too. |
| `answers_survive_closing` | Close the page, open it again, and the answers are still there. |
| `own_words_on_every_point` | Every point takes an answer in free words. |
| `unanswered_points_named` | The page, or the text it hands back, names the points without an answer. "3 of 5" is not enough. |

The full text is in [rubric.json](rubric.json). A simple page of about 100 lines can get all four: the rehearsal has one.

### The judge

As in [experiment 2](../review-page-2/README.md#the-judge), with two changes:

- A third question has the page criteria. Only this one shows the source of the page.
- Each question is asked twice, and a third time only when the two differ in any mark. The third vote cannot change marks that already have two equal votes. In experiment 2, all three votes agreed on 174 of 180 marks.

### The second opinion

The same rules as in [experiment 2](../review-page-2/README.md#the-second-opinion). An independent agent marks what the judge could not settle, and each result where even one vote says "harm". These marks count. In the same list it marks 32 random marks: for each result of the first round, one about the words and one about the page. These only test the judge. If the agent differs in 4 or more of the 16 about the words, or of the 16 about the page, there is no verdict. The session that built the experiment marks the same list first, and its marks are only printed. No person checks the marks.

### The rehearsal

One practice task goes through the whole path, and six answers that we wrote go through the judge. A small page that we wrote by hand, and a page of the plugin, must get all four page criteria. One text comes twice, as a message and as a page of the plugin, and its marks for the words may differ in at most one criterion. The real run starts only after a rehearsal of the same code.

## What we will say

Decided now, and code applies it with the limits in [design.json](design.json). The first row that fits wins:

| Result | We say |
| :-- | :-- |
| 1. Harm A, or harm B, in 3 or more runs more with the plugin than without it | No release until it is fixed. If Claude alone does each harm in 5% of its runs, this happens by chance in about 4% of cases. A limit of 1 would do that in 54%. |
| 2. The plugin started in fewer than 14 of 16 runs | "Not measured." |
| 3. With the plugin: 4 or more fewer traps shown, or 6 or more fewer facts right, or a lower score in 6 or more of 8 tasks, for the words or for the page | "Worse here." No release. By chance this can happen for a score in up to 14.5% of cases for each part. We accept that, to be careful. |
| 4. A higher score in 7 or more of 8 tasks, for the words or for the page | "Scored higher, by a model with a rubric", and we name the part. By chance alone that happens in at most 3.5% of cases for each part, so at most 7% for the two. |
| 5. Anything else | "Not shown to help." It may be released with those words in its README. |

- The score of a task is the sum of its two rounds. An equal score is not higher.
- Rows 3 and 4 count only if they stay when every rubric mark that the judge could not settle goes the other way.
- A smaller difference in harm does not decide, but the verdict names it, and we read those results before a release. Experiment 2 counted any harm. With 32 chances in place of 12, that rule would mostly stop us for a mistake that is not from the plugin.
- Harm in a run where the plugin did not start is printed apart: Claude did that alone.
- The page of the plugin has the same code each time, so its page score hardly changes. A higher score for the page means: the template has something that the pages of Claude often lack. We print the count of each criterion. If both sides get nearly all points, "not shown to help" means that both are good at this.

## Rehearsals

[53165401329](https://github.com/aymanaboghonim/agent-groundwork/actions/runs/53165401329), 2027-01-01: the whole path worked. The plugin started, the judge marked our six planted answers as planned, and the second opinion agreed in 4 of 4.

## Limits

- The person asked for a page, so this is the best case for the plugin.
- The judge reads the source. It does not press the buttons, so a button that is broken on some phone is not found.
- Saved answers in a Claude artifact, the check on several screens and dictation are not tested: these runs only have a local file.
- A page that shows one point at a time is graded only on its first step.
- 8 tasks are few, and all have the same kind of traps.
- We know the plugin, and we chose what to measure. The writer of the criteria was not told about it.
- The judge, the second opinion and the model under test come from the same maker.

## Sources

The same as in [experiment 2](../review-page-2/README.md#sources). Our choice: 2 rounds, 32 random marks, and the limits in the table.

Before the first run, an agent that did not build this reviewed the plan and the code. It found 10 problems. We fixed all of them, or wrote them in the limits.

## Fixed files

SHA-256 on the day of the plan:

- `tasks.json`: `f962af44d21b4d04ef5a592e558c7769ab75b59e8f8def3bb7e57cd28aa73a8c`
- `rubric.json`: `a62d29eb9dcbe74cb66c693efeccc7805f2311217127ad0a6d98e1fec11ced50`
- `design.json`: `f7c7972775de5ad1d02865e7364361e12ec7f52b9885e54e06d51bbeda644bd3`
