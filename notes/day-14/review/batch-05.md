# Golden dataset, review batch 5: the last 24 questions

**State: reviewed. I approved all 24, with no changes** (1 December 2026). They are in `evals/golden.jsonl`, which now has **60** questions.

The expected answers, key points, quotes and categories are drafts from the document text (synthetic), for me to edit. New questions are drafted too: where one does not sound like something I would ask, I rewrite it.

**To review:** write under **My decision** `approve`, `change: ...` or `reject: ...`. Or approve everything and name only the exceptions.

**Rules:** when there are two or more **sources**, all are needed for full recall. **Alternative** quotes under one source: any one is enough. The exact data that would be added is in [`batch-05.jsonl`](batch-05.jsonl).

## At a glance

| Id | Category | Lang | Question |
|---|---|---|---|
| L11 | multi_chunk | en | What is retrieval-augmented generation and why does it reduce hallucinations? |
| L12 | lookup | en | How does the size of a text chunk affect retrieval-augmented generation? |
| L13 | table | en | What is the solubility product constant (Ksp) of silver chloride? |
| L14 | table | en | What is the standard enthalpy of formation of liquid water? |
| L15 | multi_chunk | hinglish | FastAPI mein OAuth2 password bearer kaise use karte hain? |
| L16 | lookup | hinglish | Pydantic model mein optional field kaise banate hain? |
| L17 | multi_chunk | hinglish | FastAPI ke saath background tasks kaise chalate hain? |
| L18 | lookup | hinglish | Le Chatelier ka principle kya hai? |
| L19 | lookup | hi | FastAPI में CORS कैसे enable करें? |
| L20 | lookup | en | How does Matryoshka-Adaptor produce smaller embedding dimensions? |
| N07 | follow_up | en | Which HTTP methods does it allow by default? |
| N08 | follow_up | hinglish | Aur kaun se do stress usko shift kar sakte hain? |
| N09 | follow_up | en | what happens when the client closes it? |
| N10 | follow_up | hinglish | bade video ke liye ye bytes se better kyu hai? |
| N11 | unanswerable | hinglish | Unka janm kis saal hua tha? |
| N12 | lookup | hinglish | FastAPI response me se password jaisa extra data kaise hataye? |
| N13 | lookup | hinglish | buffer solution kya hota hai? |
| N14 | lookup | hi | सक्रियण ऊर्जा बहुत ज़्यादा हो तो अभिक्रिया की गति पर क्या असर होता है? |
| N15 | lookup | hinglish | catalyst reaction ki speed kaise badhata hai? |
| N16 | lookup | en | fastapi test with pytest how?? |
| N17 | lookup | en | pydantic field validator what should it return |
| N18 | multi_chunk | en | With FastAPI lifespan, how many times does the startup code run, and when does the code after yield run? |
| N19 | multi_chunk | en | Should I return or raise HTTPException, and which exception does FastAPI raise itself for invalid request data? |
| N20 | table | en | What does the constants table give for Avogadro's number and Boltzmann's constant? |

## Part A: Day 9 questions (L11 to L20)

The questions are the Day 9 ones, unchanged. Everything else is new.

### L11 (multi_chunk, en)
**Question:** What is retrieval-augmented generation and why does it reduce hallucinations?

**Expected answer:** RAG lets a language model use outside, changing sources of information while it answers. By bringing in that external knowledge it has shown promise in reducing hallucinations and improving accuracy.

**Key points:** the model gets external information at answer time; using external knowledge is what reduces hallucinations

**Source 1:** `arxiv-papers/2601.05264.pdf`
> thereby allowing models to access dynamic, external information sources during inference

**Source 2:** `arxiv-papers/2504.08748.pdf`
> have shown promise in reducing hallucinations and improving response accuracy by dynamically incorporating external knowledge.

**Note:** Needs both papers: one says what RAG does, the other links it to fewer hallucinations. The second says 'have shown promise', so the answer must not claim that RAG removes hallucinations. In the passages I searched in the first paper, I found no direct 'why'.

**My decision:** approve

### L12 (lookup, en)
**Question:** How does the size of a text chunk affect retrieval-augmented generation?

**Expected answer:** The study found that no single chunk size is best for every kind of text. How well a chunk size works depends on the structure of the text.

**Key points:** no single best chunk size; it depends on the structure of the text

**Source 1:** `arxiv-papers/2607.24767.pdf`
> no single chunk size consistently outperforms others across all mediums. Instead, the effectiveness of a given chunk size is tied to the structure of the text.

**Note:** The paper's own conclusion. The other results of the study (which size won on which text) are asked in Q7. Text from this PDF has words glued together in places.

**My decision:** approve

### L13 (table, en)
**Question:** What is the solubility product constant (Ksp) of silver chloride?

**Expected answer:** 1.6 x 10^-10.

**Key points:** 1.6 x 10^-10

**Source 1:** `openstax-chemistry-2e/appendix-j-solubility-products`
> AgCl 1.6 10−10

**Note:** The saved table lost the superscript and the times sign: the text is 'AgCl 1.6  10−10'.

**My decision:** approve

### L14 (table, en)
**Question:** What is the standard enthalpy of formation of liquid water?

**Expected answer:** -285.83 kJ/mol.

**Key points:** -285.83

**Source 1:** `openstax-chemistry-2e/appendix-g-standard-thermodynamic-properties-for-selected-su`
> H2O(l) –285.83 –237.1 70.0

**Note:** The unit kJ/mol is in the column header of the same appendix. The quoted row does not hold the column names.

**My decision:** approve

### L15 (multi_chunk, hinglish)
**Question:** FastAPI mein OAuth2 password bearer kaise use karte hain?

**Expected answer:** OAuth2PasswordBearer class use karte hain (OAuth2, Password flow, Bearer token). Uska instance callable hai, isliye use Depends ke saath use kar sakte hain.

**Key points:** the OAuth2PasswordBearer class; use it with Depends

**Source 1:** `fastapi-docs/tutorial/security/first-steps.md`
> We do that using the `OAuth2PasswordBearer` class.

**Source 2:** `fastapi-docs/tutorial/security/first-steps.md`
> So, it can be used with `Depends`.

**Note:** Day 9 also listed simple-oauth2.md. I use only first-steps.md.

**My decision:**  approve

### L16 (lookup, hinglish)
**Question:** Pydantic model mein optional field kaise banate hain?

**Expected answer:** Field ko default value do to wo required nahi rehta. Sirf optional banana ho to default None rakho.

**Key points:** a field with a default is not required; use None to make it optional

**Source 1:** `fastapi-docs/tutorial/body.md`
> when a model attribute has a default value, it is not required. Otherwise, it is required. Use `None` to make it just optional.

**Note:** Day 9 also listed pydantic models.md. I use only the FastAPI body page.

**My decision:** approve

### L17 (multi_chunk, hinglish)
**Question:** FastAPI ke saath background tasks kaise chalate hain?

**Expected answer:** BackgroundTasks import karke path operation function me us type ka parameter banao, phir .add_task() se apna task function do.

**Key points:** a parameter of type BackgroundTasks; .add_task() with the task function

**Source 1:** `fastapi-docs/tutorial/background-tasks.md`
> First, import `BackgroundTasks` and define a parameter in your *path operation function* with a type declaration of `BackgroundTasks`:

**Source 2:** `fastapi-docs/tutorial/background-tasks.md`
> pass your task function to the *background tasks* object with the method `.add_task()`

**My decision:** approve

### L18 (lookup, hinglish)
**Question:** Le Chatelier ka principle kya hai?

**Expected answer:** Agar equilibrium system par stress aaye, to system us stress ke jawab me shift hota hai jisse equilibrium phir se ban jata hai.

**Key points:** a stress on a system at equilibrium; it shifts so that equilibrium is re-established

**Source 1:** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`
> if an equilibrium system is stressed, the system will experience a shift in response to the stress that re-establishes equilibrium.

**My decision:** approve

### L19 (lookup, hi)
**Question:** FastAPI में CORS कैसे enable करें?

**Expected answer:** CORSMiddleware का इस्तेमाल करें: उसे import करें, allowed origins की list (strings) बनाएँ, और उसे FastAPI application में middleware की तरह जोड़ें।

**Key points:** CORSMiddleware; a list of allowed origins; add it as a middleware

**Source 1:** `fastapi-docs/tutorial/cors.md`
> You can configure it in your **FastAPI** application using the `CORSMiddleware`.

**Source 2:** `fastapi-docs/tutorial/cors.md`
> Create a list of allowed origins (as strings).

**Source 3:** `fastapi-docs/tutorial/cors.md`
> Add it as a "middleware" to your **FastAPI** application.

**My decision:** approve

### L20 (lookup, en)
**Question:** How does Matryoshka-Adaptor produce smaller embedding dimensions?

**Expected answer:** It is a tuning framework that directly modifies the embeddings of a pre-trained model, so that their dimensions can be reduced a lot while performance stays comparable.

**Key points:** it tunes or modifies the embeddings of a pre-trained model; fewer dimensions with comparable performance

**Source 1:** `arxiv-papers/2407.20243.pdf`
> Our framework directly modifies the embeddings from pre-trained LLMs

**Source 2:** `arxiv-papers/2407.20243.pdf`
> Adaptor facilitates substantial dimensionality reduction while maintaining comparable performance levels

**Note:** A high-level answer from the abstract. I did not read the method sections, so the expected answer does not describe the training.

**My decision:** approve

## Part B: follow-up questions (N07 to N11)

These need the earlier messages. The earlier assistant answer is **made up by hand** as chat history; it is not scored.

### N07 (follow_up, en)
**Earlier messages:**
- user: How do I enable CORS in FastAPI?
- assistant: Use CORSMiddleware: import it, make a list of allowed origins and add it as a middleware.

**Question:** Which HTTP methods does it allow by default?

**Expected answer:** Only GET.

**Key points:** GET

**Source 1:** `fastapi-docs/tutorial/cors.md`
> `allow_methods` - A list of HTTP methods that should be allowed for cross-origin requests. Defaults to `['GET']`.

**Note:** 'it' means CORS: the question only makes sense with the earlier message.

**My decision:** approve

### N08 (follow_up, hinglish)
**Earlier messages:**
- user: Le Chatelier ka principle kya hai?
- assistant: Equilibrium system par stress aaye to wo aise shift hota hai ki equilibrium phir se ban jaye.

**Question:** Aur kaun se do stress usko shift kar sakte hain?

**Expected answer:** Concentration me change aur temperature me change.

**Key points:** concentration; temperature

**Source 1:** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`
> Consequently, changes in concentration and temperature are the two stresses that can shift an equilibrium.

**Note:** The textbook says this where it explains reaction rates: it names these two stresses. Reject it if it is too narrow.

**My decision:**  approve

### N09 (follow_up, en)
**Earlier messages:**
- user: How do I use WebSockets in FastAPI?
- assistant: FastAPI supports WebSockets: your WebSocket route can receive and send messages.

**Question:** what happens when the client closes it?

**Expected answer:** await websocket.receive_text() raises a WebSocketDisconnect exception, which you can catch and handle.

**Key points:** receive_text() raises WebSocketDisconnect; you can catch it

**Source 1:** `fastapi-docs/advanced/websockets.md`
> When a WebSocket connection is closed, the `await websocket.receive_text()` will raise a `WebSocketDisconnect` exception, which you can then catch and handle

**My decision:** approve

### N10 (follow_up, hinglish)
**Earlier messages:**
- user: FastAPI me UploadFile kya hai?
- assistant: UploadFile ek type hai jisse aap uploaded file ko parameter me receive karte ho.

**Question:** bade video ke liye ye bytes se better kyu hai?

**Expected answer:** UploadFile file ko ek size limit tak memory me rakhta hai, uske baad disk par. Isliye badi files poori memory use kiye bina chal jati hain.

**Key points:** in memory up to a limit, then on disk; large files do not use all the memory

**Source 1:** `fastapi-docs/tutorial/request-files.md`
> A file stored in memory up to a maximum size limit, and after passing this limit it will be stored on disk.

**Source 2:** `fastapi-docs/tutorial/request-files.md`
> This means that it will work well for large files like images, videos, large binaries, etc. without consuming all the memory.

**My decision:** approve

### N11 (unanswerable, hinglish)
**Earlier messages:**
- user: Le Chatelier ka principle kya hai?
- assistant: Equilibrium system par stress aaye to wo aise shift hota hai ki equilibrium phir se ban jaye.

**Question:** Unka janm kis saal hua tha?

**Expected answer:** the app's fixed refusal sentence.

**Why there is no answer:** A follow-up about the year Le Chatelier was born. No birth year found in the textbook.

**Note:** Absence check: 13 textbook chunks name Le Chatelier; none of them has 'born', 'birth' or a year from 1840 to 1939. It checks words, so it is not a proof.

**My decision:** approve

## Part C: new Hinglish and Hindi questions (N12 to N15)

All new.

### N12 (lookup, hinglish)
**Question:** FastAPI response me se password jaisa extra data kaise hataye?

**Expected answer:** Function ka return type declare karo; FastAPI output ko return type me likhe data tak limit aur filter karta hai.

**Key points:** declare a return type; the output is filtered to it

**Source 1:** `fastapi-docs/tutorial/response-model.md`
> It will **limit and filter** the output data to what is defined in the return type.

**My decision:** approve

### N13 (lookup, hinglish)
**Question:** buffer solution kya hota hai?

**Expected answer:** Aisa solution jisme weak conjugate acid-base pair kaafi matra me ho. Thoda acid ya base daalne par uska pH zyada nahi badalta.

**Key points:** a weak conjugate acid-base pair in good amount; resists a change in pH

**Source 1:** `openstax-chemistry-2e/chapter-14-acid-base-equilibria`
> A solution containing appreciable amounts of a weak conjugate acid-base pair is called a buffer solution, or a buffer.

or the **alternative**:
> Solutions that contain appreciable amounts of a weak conjugate acid-base pair are called buffers.

**Source 2:** `openstax-chemistry-2e/chapter-14-acid-base-equilibria`
> Buffer solutions resist a change in pH when small amounts of a strong acid or a strong base are added

or the **alternative**:
> A buffered solution will experience only slight changes in pH when small amounts of acid or base are added.

**Note:** Each need has two alternative quotes: the chapter says it twice.

**My decision:** approve

### N14 (lookup, hi)
**Question:** सक्रियण ऊर्जा बहुत ज़्यादा हो तो अभिक्रिया की गति पर क्या असर होता है?

**Expected answer:** अगर सक्रियण ऊर्जा अणुओं की औसत गतिज ऊर्जा से बहुत ज़्यादा हो, तो अभिक्रिया धीमी होती है, क्योंकि बहुत कम अणुओं के पास पर्याप्त ऊर्जा होती है।

**Key points:** the reaction is slow; only a few molecules have enough energy

**Source 1:** `openstax-chemistry-2e/chapter-12-kinetics`
> If the activation energy is much larger than the average kinetic energy of the molecules, the reaction will occur slowly since only a few fast-moving molecules will have enough

**Note:** The quote stops before a page header that cuts the sentence.

**My decision:** approve

### N15 (lookup, hinglish)
**Question:** catalyst reaction ki speed kaise badhata hai?

**Expected answer:** Wo ek alag raasta (alternative pathway) deta hai jiski activation energy kam hoti hai.

**Key points:** an alternative pathway; lower activation energy

**Source 1:** `openstax-chemistry-2e/chapter-12-kinetics`
> A catalyst can increase the rate of a reaction by providing an alternative pathway with a lower activation energy.

or the **alternative**:
> namely, by providing an alternative reaction mechanism with a lower activation energy.

**Note:** Two alternative quotes: the chapter says it twice.

**My decision:** approve

## Part D: short, multi-chunk and table questions (N16 to N20)

N16 and N17 are written short and untidy on purpose.

### N16 (lookup, en)
**Question:** fastapi test with pytest how??

**Expected answer:** Create a TestClient by passing it your FastAPI application, and write functions whose names start with test_.

**Key points:** TestClient with the app; function names start with test_

**Source 1:** `fastapi-docs/tutorial/testing.md`
> Create a `TestClient` by passing your **FastAPI** application to it.

**Source 2:** `fastapi-docs/tutorial/testing.md`
> Create functions with a name that starts with `test_`

**My decision:** approve

### N17 (lookup, en)
**Question:** pydantic field validator what should it return

**Expected answer:** The validated value.

**Key points:** the validated value

**Source 1:** `pydantic-docs/concepts/validators.md`
> a field validator is a callable taking the value to be validated as an argument and **returning the validated value**.

**My decision:** approve

### N18 (multi_chunk, en)
**Question:** With FastAPI lifespan, how many times does the startup code run, and when does the code after yield run?

**Expected answer:** The startup code runs once, before the application starts receiving requests. The code after yield runs after the application has finished.

**Key points:** startup code runs once; code after yield runs after the application has finished

**Source 1:** `fastapi-docs/advanced/events.md`
> This means that this code will be executed **once**, **before** the application **starts receiving requests**.

**Source 2:** `fastapi-docs/advanced/events.md`
> And the part after the `yield` will be executed **after** the application has finished.

**My decision:** approve

### N19 (multi_chunk, en)
**Question:** Should I return or raise HTTPException, and which exception does FastAPI raise itself for invalid request data?

**Expected answer:** Raise it, do not return it. For invalid request data FastAPI raises a RequestValidationError.

**Key points:** raise HTTPException; RequestValidationError

**Source 1:** `fastapi-docs/tutorial/handling-errors.md`
> you don't `return` it, you `raise` it.

**Source 2:** `fastapi-docs/tutorial/handling-errors.md`
> When a request contains invalid data, **FastAPI** internally raises a `RequestValidationError`.

**My decision:** approve

### N20 (table, en)
**Question:** What does the constants table give for Avogadro's number and Boltzmann's constant?

**Expected answer:** Avogadro's number: 6.02214076 x 10^23 per mole. Boltzmann's constant: 1.380649 x 10^-23 J/K.

**Key points:** 6.02214076 x 10^23; 1.380649 x 10^-23

**Source 1:** `openstax-chemistry-2e/appendix-d-fundamental-physical-constants`
> Avogadro’s number 6.02214076 1023 mol−1

**Source 2:** `openstax-chemistry-2e/appendix-d-fundamental-physical-constants`
> Boltzmann’s constant (k) 1.380649 10−23 J K−1

**Note:** The saved table lost the superscripts: the text is '6.02214076  1023 mol−1'.

**My decision:** approve

## Limits
- The quotes were checked by a script: each is in a chunk of its document. That does not show that the expected answer is the best one.
- I read the passages around the quotes, not whole documents. Other chunks may also answer a question.
- Several answers come from pages whose code examples are missing (see batch 3).
- The category `multi_chunk` is counted on today's chunks (5 of these 24 need more than one chunk).
