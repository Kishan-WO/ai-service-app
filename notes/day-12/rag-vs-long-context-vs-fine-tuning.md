# RAG, long context or fine-tuning: which one, and when

All three try to make a model answer better. They change different things.

| | What I do | What changes |
|---|---|---|
| **RAG** | search my documents for each question and send only the best pieces | what the model **reads** for this question |
| **Long context** | send all the documents with every question | what the model **reads**: everything |
| **Fine-tuning** | train the model further on many examples | the **model** itself |

A simple way to remember it, with an exam:
- **RAG:** an open-book exam where someone hands me the 5 most useful paragraphs.
- **Long context:** an open-book exam where I get the whole book for every question.
- **Fine-tuning:** practice before the exam, so that I answer in the right way. It is not a good way to memorise a book that keeps changing.

## What I have tested, and what I have not
In this project I **built and tried only RAG** (`POST /ask`). I did **not** try long context or fine-tuning. What I say about those two is from learning about them, not from my own measurements.

## RAG
**How it works here:** rewrite a follow-up question so it makes sense alone → turn it into a vector → find the 5 closest chunks of **this tenant** → number them → ask the model to answer only from them, with `[n]` after what it uses.

**Good when**
- the documents are **large** or **change often**: a changed file is ingested again, and the model stays the same;
- I need **citations**: I know which chunks were sent, so I can show the sources and check the numbers;
- there is **access control**: the search filters by tenant, so another tenant's text is never sent.

**What can go wrong**
- **Search can miss the text.** Then the model never sees it. On Day 11, a table was cut into 3 chunks and the first 5 search results had **none** of its rows, for both of my two test tables.
- **Search can return half.** With the first 10 results I got 5 of 7 rows of one table, and 8 of 22 of the other.
- It has more parts: parsing, cleaning, chunking, embedding, search and the prompt. A mistake early on spoils everything after it.

**Limits of what I saw**
- 5 of 5 questions with no answer in my documents got "I don't know", and 2 of 2 answerable control questions were answered. That is **one run each** with one model.
- A valid citation number only proves that the source **was sent**. It does not prove the source supports the sentence.

## Long context
**Good when**
- the documents are **small** and **rarely change**, and they fit in the model's context window with room for the question and the answer;
- the question needs **many parts together**, such as "compare every section" or reading a whole long table.

**For:** there is no chunking, embedding or search, so search cannot miss anything. A model can still overlook something in a very long input.

**Against**
- Every question pays for **all** the text, and a longer input usually takes longer to read.
- **Prompt caching** can make the repeated part cheaper and sometimes faster. It depends on the provider: how long the cache lives, the smallest size, and the price. I have not measured it.
- I must still choose **which** documents a user may see before I send them. A rule in the prompt is not access control.
- Citations are possible, but if I want page numbers or IDs I still have to label the parts of the text myself.

**My corpus, in numbers**
| | Input tokens |
|---|---|
| All 4,683 chunks of `Day 11 Corpus` (billed by Jina when I embedded them; chunks overlap a little) | about **1.40 million** |
| One `/ask` model call, average of the 7 calls of task 3 (10,874 input tokens) | about **1,550** |

So sending everything would be roughly **900 times** more input for each question. This is only a rough comparison: Jina and the chat model count tokens differently, and the 1,550 is from short questions without history. I did not check whether my model's window can hold 1.40 million tokens, and I did not send it.

For this corpus I would use RAG. For something like one 20-page policy that rarely changes, I would first try long context, because it is much less to build.

## Fine-tuning
**Good when** I want to change **how** the model behaves, again and again:
- a fixed output format,
- a certain tone or style,
- a narrow task, such as sorting messages into my own categories, perhaps with a smaller and cheaper model.

**Not a good fit for knowledge that changes**
- A changed fact would need new training examples and another training run.
- The model cannot show which document a fact came from.
- It is not a reliable way to store facts: it can still make them up.
- Removing a fact is hard, and one model trained on several tenants' data could show one tenant's text to another.

**Before fine-tuning**, I would try a clearer prompt, a few examples in the prompt, and a structured output schema. I would need a set of test examples, so that I can show the fine-tuned model is really better than that.

## Which one do I pick?
| My problem | Try first |
|---|---|
| The model does not know my documents, and they are large or change | RAG |
| The model does not know my documents, and they are small and stable | long context (with caching if the provider has it) |
| I need sources for each answer, and different users may see different documents | RAG |
| One question needs a whole document at once | long context for that document |
| The facts are right but the format or tone is wrong | a better prompt first, then fine-tuning |

Questions to ask in order:
1. **Is something missing from what the model knows, or is it behaving the wrong way?** Missing knowledge → give it the text (RAG or long context). Wrong behaviour → prompt, then fine-tuning.
2. **Does all the text fit, and is the cost for each question acceptable?** Yes → long context may be enough.
3. **Does the text change often, or need per-user access?** Yes → RAG.

## They can be combined
- **RAG, then more context:** search finds the right place, then I send the whole section or the whole document instead of one chunk. This is one possible fix for my broken table (parent-child retrieval). I have **not tested** it yet.
- **Fine-tuning with RAG:** the facts come from search, and fine-tuning only shapes the answer.
