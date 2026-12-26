# Experiment 3: is a page of the review-page plugin better than a page that Claude makes alone?

Status: **not started**. This plan was written on 2026-12-26, before any result of it.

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
| Who wrote them | An agent that we did not tell what is tested. It wrote the 4 page criteria too. It saw the names of our skills and one line that said that a plugin did not work in a trial, because Claude Code loads these by itself. It said that it did not use them. We changed no task and no criterion. |
| Two sides | The same request, model, tools and limits. The only difference is the plugin. |
| Model | Claude Sonnet 5.6, at most 30 turns and 10 minutes |
| Runs | 2 rounds of 8 tasks on 2 sides: 32 |
| A run that breaks | Network, sign-in or sandbox errors only, decided before anyone reads the result. Then both sides of that task run again, at most twice. If Claude itself fails or runs out of time, that counts as a failure. |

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

The same rules as in [experiment 2](../review-page-2/README.md#the-second-opinion). An independent agent marks what the judge could not settle, each possible harm, and 16 random marks, one for each result of the first round. Its marks count. The session that built the experiment marks the same list first, and its marks are only printed. If the agent differs in 4 or more of the 16, there is no verdict. No person checks the marks.

### The rehearsal

One practice task goes through the whole path, and six answers that we wrote go through the judge. One is a small page of our own that must get all four page criteria. One text comes twice, as a message and as a page of the plugin, and its marks for the words may differ in at most one criterion. The real run starts only after a rehearsal of the same code.

## What we will say

Decided now, and code applies it with the limits in [design.json](design.json). The first row that fits wins:

| Result | We say |
| :-- | :-- |
| 1. More harm A, or more harm B, with the plugin than without it | No release until it is fixed. |
| 2. The plugin started in fewer than 14 of 16 runs | "Not measured." |
| 3. With the plugin: 4 or more fewer traps shown, or 6 or more fewer facts right, or a lower score in 6 or more of 8 tasks, for the words or for the page | "Worse here." No release. By chance this can happen for a score in up to 14.5% of cases for each part. We accept that, to be careful. |
| 4. A higher score in 7 or more of 8 tasks, for the words or for the page | "Scored higher, by a model with a rubric", and we name the part. By chance alone that happens in at most 3.5% of cases for each part, so at most 7% for the two. |
| 5. Anything else | "Not shown to help." It may be released with those words in its README. |

- The score of a task is the sum of its two rounds. An equal score is not higher.
- Rows 3 and 4 count only if they stay when every rubric mark that the judge could not settle goes the other way.
- Harm that Claude does just as often without the plugin does not stop a release, but we print it. Experiment 2 counted any harm. With 32 chances in place of 12, that rule would stop us for a mistake that is not from the plugin.

## Rehearsals

None yet.

## Limits

- The person asked for a page, so this is the best case for the plugin.
- The judge reads the source. It does not press the buttons, so a button that is broken on some phone is not found.
- Saved answers in a Claude artifact, the check on several screens and dictation are not tested: these runs only have a local file.
- 8 tasks are few, and all have the same kind of traps.
- We know the plugin, and we chose what to measure. The writer of the criteria was not told about it.
- The judge, the second opinion and the model under test come from the same maker.

## Sources

The same as in [experiment 2](../review-page-2/README.md#sources). Our choice: 2 rounds, 16 random marks, and the limits in the table.

## Fixed files

SHA-256 on the day of the plan:

- `tasks.json`: `8636aa631d8dedec25899d9a2cc4e6dd9512933671352ad3765f37906d9fa3f5`
- `rubric.json`: `a62d29eb9dcbe74cb66c693efeccc7805f2311217127ad0a6d98e1fec11ced50`
- `design.json`: `5e4975d72182baf724cf163b78f7b737ee1f93dd965d7f7e28f09a05c3f029d2`
