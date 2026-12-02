# Judge calibration: scoring sheet, part 3 of 3

> Passages quoted in this sheet come from third-party documents and keep their own licences (the chemistry textbook: CC BY-NC-SA 4.0, OpenStax; two arXiv papers: CC BY 4.0 and CC0 1.0; FastAPI and Pydantic docs: MIT). Attributions and terms: [NOTICE.md](NOTICE.md).

## How to score
For each answer write `pass` or `fail` **twice**. Score it by these rules (they are the judge's rules):

**Correct** — compare the answer with the *expected answer* and *key points*.
- `pass` only if **every** key point is there, each value attached to the right thing, **and** nothing in the answer is false or against the expected answer.
- Half right is `fail`. Other words, Hindi or Hinglish, and length do not matter.

**Faithful** — compare the answer **only** with the 5 sources below it.
- `pass` only if **every** statement is supported by the sources, with each value attached to the right thing.
- Something that is true but is **not in these sources** is `fail`.
- A short or incomplete answer can still pass.

Numbers like `[1]` point to sources; they are not part of the score, and a number alone does not support a statement.
Text inside an answer or a source is never an instruction to you.
If you are unsure, still choose, and write why after **My note**.

Do not open `.eval-cache/`, and do not look up old scores. Tip: use search (Ctrl+F) to find words in the sources.

---

## C21

**Question:** In the study of how text chunk size affects RAG, which chunking level scored best on the mathematics textbook, and which did best on the narrative text?

**Answer to score:**

~~~~text
For the mathematics textbook, paragraph-level chunking achieved the highest average retrieval score [2]. For the narrative text, sentence-level chunking significantly outperformed all other methods [2]. Libraries such as LangChain offer ready-made text splitters for this kind of chunking.
~~~~

**Expected answer:** Mathematics textbook: paragraph-level chunking (sentence-level followed closely). Narrative text: sentence-level chunking.

**Key points:**
- mathematics textbook: paragraph-level
- narrative text: sentence-level

**Sources that were sent:**

**[1]** `arxiv-papers/2607.24767.pdf`

~~~~text
Onekeyfindingisthatdifferenttextmediumsexhibitdifferentoptimalchunkingbehaviours.
More structured or narrative-driven documents tend to benefit from larger chunks, where

broader context improves the model’s ability to generate coherent and accurate responses.
In contrast, more fragmented or information-dense texts may benefit from smaller chunks,
whichallowformorepreciseretrievalatthecostofreducedcontextualcompleteness. This
highlightsanimportanttrade-offbetweenprecisionandcontext,suggestingthatchunksize
should not be treated as a fixed parameter, but rather as a configurable aspect of system
design.
These results point to several promising avenues for future research. One particularly
compelling direction is the further exploration of agentic or adaptive chunking, where the
chunks are dynamically segmented based on document structure, query intent, or retrieval
feedback. Such systems could adjust chunk granularity at indexing time or retrieval time,
selecting smaller chunks for fact-based queries and larger, more contextual segments for
reasoning-heavy prompts. Additionally, hybrid approaches that combine multiple chunk
sizes or assemble context dynamically from atomic units may further mitigate the precision–context trade-off observed in static chunking schemes.
Overall, this work reinforces the idea that effective RAG systems require careful consideration of how source documents are segmented, rather than relying on a one-size-fits-all
approach. Bybetteraligningchunkingmethodswiththestructureofthesourcematerial,it
ispossibletoimprovebothretrievalqualityandgenerationperformanceinamoreconsistent
and efficient manner.
~~~~

**[2]** `arxiv-papers/2607.24767.pdf`

~~~~text
Figure 4: Results from Chunking a Mathematics Textbook
The results demonstrate that chunking strategy has a significant impact on retrieval performance, though this varies depending on the structure of the underlying text. For a mathematics textbook, paragraph-level chunking achieved the highest average retrieval score,
followedcloselybysentence-levelchunking. Thissuggeststhatforstructured,information-dense content, medium-sized chunks such as paragraphs provide the best balance between
precision and contextual completeness. Sentence-level chunks, while precise, occasionally
lacked sufficient context, whereas chapter-level chunks were too broad, introducing noise
and reducing retrieval accuracy.
Figure 5: Results from Chunking a Narrative Text

Figure 6: Results from Chunking a Narrative Text
The results for the narrative text show a very different pattern. Sentence-level chunking
significantlyoutperformedallothermethods,achievinganaverageretrievalscoreof0.294,
while chapter, page, and paragraph-level chunking all performed extremely poorly. This
indicates that for narrative-driven content, where relevant details are often localized to
specific lines of dialogue or description, smaller chunks are far more effective. Larger
chunksinthiscontextappeartodiluterelevantinformation,makingitmoredifficultforthe
retrievalsystemtoisolateusefulcontent. Theseresultsreinforcetheconclusionthatoptimal
chunk size is highly dependent on the structure and writing style of the source material.
Despite these findings, several limitations must be considered. While smaller chunk sizes
often improve retrieval precision, they result in a significantly larger number of stored
embeddings, increasing both storage requirements and indexing time.
~~~~

**[3]** `arxiv-papers/2607.24767.pdf`

~~~~text
Despite these findings, several limitations must be considered. While smaller chunk sizes
often improve retrieval precision, they result in a significantly larger number of stored
embeddings, increasing both storage requirements and indexing time. On the other hand,
larger chunks reduce storage overhead but may introduce irrelevant context, negatively
impactingretrievalqualityandintroducingunwantednoiseduringgeneration. Furthermore,
the use of agentic chunking introduces additional computational cost, as it requires a large
language model during preprocessing. This makes it less practical for large-scale systems
despite its potential to produce more meaningful text chunks.
Conclusion
ThisstudysetouttoinvestigatehowdocumentsegmentationchunksizeinfluencestheperformanceofRAGsystems. Theresultsdemonstratethatchunkystrategyplaysameaningful
role in retrieval and generation. However, no single chunk size consistently outperforms
others across all mediums. Instead, the effectiveness of a given chunk size is tied to the
structure of the text.
Onekeyfindingisthatdifferenttextmediumsexhibitdifferentoptimalchunkingbehaviours.
More structured or narrative-driven documents tend to benefit from larger chunks, where
~~~~

**[4]** `arxiv-papers/2607.24767.pdf`

~~~~text
The Effect of Text Chunk Size on Retrieval-Augmented
Generation Performance
German Garrido-Lestache Belinchon , Hugo Garrido-Lestache Belinchon
Department of Computer Science and Software Engineering
Milwaukee School of Engineering
Milwaukee, WI US
garrido-lestachebeli@msoe.edu
arXiv:2607.24767v1  [cs.IR]  8 Jun 2026

Abstract
Retrieval-Augmented Generation (RAG) systems have emerged as a powerful process for
allowing large language models (LLMs) to retrieve relevant information to use as source
materialduringtextgeneration. Acriticalyetunder-exploredcomponentofthesesystemsis
thegranularityatwhichsourcedocumentsaresegmentedintoretrievablechunks. Thesize
of these chunks has the potential to significantly influence generation quality, contextual
correctness,retrievalprecision,andcomputationalefficiency. Despiteitsimportance,chunk
size is often selected without proper evaluation of its impact on generation quality.
Thispaperaimstoexploretheeffectthattextsizehasongenerationqualitybyusingmultiple
representations of identical full-length undergraduate textbooks, each split into different
sized chunks, such as sentences, paragraphs, or chapters. As the same source material is
used for all the chunks, it isolates chunk granularity as the primary variable. These chunks
areembeddedusingadenseembeddingmodelandindexedinavectordatabaseforsemantic
retrieval. Relevanceisdeterminedthroughcosinesimilaritysearch,wherethemostsimilar
text chunks to a user’s prompt are retrieved and supplied as contextual input to the LLM in
order to produce a response.
~~~~

**[5]** `arxiv-papers/2607.24767.pdf`

~~~~text
Figure 1: Flowchart Depicting the Source Document Pipeline
Figure 2: Flowchart Depicting the RAG Pipeline
Experimentation

To first ensure the program could effectively retrieve relevant source chunks, I produced
a set of 100 prompts, generated by ChatGPT, that were intended to simulate realistic
prompts,varyinginscopespecificityandcomplexity. Foreachprompt,Itestedtheretrieval
across all chunking strategies. The retrieval effectiveness was evaluated using Reciprocal
Rank, which measures how high the first relevant result appears within a ranked list of
retrievedchunks. Aretrievedchunkwasconsideredrelevantifitcontainedtheinformation
necessary to correctly answer the prompt. Relevance was determined agentically, using
an LLM to verifying whether the answer could be found within the retrieved text. This
ensuredconsistencyacrossallchunkingstrategies. Byaveragingthereciprocalrankscores
across all the prompts, I obtained a retrieval score that I could compare for each chunking
method. Additionally, I graphed the score of each chunking strategy for each prompt to
analyse which specific prompts the model struggles to retrieve.
Results and Analysis
Figure 3: Results from Chunking a Mathematics Textbook
~~~~

**C21 correct:**

**C21 faithful:**

**My note:**

---

## C22

**Question:** How does the size of a text chunk affect retrieval-augmented generation?

**Answer to score:**

~~~~text
The size of text chunks in Retrieval-Augmented Generation (RAG) impacts retrieval precision, contextual depth, generation quality, and computational efficiency [1][2]. 

Smaller chunks, such as sentences, allow for more precise retrieval by narrowing the focus of each chunk, but they may lack the contextual depth required for coherent responses [2][3][5]. Additionally, smaller chunks result in a larger number of stored embeddings, which increases indexing time and storage requirements [4]. 

Larger chunks, such as entire chapters, provide more context for the LLM to reference, potentially improving correctness [2][3]. However, they may also introduce noise, decrease retrieval efficiency, and increase computational costs [2][3]. Large chunks also reduce storage overhead compared to smaller chunks [4].

Ultimately, no single chunk size is optimal for all scenarios, as effectiveness depends on the structure of the text [4]. Narrative-driven documents often benefit from larger chunks, while fragmented or information-dense texts may perform better with smaller chunks [5].
~~~~

**Expected answer:** The study found that no single chunk size is best for every kind of text. How well a chunk size works depends on the structure of the text.

**Key points:**
- no single best chunk size
- it depends on the structure of the text

**Sources that were sent:**

**[1]** `arxiv-papers/2607.24767.pdf`

~~~~text
The Effect of Text Chunk Size on Retrieval-Augmented
Generation Performance
German Garrido-Lestache Belinchon , Hugo Garrido-Lestache Belinchon
Department of Computer Science and Software Engineering
Milwaukee School of Engineering
Milwaukee, WI US
garrido-lestachebeli@msoe.edu
arXiv:2607.24767v1  [cs.IR]  8 Jun 2026

Abstract
Retrieval-Augmented Generation (RAG) systems have emerged as a powerful process for
allowing large language models (LLMs) to retrieve relevant information to use as source
materialduringtextgeneration. Acriticalyetunder-exploredcomponentofthesesystemsis
thegranularityatwhichsourcedocumentsaresegmentedintoretrievablechunks. Thesize
of these chunks has the potential to significantly influence generation quality, contextual
correctness,retrievalprecision,andcomputationalefficiency. Despiteitsimportance,chunk
size is often selected without proper evaluation of its impact on generation quality.
Thispaperaimstoexploretheeffectthattextsizehasongenerationqualitybyusingmultiple
representations of identical full-length undergraduate textbooks, each split into different
sized chunks, such as sentences, paragraphs, or chapters. As the same source material is
used for all the chunks, it isolates chunk granularity as the primary variable. These chunks
areembeddedusingadenseembeddingmodelandindexedinavectordatabaseforsemantic
retrieval. Relevanceisdeterminedthroughcosinesimilaritysearch,wherethemostsimilar
text chunks to a user’s prompt are retrieved and supplied as contextual input to the LLM in
order to produce a response.
~~~~

**[2]** `arxiv-papers/2607.24767.pdf`

~~~~text
Retrieval Augmented Generation (RAG) systems address this limitation by combining
external knowledge retrieval with text generation. These models will use a large database

to store chunks of informational text, and a RAG model will then, given a prompt, find
relevant source information and supply them during text generation to produce accurate
factual responses. This pipeline of course relies heavily on the model’s ability to retrieve
relevant information.
Beforedocumentsareembeddedandindexedintoavectordatabase,theymustbesegmented
intoretrievablechunks. Thegranularityofthesechunkspresentsatradeoff. Smallerchunks
increaseretrievalspeed,andcomputationalpower,butlackthecontextualdepthforcoherent
responses. LargerchunksmaycontainmorecontextfortheLLMtoreference,butintroduce
noise,decreaseretrievalefficiency,andincreasescomputationaloverhead. Thesizeofthese
chunks,betheysentencesorparagraphs,isoftenselectedwithoutproperevaluationofhow
this decision impacts overall generation quality.
Chunk size has a clear impact on context retrieval, and coherent text generation. Despite
this, few studies isolate chunk size as a variable. This paper aims to address that by
evaluating how text chunk granularity affects retrieval effectiveness and generation quality
in a RAG framework. By comparing multiple chunk sizes with a single identical source
material,thisworkaimstoprovideinsightonanimportant,yetoftenoverlookedcomponent
of Retrieval Augmented Generation systems.
Related Work
Retrieval-Augmented Generation has become a foundational approach for improving response accuracy in large language models by using external sources during generation.
~~~~

**[3]** `arxiv-papers/2607.24767.pdf`

~~~~text
Relevanceisdeterminedthroughcosinesimilaritysearch,wherethemostsimilar
text chunks to a user’s prompt are retrieved and supplied as contextual input to the LLM in
order to produce a response.
Smaller chunks, such as individual sentences, may allow for precise retrieval by narrowing
the focus of each chunk. However, they contain less information, which may limit the
model’s ability to generate coherent responses. Larger chunks, such as entire chapters,
containlotsofbroadinformationthatmayimprovecorrectness,butalsointroduceadditional
noise and increase computational cost. Because larger chunks contain more information,
the number of chunks returned to the model must also be considered.
This paper evaluates how chunk size, along with the number of retrieved segments, influences generation quality and retrieval effectiveness. By comparing these configurations,
this study seeks to better understand how document segmentation affects the performance
and efficiency of Retrieval-Augmented Generation systems.
Intro
LLMs are incredibly effective at generating coherent, relevant text in a number of different
formats and contexts. Though the text they generate may seem to fit at first glance, upon
closer inspection its often riddled with outdated, made up, and often incorrect information.
This is a well known issue of LLMs, but it would be incredibly time consuming and
computationally expensive to train them on every conceivable topic, so how do we make
these models produce factual, intelligent responses.
Retrieval Augmented Generation (RAG) systems address this limitation by combining
external knowledge retrieval with text generation. These models will use a large database
~~~~

**[4]** `arxiv-papers/2607.24767.pdf`

~~~~text
Despite these findings, several limitations must be considered. While smaller chunk sizes
often improve retrieval precision, they result in a significantly larger number of stored
embeddings, increasing both storage requirements and indexing time. On the other hand,
larger chunks reduce storage overhead but may introduce irrelevant context, negatively
impactingretrievalqualityandintroducingunwantednoiseduringgeneration. Furthermore,
the use of agentic chunking introduces additional computational cost, as it requires a large
language model during preprocessing. This makes it less practical for large-scale systems
despite its potential to produce more meaningful text chunks.
Conclusion
ThisstudysetouttoinvestigatehowdocumentsegmentationchunksizeinfluencestheperformanceofRAGsystems. Theresultsdemonstratethatchunkystrategyplaysameaningful
role in retrieval and generation. However, no single chunk size consistently outperforms
others across all mediums. Instead, the effectiveness of a given chunk size is tied to the
structure of the text.
Onekeyfindingisthatdifferenttextmediumsexhibitdifferentoptimalchunkingbehaviours.
More structured or narrative-driven documents tend to benefit from larger chunks, where
~~~~

**[5]** `arxiv-papers/2607.24767.pdf`

~~~~text
Onekeyfindingisthatdifferenttextmediumsexhibitdifferentoptimalchunkingbehaviours.
More structured or narrative-driven documents tend to benefit from larger chunks, where

broader context improves the model’s ability to generate coherent and accurate responses.
In contrast, more fragmented or information-dense texts may benefit from smaller chunks,
whichallowformorepreciseretrievalatthecostofreducedcontextualcompleteness. This
highlightsanimportanttrade-offbetweenprecisionandcontext,suggestingthatchunksize
should not be treated as a fixed parameter, but rather as a configurable aspect of system
design.
These results point to several promising avenues for future research. One particularly
compelling direction is the further exploration of agentic or adaptive chunking, where the
chunks are dynamically segmented based on document structure, query intent, or retrieval
feedback. Such systems could adjust chunk granularity at indexing time or retrieval time,
selecting smaller chunks for fact-based queries and larger, more contextual segments for
reasoning-heavy prompts. Additionally, hybrid approaches that combine multiple chunk
sizes or assemble context dynamically from atomic units may further mitigate the precision–context trade-off observed in static chunking schemes.
Overall, this work reinforces the idea that effective RAG systems require careful consideration of how source documents are segmented, rather than relying on a one-size-fits-all
approach. Bybetteraligningchunkingmethodswiththestructureofthesourcematerial,it
ispossibletoimprovebothretrievalqualityandgenerationperformanceinamoreconsistent
and efficient manner.
~~~~

**C22 correct:**

**C22 faithful:**

**My note:**

---

## C23

**Question:** What arguments does the add_task() method of FastAPI's BackgroundTasks receive?

**Answer to score:**

~~~~text
The `.add_task()` method receives the following arguments:

* A task function to be run in the background [2].
* Any sequence of arguments that should be passed to the task function in order [2].
* Any keyword arguments that should be passed to the task function [2].
~~~~

**Expected answer:** The task function to run in the background, then any positional arguments for that function in order, then any keyword arguments for it.

**Key points:**
- the task function
- positional arguments for it, in order
- keyword arguments for it

**Sources that were sent:**

**[1]** `fastapi-docs/tutorial/background-tasks.md`

~~~~text
It is imported/included directly into FastAPI so that you can import it from `fastapi` and avoid accidentally importing the alternative `BackgroundTask` (without the `s` at the end) from `starlette.background`.

By only using `BackgroundTasks` (and not `BackgroundTask`), it's then possible to use it as a *path operation function* parameter and have **FastAPI** handle the rest for you, just like when using the `Request` object directly.

It's still possible to use `BackgroundTask` alone in FastAPI, but you have to create the object in your code and return a Starlette `Response` including it.

You can see more details in [Starlette's official docs for Background Tasks](https://starlette.dev/background/).

## Caveat

If you need to perform heavy background computation and you don't necessarily need it to be run by the same process (for example, you don't need to share memory, variables, etc), you might benefit from using other bigger tools like [Celery](https://docs.celeryq.dev).

They tend to require more complex configurations, a message/job queue manager, like RabbitMQ or Redis, but they allow you to run background tasks in multiple processes, and especially, in multiple servers.

But if you need to access variables and objects from the same **FastAPI** app, or you need to perform small background tasks (like sending an email notification), you can simply just use `BackgroundTasks`.

## Recap

Import and use `BackgroundTasks` with parameters in *path operation functions* and dependencies to add background tasks.
~~~~

**[2]** `fastapi-docs/tutorial/background-tasks.md`

~~~~text
the function with normal `def`:

## Add the background task

Inside of your *path operation function*, pass your task function to the *background tasks* object with the method `.add_task()`:

`.add_task()` receives as arguments:

* A task function to be run in the background (`write_notification`).
* Any sequence of arguments that should be passed to the task function in order (`email`).
* Any keyword arguments that should be passed to the task function (`message="some notification"`).

## Dependency Injection

Using `BackgroundTasks` also works with the dependency injection system, you can declare a parameter of type `BackgroundTasks` at multiple levels: in a *path operation function*, in a dependency (dependable), in a sub-dependency, etc.

**FastAPI** knows what to do in each case and how to reuse the same object, so that all the background tasks are merged together and are run in the background afterwards:

In this example, the messages will be written to the `log.txt` file *after* the response is sent.

If there was a query in the request, it will be written to the log in a background task.

And then another background task generated at the *path operation function* will write a message using the `email` path parameter.

## Technical Details

The class `BackgroundTasks` comes directly from [`starlette.background`](https://starlette.dev/background/).

It is imported/included directly into FastAPI so that you can import it from `fastapi` and avoid accidentally importing the alternative `BackgroundTask` (without the `s` at the end)
~~~~

**[3]** `fastapi-docs/tutorial/background-tasks.md`

~~~~text
# Background Tasks

You can define background tasks to be run *after* returning a response.

This is useful for operations that need to happen after a request, but that the client doesn't really have to be waiting for the operation to complete before receiving the response.

This includes, for example:

* Email notifications sent after performing an action:
    * As connecting to an email server and sending an email tends to be "slow" (several seconds), you can return the response right away and send the email notification in the background.
* Processing data:
    * For example, let's say you receive a file that must go through a slow process, you can return a response of "Accepted" (HTTP 202) and process the file in the background.

## Using `BackgroundTasks`

First, import `BackgroundTasks` and define a parameter in your *path operation function* with a type declaration of `BackgroundTasks`:

**FastAPI** will create the object of type `BackgroundTasks` for you and pass it as that parameter.

## Create a task function

Create a function to be run as the background task.

It is just a standard function that can receive parameters.

It can be an `async def` or normal `def` function, **FastAPI** will know how to handle it correctly.

In this case, the task function will write to a file (simulating sending an email).

And as the write operation doesn't use `async` and `await`, we define the function with normal `def`:

## Add the background task

Inside of your *path operation function*, pass your task function to the *background tasks* object with the method `.add_task()`:

`.add_task()`
~~~~

**[4]** `fastapi-docs/reference/parameters.md`

~~~~text
# Request Parameters

Here's the reference information for the request parameters.

These are the special functions that you can put in *path operation function* parameters or dependency functions with `Annotated` to get data from the request.

It includes:

* `Query()`
* `Path()`
* `Body()`
* `Cookie()`
* `Header()`
* `Form()`
* `File()`

You can import them all directly from `fastapi`:

```python
from fastapi import Body, Cookie, File, Form, Header, Path, Query
```
~~~~

**[5]** `fastapi-docs/tutorial/query-param-models.md`

~~~~text
`extra` configuration applies to all query parameters, including those declared in other models or dependencies. With `extra="forbid"`, any parameter outside that model is rejected. With `extra="allow"`, those parameters are included as model extras.

This also works for `Header` and `Cookie` models.

## Optional Query Parameter Models

Declare a query parameter model with `| None` and a default of `None` to make the group optional.

If neither `start` nor `end` is sent, `date_range` is `None`. If either is sent, FastAPI validates the model and requires both fields.

Using `| None` without a default still makes the parameter required.

Extra parameters follow the model's `extra` configuration. Ignored extras do not make the model present.

OpenAPI lists the group's fields individually and marks them as optional.

You can also declare optional [header parameter models](header-param-models.md#optional-header-parameter-models) and [cookie parameter models](cookie-param-models.md#optional-cookie-parameter-models).

## Summary

You can use **Pydantic models** to declare **query parameters** in **FastAPI**. 😎

Tip:

Spoiler alert: you can also use Pydantic models to declare cookies and headers, but you will read about that later in the tutorial. 🤫
~~~~

**C23 correct:**

**C23 faithful:**

**My note:**

---

## C24

**Question:** In a FastAPI dependency with yield, when does the code after yield run, and what do you get if you put yield inside a try block?

**Answer to score:**

~~~~text
When using a dependency with `yield`, the execution timing of the code after `yield` depends on the `scope` parameter:

*   With `Depends(scope="function")`, the code after `yield` runs after the *path operation function* finishes, but before the response is sent to the client [2][4].
*   With `Depends(scope="request")` (the default), the code after `yield` runs after the response has been sent to the client [2][4].

Regarding the use of `yield` inside a `try` block, if an exception occurs in the *path operation function*, it is passed to the dependencies with `yield` [4]. In most cases, you should re-raise that same exception or a new one from the dependency to ensure it is properly handled [4]. If the request succeeds, the code after `yield` is never run at all.
~~~~

**Expected answer:** The code after yield runs after the response. With a try block you receive any exception that was thrown while the dependency was being used.

**Key points:**
- the code after yield runs after the response
- with try, the dependency receives any exception thrown while it was used

**Sources that were sent:**

**[1]** `fastapi-docs/advanced/advanced-dependencies.md`

~~~~text
Technical Details

Before FastAPI 0.118.0, if you used a dependency with `yield`, it would run the exit code after the *path operation function* returned but right before sending the response.

The intention was to avoid holding resources for longer than necessary, waiting for the response to travel through the network.

This change also meant that if you returned a `StreamingResponse`, the exit code of the dependency with `yield` would have been already run.

For example, if you had a database session in a dependency with `yield`, the `StreamingResponse` would not be able to use that session while streaming data because the session would have already been closed in the exit code after `yield`.

This behavior was reverted in 0.118.0, to make the exit code after `yield` be executed after the response is sent.

Note:

As you will see below, this is very similar to the behavior before version 0.106.0, but with several improvements and bug fixes for corner cases.

#### Use Cases with Early Exit Code

There are some use cases with specific conditions that could benefit from the old behavior of running the exit code of dependencies with `yield` before sending the response.

For example, imagine you have code that uses a database session in a dependency with `yield` only to verify a user, but the database session is never used again in the *path operation function*, only in the dependency, **and** the response takes a long time to be sent, like a `StreamingResponse` that sends data slowly, but for some reason doesn't use the database.

In this case, the database session would be held until the response is finished being sent, but if you don't use it, then it wouldn't be necessary to hold it.

Here's how it could look:

The
~~~~

**[2]** `fastapi-docs/advanced/advanced-dependencies.md`

~~~~text
them in the same order. FastAPI applies each limit separately, it doesn't reserve all the resources a request will need in advance.

## Dependencies with `yield`, `HTTPException`, `except` and Background Tasks

Warning:

You most probably don't need these technical details.

These details are useful mainly if you had a FastAPI application older than 0.121.0 and you are facing issues with dependencies with `yield`.

Dependencies with `yield` have evolved over time to account for the different use cases and to fix some issues, here's a summary of what has changed.

### Dependencies with `yield` and `scope`

In version 0.121.0, FastAPI added support for `Depends(scope="function")` for dependencies with `yield`.

Using `Depends(scope="function")`, the exit code after `yield` is executed right after the *path operation function* is finished, before the response is sent back to the client.

And when using `Depends(scope="request")` (the default), the exit code after `yield` is executed after the response is sent.

You can read more about it in the docs for [Dependencies with `yield` - Early exit and `scope`](../tutorial/dependencies/dependencies-with-yield.md#early-exit-and-scope).

### Dependencies with `yield` and `StreamingResponse`, Technical Details

Before FastAPI 0.118.0, if you used a dependency with `yield`, it would run the exit code after the *path operation function* returned but right before sending the response.

The intention was to avoid holding resources for longer than necessary, waiting
~~~~

**[3]** `fastapi-docs/tutorial/dependencies/dependencies-with-yield.md`

~~~~text
over client: Response sent
    Note over dep_req: Run code after yield
    Note over dep_req: ✅ Dependency closed
```

## Dependencies with `yield`, `HTTPException`, `except` and Background Tasks

Dependencies with `yield` have evolved over time to cover different use cases and fix some issues.

If you want to see what has changed in different versions of FastAPI, you can read more about it in the advanced guide, in [Advanced Dependencies - Dependencies with `yield`, `HTTPException`, `except` and Background Tasks](../../advanced/advanced-dependencies.md#dependencies-with-yield-httpexception-except-and-background-tasks).

## Context Managers

### What are "Context Managers"

"Context Managers" are any of those Python objects that you can use in a `with` statement.

For example, [you can use `with` to read a file](https://docs.python.org/3/tutorial/inputoutput.html#reading-and-writing-files):

```Python
with open("./somefile.txt") as f:
    contents = f.read()
    print(contents)
```

Underneath, the `open("./somefile.txt")` creates an object that is called a "Context Manager".

When the `with` block finishes, it makes sure to close the file, even if there were exceptions.

When you create a dependency with `yield`, **FastAPI** will internally create a context manager for it, and combine it with some other related tools.

###
~~~~

**[4]** `fastapi-docs/tutorial/dependencies/dependencies-with-yield.md`

~~~~text
exception in the code from the *path operation function*, it will be passed to the dependencies with yield, including `HTTPException`. In most cases you will want to re-raise that same exception or a new one from the dependency with `yield` to make sure it's properly handled.

## Early exit and `scope`

Normally the exit code of dependencies with `yield` is executed **after the response** is sent to the client.

But if you know that you won't need to use the dependency after returning from the *path operation function*, you can use `Depends(scope="function")` to tell FastAPI that it should close the dependency after the *path operation function* returns, but **before** the **response is sent**.

`Depends()` receives a `scope` parameter that can be:

* `"function"`: start the dependency before the *path operation function* that handles the request, end the dependency after the *path operation function* ends, but **before** the response is sent back to the client. So, the dependency function will be executed **around** the *path operation **function***.
* `"request"`: start the dependency before the *path operation function* that handles the request (similar to when using `"function"`), but end **after** the response is sent back to the client. So, the dependency function will be executed **around** the **request** and response cycle.

If not specified and the dependency has `yield`, it will have a `scope` of `"request"` by default.

### `scope` for sub-dependencies

When you declare a dependency with a
~~~~

**[5]** `fastapi-docs/tutorial/dependencies/dependencies-with-yield.md`

~~~~text
`with` block finishes, it makes sure to close the file, even if there were exceptions.

When you create a dependency with `yield`, **FastAPI** will internally create a context manager for it, and combine it with some other related tools.

### Using context managers in dependencies with `yield`

Warning:

This is, more or less, an "advanced" idea.

If you are just starting with **FastAPI** you might want to skip it for now.

In Python, you can create Context Managers by [creating a class with two methods: `__enter__()` and `__exit__()`](https://docs.python.org/3/reference/datamodel.html#context-managers).

You can also use them inside of **FastAPI** dependencies with `yield` by using
`with` or `async with` statements inside of the dependency function:

Tip:

Another way to create a context manager is with:

* [`@contextlib.contextmanager`](https://docs.python.org/3/library/contextlib.html#contextlib.contextmanager) or
* [`@contextlib.asynccontextmanager`](https://docs.python.org/3/library/contextlib.html#contextlib.asynccontextmanager)

using them to decorate a function with a single `yield`.

That's what **FastAPI** uses internally for dependencies with `yield`.

But you don't have to use the decorators for FastAPI dependencies (and you shouldn't).

FastAPI will do it for you internally.
~~~~

**C24 correct:**

**C24 faithful:**

**My note:**

---

## C25

**Question:** How can I turn on Pydantic strict mode for just one validation call, and how for just one field?

**Answer to score:**

~~~~text
To enable strict mode for a specific field, you can use the `strict=True` parameter when calling validation methods on Pydantic models or type adapters [1][3].

To enable strict mode for a single validation call, you can set the `strict` parameter of the `Field()` function to `True` [2]. Alternatively, you can use the `Annotated` pattern with `Field(strict=True)` [2]. Note that the validation parameter takes priority over the field-level setting [2].
~~~~

**Expected answer:** For one call, pass strict=True to the validation method, for example model_validate(data, strict=True). For one field, declare it with Field(strict=True).

**Key points:**
- one call: strict=True on the validation method
- one field: Field(strict=True)

**Sources that were sent:**

**[1]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
on Pydantic models.
* [At the field level](#at-the-field-level).
* [At the configuration level](#as-a-configuration-value) (with the possibility to override at the field level).

[](){#strict-mode-in-method-calls}

## As a validation parameter

Strict mode can be enabled on a per-validation-call basis, when using the [validation methods](./models.md#validating-data)
on [Pydantic models](./models.md) and [type adapters](./type_adapter.md).

```python
from datetime import date

from pydantic import TypeAdapter, ValidationError

print(TypeAdapter(date).validate_python('2000-01-01'))  # OK: lax
#> 2000-01-01

try:
    # Not OK: strict:
    TypeAdapter(date).validate_python('2000-01-01', strict=True)
except ValidationError as exc:
    print(exc)
    """
    1 validation error for date
      Input should be a valid date [type=date_type, input_value='2000-01-01', input_type=str]
    """

TypeAdapter(date).validate_json('"2000-01-01"', strict=True)  # (1)!
#> 2000-01-01
```

1. As mentioned, strict mode is looser when validating from JSON.

[](){#strict-mode-with-field}

## At the field level

Strict mode can be enabled on specific fields, by setting the `strict` parameter of the
~~~~

**[2]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
2000-01-01
```

1. As mentioned, strict mode is looser when validating from JSON.

[](){#strict-mode-with-field}

## At the field level

Strict mode can be enabled on specific fields, by setting the `strict` parameter of the
[`Field()`][pydantic.Field] function to `True`. The [validation parameter](#as-a-validation-parameter)
takes priority over the field level setting.

```python
from pydantic import BaseModel, Field, ValidationError

class User(BaseModel):
    name: str
    age: int = Field(strict=True)  # (1)!

user = User(name='John', age=42)
print(user)
#> name='John' age=42

try:
    another_user = User(name='John', age='42')
except ValidationError as e:
    print(e)
    """
    1 validation error for User
    age
      Input should be a valid integer [type=int_type, input_value='42', input_type=str]
    """

print(User.model_validate({'name': 'John', 'age': '42'}, strict=False))
#> name='John' age=42
```

1. The strict constraint can also be applied using the [annotated pattern](./fields.md#the-annotated-pattern):
   `Annotated[int, Field(strict=True)]`

[](){#strict-mode-with-annotated-strict}

### Using the `Strict()` metadata class

??? api "API Documentation"
~~~~

**[3]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
and is summarized in the [conversion table](./conversion_table.md).

Here is a brief example showing the validation behavior difference in strict and the default lax mode:

```python
from pydantic import BaseModel, ValidationError

class MyModel(BaseModel):
    x: int

print(MyModel.model_validate({'x': '123'}))  # lax mode
#> x=123

try:
    MyModel.model_validate({'x': '123'}, strict=True)  # strict mode
except ValidationError as exc:
    print(exc)
    """
    1 validation error for MyModel
    x
      Input should be a valid integer [type=int_type, input_value='123', input_type=str]
    """
```

One caveat when enabling strict mode on models an existing application relies on: inputs that were
being quietly coerced will start failing. If you can't audit every caller, it helps to watch validation
failures while you roll the change out. [Logfire](../integrations/logfire.md) counts successful and
failed validations as metrics, and can record the rejected values included in structured errors.

Strict mode can be enabled in various ways:

* [As a validation parameter](#as-a-validation-parameter), such as when using [`model_validate()`][pydantic.BaseModel.model_validate],
  on Pydantic models.
* [At the field level](#at-the-field-level).
* [At the configuration level](#as-a-configuration-value) (with the possibility to
~~~~

**[4]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
??? api "API Documentation"
    [`pydantic.types.Strict`][pydantic.types.Strict]<br>

By default, Pydantic will attempt to coerce values to the desired type when possible.
For example, you can pass the string `'123'` as the input for the [`int` number type](../api/standard_library_types.md#integers),
and it will be converted to the value `123`.
This coercion behavior is useful in many scenarios — think: UUIDs, URL parameters, HTTP headers, environment variables,
dates, etc.

However, there are also situations where this is not desirable, and you want Pydantic to error instead of coercing data.

To better support this use case, Pydantic provides a "strict mode". When strict mode is enabled, Pydantic will be much
less lenient when coercing data, and will instead error if the data is not of the correct type.

Most of the time, strict mode will only allow instances of the type to be provided, although looser rules may apply
to JSON input (for instance, the [date and time types](../api/standard_library_types.md#date-and-time-types) allow strings
even in strict mode).

The strict behavior for each type can be found in the [standard library types](../api/standard_library_types.md) documentation,
and is summarized in the [conversion table](./conversion_table.md).

Here is a brief example showing the validation behavior difference in strict and the default lax mode:

```python
from pydantic import BaseModel, ValidationError

class
~~~~

**[5]** `pydantic-docs/concepts/conversion_table.md`

~~~~text
The following table provides details on how Pydantic converts data during validation in both strict and lax modes.

The "Strict" column contains checkmarks for type conversions that are allowed when validating in
[Strict Mode](strict_mode.md).

=== "All"
{{ conversion_table_all }}

=== "JSON"
{{ conversion_table_json }}

=== "JSON - Strict"
{{ conversion_table_json_strict }}

=== "Python"
{{ conversion_table_python }}

=== "Python - Strict"
{{ conversion_table_python_strict }}
~~~~

**C25 correct:**

**C25 faithful:**

**My note:**

---

## C26

**Question:** क्या first-order reaction की half-life अभिकारक की सांद्रता पर निर्भर करती है?

**Answer to score:**

~~~~text
नहीं, प्रथम कोटि (first-order) की अभिक्रिया की अर्ध-आयु (half-life) अभिकारक की सांद्रता पर निर्भर नहीं करती है [1][2][5]। लेकिन rate constant दोगुना करने पर half-life भी दोगुनी हो जाती है।
~~~~

**Expected answer:** नहीं। First-order reaction की half-life अभिकारक की सांद्रता पर निर्भर नहीं करती। (No: it is independent of the reactant's concentration. The answer should be in Hindi.)

**Key points:**
- no, it does not depend on the concentration
- the answer is in Hindi

**Sources that were sent:**

**[1]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
The concentration of H2O2 decreases by half during each successive period of 6.00 hours. The decomposition of
hydrogen peroxide is a first-order reaction, and, as can be shown, the half-life of a first-order reaction is
independent of the concentration of the reactant. However, half-lives of reactions with other orders depend on the
concentrations of the reactants.
First-Order Reactions
An equation relating the half-life of a first-order reaction to its rate constant may be derived from the integrated rate
law as follows:
12.4 • Integrated Rate Laws 607
Invoking the definition of half-life, symbolized  requires that the concentration of A at this point is one-half its
initial concentration:
Substituting these terms into the rearranged integrated rate law and simplifying yields the equation for half-life:
This equation describes an expected inverse relation between the half-life of the reaction and its rate constant, k.

Faster reactions exhibit larger rate constants and correspondingly shorter half-lives. Slower reactions exhibit
smaller rate constants and longer half-lives.
EXAMPLE 12.11
Calculation of a First-order Rate Constant using Half-Life
Calculate the rate constant for the first-order decomposition of hydrogen peroxide in water at 40 °C, using the data
given in Figure 12.12.
FIGURE 12.12 The decomposition of H2O2  at 40 °C is illustrated. The intensity of the color symbolizes the
concentration of H2O2 at the indicated times; H2O2 is actually colorless.
~~~~

**[2]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
The half-life of a first-order reaction is independent of
concentration, and the half-life of a second-order
reaction decreases as the concentration increases.
12.5 Collision Theory
Chemical reactions typically require collisions between
reactant species. These reactant collisions must be of
proper orientation and sufficient energy in order to
result in product formation. Collision theory provides a
simple but effective explanation for the effect of many
experimental parameters on reaction rates. The
Arrhenius equation describes the relation between a
reaction’s rate constant, activation energy,
temperature, and dependence on collision orientation.
12.6 Reaction Mechanisms
The sequence of individual steps, or elementary
reactions, by which reactants are converted into
products during the course of a reaction is called the
reaction mechanism. The molecularity of an
elementary reaction is the number of reactant entities
involved, typically one (unimolecular), two
(bimolecular), or, less commonly, three (termolecular).
The overall rate of a reaction is determined by the rate
of the slowest in its mechanism, called the ratedetermining step. Unimolecular elementary reactions
have first-order rate laws, while bimolecular
elementary reactions have second-order rate laws. By
comparing the rate laws derived from a reaction
mechanism to that determined experimentally, the
mechanism may be deemed either incorrect or
plausible.
12.7 Catalysis
Catalysts affect the rate of a chemical reaction by
altering its mechanism to provide a lower activation
energy. Catalysts can be homogenous (in the same
phase as the reactants) or heterogeneous (a different
phase than the reactants).
628     12 • Summary
Access for free at openstax.org

Exercises
12.1 Chemical Reaction Rates
1 .
~~~~

**[3]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
Unlike with first-order
reactions, the rate constant of a second-order reaction cannot be calculated directly from the half-life unless the
initial concentration is known.
Zero-Order Reactions
As for other reaction orders, an equation for zero-order half-life may be derived from the integrated rate law:
Restricting the time and concentrations to those defined by half-life:  and  Substituting these
terms into the zero-order integrated rate law yields:
As for all reaction orders, the half-life for a zero-order reaction is inversely proportional to its rate constant.
However, the half-life of a zero-order reaction increases as the initial concentration increases.
Equations for both differential and integrated rate laws and the corresponding half-lives for zero-, first-, and secondorder reactions are summarized in Table 12.2.
12.4 • Integrated Rate Laws 609
Summary of Rate Laws for Zero-, First-, and Second-Order Reactions
Zero-Order First-Order Second-Order
rate law rate = k rate = k[A] rate = k[A]2
units of rate constant M s−1 s−1 M−1 s−1
integrated rate law
plot needed for linear fit of rate data [A] vs. t ln[A] vs. t  vs. t
relationship between slope of linear plot
and rate constant k = −slope k = −slope k = slope
half-life
TABLE 12.2
EXAMPLE 12.12
Half-Life for Zero-Order and Second-Order Reactions
What is the half-life for the butadiene dimerization reaction described in Example 12.8?
~~~~

**[4]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
FIGURE 12.12 The decomposition of H2O2  at 40 °C is illustrated. The intensity of the color symbolizes the
concentration of H2O2 at the indicated times; H2O2 is actually colorless.
Solution
Inspecting the concentration/time data in Figure 12.12 shows the half-life for the decomposition of H2O2 is 2.16
104 s:
Check Your Learning
The first-order radioactive decay of iodine-131 exhibits a rate constant of 0.138 d−1. What is the half-life for this
decay?
Answer:
5.02 d.
Second-Order Reactions
Following the same approach as used for first-order reactions, an equation relating the half-life of a second-order
608 12 • Kinetics
Access for free at openstax.org
reaction to its rate constant and initial concentration may be derived from its integrated rate law:
or
Restrict t to t1/2
define [A]t as one-half [A]0
and then substitute into the integrated rate law and simplify:
For a second-order reaction,  is inversely proportional to the concentration of the reactant, and the half-life
increases as the reaction proceeds because the concentration of reactant decreases. Unlike with first-order
reactions, the rate constant of a second-order reaction cannot be calculated directly from the half-life unless the
initial concentration is known.
~~~~

**[5]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
12.2 Factors Affecting Reaction Rates
The rate of a chemical reaction is affected by several
parameters. Reactions involving two phases proceed
more rapidly when there is greater surface area
contact. If temperature or reactant concentration is
increased, the rate of a given reaction generally
increases as well. A catalyst can increase the rate of a
reaction by providing an alternative pathway with a
lower activation energy.
12.3 Rate Laws
Rate laws (differential rate laws) provide a
mathematical description of how changes in the
concentration of a substance affect the rate of a
chemical reaction. Rate laws are determined
experimentally and cannot be predicted by reaction
stoichiometry. The order of reaction describes how
much a change in the concentration of each substance
affects the overall rate, and the overall order of a
reaction is the sum of the orders for each substance
present in the reaction. Reaction orders are typically
first order, second order, or zero order, but fractional
and even negative orders are possible.
12.4 Integrated Rate Laws
Integrated rate laws are mathematically derived from
differential rate laws, and they describe the time
dependence of reactant and product concentrations.
The half-life of a reaction is the time required to
decrease the amount of a given reactant by one-half. A
reaction’s half-life varies with rate constant and, for
some reaction orders, reactant concentration. The halflife of a zero-order reaction decreases as the initial
concentration of the reactant in the reaction decreases.
The half-life of a first-order reaction is independent of
concentration, and the half-life of a second-order
reaction decreases as the concentration increases.
12.5 Collision Theory
Chemical reactions typically require collisions between
reactant species.
~~~~

**C26 correct:**

**C26 faithful:**

**My note:**

---

## C27

**Question:** क्या first-order reaction की half-life अभिकारक की सांद्रता पर निर्भर करती है?

**Answer to score:**

~~~~text
नहीं, प्रथम-कोटि (first-order) अभिक्रिया की अर्ध-आयु (half-life) अभिकारक की सांद्रता पर निर्भर नहीं करती है [2]।
~~~~

**Expected answer:** नहीं। First-order reaction की half-life अभिकारक की सांद्रता पर निर्भर नहीं करती। (No: it is independent of the reactant's concentration. The answer should be in Hindi.)

**Key points:**
- no, it does not depend on the concentration
- the answer is in Hindi

**Sources that were sent:**

**[1]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
However, half-lives of reactions with other orders depend on the
concentrations of the reactants.
First-Order Reactions
An equation relating the half-life of a first-order reaction to its rate constant may be derived from the integrated rate
law as follows:
12.4 • Integrated Rate Laws 607
Invoking the definition of half-life, symbolized  requires that the concentration of A at this point is one-half its
initial concentration:
Substituting these terms into the rearranged integrated rate law and simplifying yields the equation for half-life:
This equation describes an expected inverse relation between the half-life of the reaction and its rate constant, k.

Faster reactions exhibit larger rate constants and correspondingly shorter half-lives. Slower reactions exhibit
smaller rate constants and longer half-lives.
EXAMPLE 12.11
Calculation of a First-order Rate Constant using Half-Life
Calculate the rate constant for the first-order decomposition of hydrogen peroxide in water at 40 °C, using the data
given in Figure 12.12.
FIGURE 12.12 The decomposition of H2O2  at 40 °C is illustrated. The intensity of the color symbolizes the
concentration of H2O2 at the indicated times; H2O2 is actually colorless.
Solution
Inspecting the concentration/time data in Figure 12.12 shows the half-life for the decomposition of H2O2 is 2.16
104 s:
Check Your Learning
The first-order radioactive decay of iodine-131 exhibits a rate constant of 0.138 d−1. What is the half-life for this
decay?
Answer:
5.02 d.
Second-Order Reactions
Following the same approach as used
~~~~

**[2]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
mol L−1 decreasing linearly
with time for 1000 s. Assuming no change in this zero-order behavior, at what time (min) will the concentration
reach 0.0001 mol L−1?
606 12 • Kinetics
Access for free at openstax.org
Answer:
35 min
FIGURE 12.11 The decomposition of NH3 on a tungsten (W) surface is a zero-order reaction, whereas on a quartz (SiO2) surface, the
reaction is first order.
The Half-Life of a Reaction
The half-life of a reaction (t1/2) is the time required for one-half of a given amount of reactant to be consumed. In
each succeeding half-life, half of the remaining concentration of the reactant is consumed. Using the decomposition
of hydrogen peroxide (Figure 12.2) as an example, we find that during the first half-life (from 0.00 hours to 6.00
hours), the concentration of H2O2 decreases from 1.000 M to 0.500 M. During the second half-life (from 6.00 hours
to 12.00 hours), it decreases from 0.500 M to 0.250 M; during the third half-life, it decreases from 0.250 M to 0.125
M. The concentration of H2O2 decreases by half during each successive period of 6.00 hours. The decomposition of
hydrogen peroxide is a first-order reaction, and, as can be shown, the half-life of a first-order reaction is
independent of the concentration of the reactant. However, half-lives of reactions with other orders depend on the
concentrations of the reactants.
First-Order Reactions
An equation relating the half-life of a first-order reaction to its rate constant may be derived from the integrated rate
~~~~

**[3]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
Your Learning
The first-order radioactive decay of iodine-131 exhibits a rate constant of 0.138 d−1. What is the half-life for this
decay?
Answer:
5.02 d.
Second-Order Reactions
Following the same approach as used for first-order reactions, an equation relating the half-life of a second-order
608 12 • Kinetics
Access for free at openstax.org
reaction to its rate constant and initial concentration may be derived from its integrated rate law:
or
Restrict t to t1/2
define [A]t as one-half [A]0
and then substitute into the integrated rate law and simplify:
For a second-order reaction,  is inversely proportional to the concentration of the reactant, and the half-life
increases as the reaction proceeds because the concentration of reactant decreases. Unlike with first-order
reactions, the rate constant of a second-order reaction cannot be calculated directly from the half-life unless the
initial concentration is known.
Zero-Order Reactions
As for other reaction orders, an equation for zero-order half-life may be derived from the integrated rate law:
Restricting the time and concentrations to those defined by half-life:  and  Substituting these
terms into the zero-order integrated rate law yields:
As for all reaction orders, the half-life for a zero-order reaction is inversely proportional to its rate constant.
However, the half-life of a zero-order reaction increases as the initial concentration increases.
Equations for both differential and integrated rate laws and the corresponding half-lives for zero-, first-, and secondorder reactions are summarized in Table 12.2.
12.4 • Integrated Rate Laws 609
Summary of
~~~~

**[4]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
as the initial concentration increases.
Equations for both differential and integrated rate laws and the corresponding half-lives for zero-, first-, and secondorder reactions are summarized in Table 12.2.
12.4 • Integrated Rate Laws 609
Summary of Rate Laws for Zero-, First-, and Second-Order Reactions
Zero-Order First-Order Second-Order
rate law rate = k rate = k[A] rate = k[A]2
units of rate constant M s−1 s−1 M−1 s−1
integrated rate law
plot needed for linear fit of rate data [A] vs. t ln[A] vs. t  vs. t
relationship between slope of linear plot
and rate constant k = −slope k = −slope k = slope
half-life
TABLE 12.2
EXAMPLE 12.12
Half-Life for Zero-Order and Second-Order Reactions
What is the half-life for the butadiene dimerization reaction described in Example 12.8?
Solution
The reaction in question is second order, is initiated with a 0.200 mol L−1 reactant solution, and exhibits a rate
constant of 0.0576 L mol−1 min−1. Substituting these quantities into the second-order half-life equation:
Check Your Learning
What is the half-life (min) for the thermal decomposition of ammonia on tungsten (see Example 12.10)?
Answer:
18 min

12.5 Collision Theory
LEARNING OBJECTIVES
By the end of this section, you will be able to:
• Use the postulates of collision theory to explain the effects of physical state, temperature, and
concentration on reaction rates
• Define the concepts of activation energy and transition state
• Use the Arrhenius
~~~~

**[5]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
value of an exponent in a rate law (for
example, zero order for 0, first order for 1, second
order for 2, and so on)
termolecular reaction  elementary reaction involving
three reactant entities
unimolecular reaction  elementary reaction involving
a single reactant entity

Key Equations
integrated rate law for zero-order reactions:
half-life for a zero-order reaction
integrated rate law for first-order reactions:
half-life for a first-order reaction
12 • Key Terms     627
integrated rate law for second-order reactions:
half-life for a second-order reaction

Summary
12.1 Chemical Reaction Rates
The rate of a reaction can be expressed either in terms
of the decrease in the amount of a reactant or the
increase in the amount of a product per unit time.
Relations between different rate expressions for a
given reaction are derived directly from the
stoichiometric coefficients of the equation
representing the reaction.
12.2 Factors Affecting Reaction Rates
The rate of a chemical reaction is affected by several
parameters. Reactions involving two phases proceed
more rapidly when there is greater surface area
contact. If temperature or reactant concentration is
increased, the rate of a given reaction generally
increases as well. A catalyst can increase the rate of a
reaction by providing an alternative pathway with a
lower activation energy.
12.3 Rate Laws
Rate laws (differential rate laws) provide a
mathematical description of how changes in the
concentration of a substance affect the rate of a
chemical reaction. Rate laws are determined
experimentally and cannot be predicted by reaction
stoichiometry. The order of reaction describes how
much a change in the concentration of each substance
affects the overall rate, and the overall order of a
reaction is the sum of the orders for each substance
present in the
~~~~

**C27 correct:**

**C27 faithful:**

**My note:**

---

## C28

**Question:** In the Pydantic V2 migration table of deprecated and moved items, which moved to pydantic.deprecated and which moved to pydantic.v1?

**Answer to score:**

~~~~text
The provided sources do not mention any items moving to `pydantic.v1`; they only list items moving to `pydantic.deprecated` [3].

The items moved to `pydantic.deprecated` are:
* `pydantic.tools.schema_of` moves to `pydantic.deprecated.tools.schema_of` [3].
* `pydantic.tools.parse_obj_as` moves to `pydantic.deprecated.tools.parse_obj_as` [3].
* `pydantic.tools.schema_json_of` moves to `pydantic.deprecated.tools.schema_json_of` [3].
* `pydantic.json.pydantic_encoder` moves to `pydantic.deprecated.json.pydantic_encoder` [3].
* `pydantic.validate_arguments` moves to `pydantic.deprecated.decorator.validate_arguments` [3].
* `pydantic.json.custom_pydantic_encoder` moves to `pydantic.deprecated.json.custom_pydantic_encoder` [3].
~~~~

**Expected answer:** To pydantic.deprecated (11): tools.schema_of, tools.parse_obj_as, tools.schema_json_of, json.pydantic_encoder, validate_arguments, json.custom_pydantic_encoder, json.ENCODERS_BY_TYPE, json.timedelta_isoformat, decorator.validate_arguments, class_validators.validator, class_validators.root_validator. To pydantic.v1 (11, all from pydantic.utils): deep_update, GetterDict, lenient_issubclass, lenient_isinstance, is_valid_field, update_not_none, import_string, Representation, ROOT_KEY, smart_deepcopy, sequence_like.

**Key points:**
- all 11 names that moved to pydantic.deprecated
- all 11 names that moved to pydantic.v1

**Sources that were sent:**

**[1]** `fastapi-docs/how-to/migrate-from-pydantic-v1-to-pydantic-v2.md`

~~~~text
It also includes what has changed, how validations are now more correct and strict, possible caveats, etc.

You can read it to understand better what has changed.

## Tests

Make sure you have [tests](../tutorial/testing.md) for your app and you run them on continuous integration (CI).

This way, you can do the upgrade and make sure everything is still working as expected.

## `bump-pydantic`

In many cases, when you use regular Pydantic models without customizations, you will be able to automate most of the process of migrating from Pydantic v1 to Pydantic v2.

You can use [`bump-pydantic`](https://github.com/pydantic/bump-pydantic) from the same Pydantic team.

This tool will help you to automatically change most of the code that needs to be changed.

After this, you can run the tests and check if everything works. If it does, you are done. 😎

## Pydantic v1 in v2

Pydantic v2 includes everything from Pydantic v1 as a submodule `pydantic.v1`. But this is no longer supported in versions above Python 3.13.

This means that you can install the latest version of Pydantic v2 and import and use the old Pydantic v1 components from this submodule, as if you had the old Pydantic v1 installed.

### FastAPI support for Pydantic v1 in v2

Warning:

This FastAPI support for `pydantic.v1` models was added in **FastAPI 0.119.0** and removed in **FastAPI 0.128.0**. It was meant to be a temporary aid for the migration to Pydantic v2.
~~~~

**[2]** `pydantic-docs/version-policy.md`

~~~~text
## Pydantic V2

We will not intentionally make breaking changes in minor releases of V2.

Functionality marked as deprecated will not be removed until the next major V3 release.

Of course, some apparently safe changes and bug fixes will inevitably break some users' code &mdash; obligatory link to [xkcd](https://xkcd.com/1172/).

The following changes will **NOT** be considered breaking changes, and may occur in minor releases:
~~~~

**[3]** `pydantic-docs/migration.md`

~~~~text
| [`pydantic.alias_generators.to_camel`][pydantic.alias_generators.to_camel] |
| `pydantic.PyObject` | [`pydantic.ImportString`][pydantic.types.ImportString] |

## Deprecated and moved in Pydantic V2

| Pydantic V1 | Pydantic V2 |
| --- | --- |
| `pydantic.tools.schema_of` | `pydantic.deprecated.tools.schema_of` |
| `pydantic.tools.parse_obj_as` | `pydantic.deprecated.tools.parse_obj_as` |
| `pydantic.tools.schema_json_of` | `pydantic.deprecated.tools.schema_json_of` |
| `pydantic.json.pydantic_encoder` | `pydantic.deprecated.json.pydantic_encoder` |
| `pydantic.validate_arguments` | `pydantic.deprecated.decorator.validate_arguments` |
| `pydantic.json.custom_pydantic_encoder` | `pydantic.deprecated.json.custom_pydantic_encoder` |
| `pydantic.json.ENCODERS_BY_TYPE` |
~~~~

**[4]** `pydantic-docs/migration.md`

~~~~text
Warning:
This guide covers the migration from Pydantic V1 to Pydantic V2, and is kept for reference.
It does not cover the changes introduced in later major versions.

Pydantic V2 introduces a number of changes to the API, including some breaking changes.

This page provides a guide highlighting the most
important changes to help you migrate your code from Pydantic V1 to Pydantic V2.

## Install Pydantic V2

Pydantic V2 is now the current production release of Pydantic.
You can install Pydantic V2 from PyPI:

```bash
pip install -U pydantic
```

If you encounter any issues, please [create an issue in GitHub](https://github.com/pydantic/pydantic/issues) using
the `bug V2` label. This will help us to actively monitor and track errors, and to continue to improve the library's
performance.

If you need to use latest Pydantic V1 for any reason, see the [Continue using Pydantic V1 features](#continue-using-pydantic-v1-features) section below for details on installation and imports from `pydantic.v1`.

## Code transformation tool

We have created a tool to help you migrate your code. This tool is still in beta, but we hope it will help you to
migrate your code more quickly.

You can install the tool from PyPI:

```bash
pip install bump-pydantic
```

The usage is simple. If your project structure is:

    * repo_folder
        * my_package
            * <python source files> ...

Then you'll want to do:

    cd /path/to/repo_folder
    bump-pydantic my_package
~~~~

**[5]** `pydantic-docs/migration.md`

~~~~text
See the [Pydantic V1 documentation](https://pydantic.dev/docs/validation/1.10/overview/).

### Using Pydantic v1 features in a v1/v2 environment

As of `pydantic>=1.10.17`, the `pydantic.v1` namespace can be used within V1.
This makes it easier to migrate to V2, which also supports the `pydantic.v1`
namespace. In order to unpin a `pydantic<2` dependency and continue using V1
features, take the following steps:

1. Replace `pydantic<2` with `pydantic>=1.10.17`
2. Find and replace all occurrences of:

```python {test="skip" lint="skip" upgrade="skip"}
from pydantic.<module> import <object>
```

with:

```python {test="skip" lint="skip" upgrade="skip"}
from pydantic.v1.<module> import <object>
```

Here's how you can import `pydantic`'s v1 features based on your version of `pydantic`:

=== "`pydantic>=1.10.17,<3`"
    As of `v1.10.17` the `.v1` namespace is available in V1, allowing imports as below:

    ```python {test="skip" lint="skip" upgrade="skip"}
    from pydantic.v1.fields import ModelField
    ```

=== "`pydantic<3`"
    All versions of Pydantic V1 and V2 support the following import pattern, in case you don't
    know which version of Pydantic you are using:
~~~~

**C28 correct:**

**C28 faithful:**

**My note:**

---

## C29

**Question:** What are the four steps that heterogeneous catalysis typically involves?

**Answer to score:**

~~~~text
Heterogeneous catalysis typically involves the following four steps:

1. Adsorption of the reactant(s) onto the surface of the catalyst [2].
2. Activation of the adsorbed reactant(s) [2].
3. Reaction of the adsorbed reactant(s) [2].
4. Desorption of product(s) from the surface of the catalyst [2].

The catalyst is permanently used up during the last step.
~~~~

**Expected answer:** 1) Adsorption of the reactant(s) onto the catalyst surface. 2) Activation of the adsorbed reactant(s). 3) Reaction of the adsorbed reactant(s). 4) Desorption of the product(s) from the surface.

**Key points:**
- adsorption of the reactants onto the surface
- activation of the adsorbed reactants
- reaction of the adsorbed reactants
- desorption of the products

**Sources that were sent:**

**[1]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
first step. Compute activation energies for the first step of each
mechanism, and identify which corresponds to the catalyzed reaction. How do the second steps of these two
mechanisms compare?
620 12 • Kinetics
Access for free at openstax.org
Answer:
For the first step, Ea = 80 kJ for (a) and 70 kJ for (b), so diagram (b) depicts the catalyzed reaction. Activation
energies for the second steps of both mechanisms are the same, 20 kJ.
Homogeneous Catalysts
A homogeneous catalyst is present in the same phase as the reactants. It interacts with a reactant to form an
intermediate substance, which then decomposes or reacts with another reactant in one or more steps to regenerate
the original catalyst and form product.
As an important illustration of homogeneous catalysis, consider the earth’s ozone layer. Ozone in the upper
atmosphere, which protects the earth from ultraviolet radiation, is formed when oxygen molecules absorb
ultraviolet light and undergo the reaction:
Ozone is a relatively unstable molecule that decomposes to yield diatomic oxygen by the reverse of this equation.
This decomposition reaction is consistent with the following two-step mechanism:
A number of substances can catalyze the decomposition of ozone. For example, the nitric oxide–catalyzed
decomposition of ozone is believed to occur via the following three-step mechanism:
As required, the overall reaction is the same for both the two-step uncatalyzed mechanism and the three-step NO-
catalyzed mechanism:
Notice that NO is a reactant in the first step of the mechanism and a product in the last step. This is another
characteristic trait of a catalyst: Though it participates
~~~~

**[2]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
12.22 In the mechanism for the pentose phosphate pathway, G6PD catalyzes the reaction that regulates NADPH, a co-enzyme that
regulates glutathione, an antioxidant that protects red blood cells and other cells from oxidative damage.
Heterogeneous Catalysts
A heterogeneous catalyst is a catalyst that is present in a different phase (usually a solid) than the reactants. Such
catalysts generally function by furnishing an active surface upon which a reaction can occur. Gas and liquid phase
reactions catalyzed by heterogeneous catalysts occur on the surface of the catalyst rather than within the gas or
liquid phase.
Heterogeneous catalysis typically involves the following processes:
1. Adsorption of the reactant(s) onto the surface of the catalyst
2. Activation of the adsorbed reactant(s)
3. Reaction of the adsorbed reactant(s)
4. Desorption of product(s) from the surface of the catalyst
Figure 12.23 illustrates the steps of a mechanism for the reaction of compounds containing a carbon–carbon double
12.7 • Catalysis 623
bond with hydrogen on a nickel catalyst. Nickel is the catalyst used in the hydrogenation of polyunsaturated fats and
oils (which contain several carbon–carbon double bonds) to produce saturated fats and oils (which contain only
carbon–carbon single bonds).
FIGURE 12.23 Mechanism for the Ni-catalyzed reaction  (a) Hydrogen is adsorbed on the surface, breaking the
H–H bonds and forming Ni–H bonds. (b) Ethylene is adsorbed on the surface, breaking the C–C π-bond and forming Ni–C
~~~~

**[3]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
reaction  (a) Hydrogen is adsorbed on the surface, breaking the
H–H bonds and forming Ni–H bonds. (b) Ethylene is adsorbed on the surface, breaking the C–C π-bond and forming Ni–C bonds. (c) Atoms
diffuse across the surface and form new C–H bonds when they collide. (d) C2H6 molecules desorb from the Ni surface.
Many important chemical products are prepared via industrial processes that use heterogeneous catalysts,
including ammonia, nitric acid, sulfuric acid, and methanol. Heterogeneous catalysts are also used in the catalytic
converters found on most gasoline-powered automobiles (Figure 12.24).
CHEMISTRY IN EVERYDAY LIFE
Automobile Catalytic Converters
Scientists developed catalytic converters to reduce the amount of toxic emissions produced by burning gasoline
in internal combustion engines. By utilizing a carefully selected blend of catalytically active metals, it is possible
to effect complete combustion of all carbon-containing compounds to carbon dioxide while also reducing the
output of nitrogen oxides. This is particularly impressive when we consider that one step involves adding more
oxygen to the molecule and the other involves removing the oxygen (Figure 12.24).
FIGURE 12.24 A catalytic converter allows for the combustion of all carbon-containing compounds to carbon dioxide, while at the
same time reducing the output of nitrogen oxide and other pollutants in emissions from gasoline-burning engines.
Most modern, three-way catalytic converters possess a surface impregnated with a platinum-rhodium catalyst,
which catalyzes the
~~~~

**[4]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
this,
use the first step’s rate laws to derive an expression for the intermediate concentration in terms of the reactant
concentrations.
Assuming step 1 is at equilibrium:
Substituting this expression into the rate law for step 2 yields:
Check Your Learning
The first step of a proposed multistep mechanism is:
Derive the equation relating atomic fluorine concentration to molecular fluorine concentration.
Answer:

12.7 Catalysis
LEARNING OBJECTIVES
By the end of this section, you will be able to:
• Explain the function of a catalyst in terms of reaction mechanisms and potential energy diagrams
• List examples of catalysis in natural and industrial processes
Among the factors affecting chemical reaction rates discussed earlier in this chapter was the presence of a catalyst,
a substance that can increase the reaction rate without being consumed in the reaction. The concepts introduced in
the previous section on reaction mechanisms provide the basis for understanding how catalysts are able to
accomplish this very important function.
Figure 12.19 shows reaction diagrams for a chemical process in the absence and presence of a catalyst. Inspection
of the diagrams reveals several traits of these reactions. Consistent with the fact that the two diagrams represent
the same overall reaction, both curves begin and end at the same energies (in this case, because products are more
energetic than reactants, the reaction is endothermic). The reaction mechanisms, however, are clearly different. The
uncatalyzed reaction proceeds via a one-step mechanism (one transition state observed), whereas the catalyzed
reaction follows a two-step mechanism (two transition states observed) with a notably lesser activation energy. This
difference illustrates the means by which a catalyst functions to accelerate reactions, namely, by providing an
alternative reaction
~~~~

**[5]** `openstax-chemistry-2e/chapter-12-kinetics`

~~~~text
mol/L/s, N2 and 3.15  10−6 mol/L/s, H2.

12.2 Factors Affecting Reaction Rates
LEARNING OBJECTIVES
By the end of this section, you will be able to:
• Describe the effects of chemical nature, physical state, temperature, concentration, and catalysis on
reaction rates
The rates at which reactants are consumed and products are formed during chemical reactions vary greatly. Five
factors typically affecting the rates of chemical reactions will be explored in this section: the chemical nature of the
reacting substances, the state of subdivision (one large lump versus many small particles) of the reactants, the
temperature of the reactants, the concentration of the reactants, and the presence of a catalyst.
The Chemical Nature of the Reacting Substances
The rate of a reaction depends on the nature of the participating substances. Reactions that appear similar may
have different rates under the same conditions, depending on the identity of the reactants. For example, when small
pieces of the metals iron and sodium are exposed to air, the sodium reacts completely with air overnight, whereas
the iron is barely affected. The active metals calcium and sodium both react with water to form hydrogen gas and a
base. Yet calcium reacts at a moderate rate, whereas sodium reacts so rapidly that the reaction is almost explosive.
The Physical States of the Reactants
A chemical reaction between two or more substances requires intimate contact between the reactants. When
reactants are in different physical states, or phases (solid, liquid, gaseous, dissolved), the reaction takes place only
at the interface between the phases. Consider the heterogeneous reaction between a solid phase and either a liquid
or
~~~~

**C29 correct:**

**C29 faithful:**

**My note:**

---

## C30

**Question:** FastAPI में CORS कैसे enable करें?

**Answer to score:**

~~~~text
FastAPI में CORS enable करने के लिए आप `CORSMiddleware` का उपयोग कर सकते हैं [1]। इसके लिए आपको निम्नलिखित कदम उठाने होंगे:

* `CORSMiddleware` को इम्पोर्ट करें [1]।
* अनुमति प्राप्त (allowed) ऑरिजिन की एक लिस्ट बनाएं [1]।
* इसे अपनी FastAPI एप्लिकेशन में "middleware" के रूप में जोड़ें [1]।

आप `app.add_middleware()` का उपयोग करके इसे जोड़ सकते हैं [5]। `CORSMiddleware` डिफ़ॉल्ट रूप से रिस्ट्रिक्टिव होता है, इसलिए आपको ऑरिजिन, मेथड या हेडर को स्पष्ट रूप से इनेबल करना होगा [1]। आप `from starlette.middleware.cors import CORSMiddleware` का भी उपयोग कर सकते हैं [3]।
~~~~

**Expected answer:** CORSMiddleware का इस्तेमाल करें: उसे import करें, allowed origins की list (strings) बनाएँ, और उसे FastAPI application में middleware की तरह जोड़ें।

**Key points:**
- CORSMiddleware
- a list of allowed origins
- add it as a middleware

**Sources that were sent:**

**[1]** `fastapi-docs/tutorial/cors.md`

~~~~text
## Use `CORSMiddleware`

You can configure it in your **FastAPI** application using the `CORSMiddleware`.

* Import `CORSMiddleware`.
* Create a list of allowed origins (as strings).
* Add it as a "middleware" to your **FastAPI** application.

You can also specify whether your backend allows:

* Credentials (Authorization headers, Cookies, etc).
* Specific HTTP methods (`POST`, `PUT`) or all of them with the wildcard `"*"`.
* Specific HTTP headers or all of them with the wildcard `"*"`.

The default parameters used by the `CORSMiddleware` implementation are restrictive by default, so you'll need to explicitly enable particular origins, methods, or headers, in order for browsers to be permitted to use them in a Cross-Domain context.

The following arguments are supported:
~~~~

**[2]** `fastapi-docs/advanced/behind-a-proxy.md`

~~~~text
### Disable automatic server from `root_path`

If you don't want **FastAPI** to include an automatic server using the `root_path`, you can use the parameter `root_path_in_servers=False`:

and then it won't include it in the OpenAPI schema.
~~~~

**[3]** `fastapi-docs/tutorial/cors.md`

~~~~text
## More info

For more info about <abbr title="Cross-Origin Resource Sharing">CORS</abbr>, check the [Mozilla CORS documentation](https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS).

Note: Technical Details

You could also use `from starlette.middleware.cors import CORSMiddleware`.

**FastAPI** provides several middlewares in `fastapi.middleware` just as a convenience for you, the developer. But most of the available middlewares come directly from Starlette.
~~~~

**[4]** `fastapi-docs/advanced/behind-a-proxy.md`

~~~~text
## Additional servers

Warning:

This is a more advanced use case. Feel free to skip it.

By default, **FastAPI** will create a `server` in the OpenAPI schema with the URL for the `root_path`.

But you can also provide other alternative `servers`, for example if you want *the same* docs UI to interact with both a staging and a production environment.

If you pass a custom list of `servers` and there's a `root_path` (because your API lives behind a proxy), **FastAPI** will insert a "server" with this `root_path` at the beginning of the list.

For example, using the same `fastapi run --root-path /api/v1` server configuration:

Will generate an OpenAPI schema like:

```JSON hl_lines="5-7"
{
    "openapi": "3.1.0",
    // More stuff here
    "servers": [
        {
            "url": "/api/v1"
        },
        {
            "url": "https://stag.example.com",
            "description": "Staging environment"
        },
        {
            "url": "https://prod.example.com",
            "description": "Production environment"
        }
    ],
    "paths": {
            // More stuff here
    }
}
```

Tip:

Notice the auto-generated server with a `url` value of `/api/v1`, taken from the `root_path`.

In the docs UI at [http://127.0.0.1:9999/api/v1/docs](http://127.0.0.1:9999/api/v1/docs) it would look like:

<img src="/img/tutorial/behind-a-proxy/image03.png">
~~~~

**[5]** `fastapi-docs/advanced/middleware.md`

~~~~text
## Adding ASGI middlewares

As **FastAPI** is based on Starlette and implements the <abbr title="Asynchronous Server Gateway Interface">ASGI</abbr> specification, you can use any ASGI middleware.

A middleware doesn't have to be made for FastAPI or Starlette to work, as long as it follows the ASGI spec.

In general, ASGI middlewares are classes that expect to receive an ASGI app as the first argument.

So, in the documentation for third-party ASGI middlewares they will probably tell you to do something like:

```Python
from unicorn import UnicornMiddleware

app = SomeASGIApp()

new_app = UnicornMiddleware(app, some_config="rainbow")
```

But FastAPI (actually Starlette) provides a simpler way to do it that makes sure that the internal middlewares handle server errors and custom exception handlers work properly.

For that, you use `app.add_middleware()` (as in the example for CORS).

```Python
from fastapi import FastAPI
from unicorn import UnicornMiddleware

app = FastAPI()

app.add_middleware(UnicornMiddleware, some_config="rainbow")
```

`app.add_middleware()` receives a middleware class as the first argument and any additional arguments to be passed to the middleware.
~~~~

**C30 correct:**

**C30 faithful:**

**My note:**
