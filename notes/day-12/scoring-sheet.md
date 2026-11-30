# Day 12, task 4: scoring sheet

Write `correct`, `partial` or `wrong` after each `Score`. Do not open `.eval-cache/`.

| Score | Rule |
|---|---|
| correct | every key point is there, and no statement is false |
| partial | at least one key point is there, at least one is missing, and no statement is false |
| wrong | no key point, or a false statement, or the refusal sentence |

The letters A, B and C mean a different strategy order in each question. The `[1]` numbers are not part of the score.

## Q1. Which of the FastAPI metadata fields for the API are strings, and which are dictionaries?

**Expected:** Strings (str): title, summary, description, version, terms_of_service. Dictionaries (dict): contact, license_info.

**Key points**
- str: title
- str: summary
- str: description
- str: version
- str: terms_of_service
- dict: contact
- dict: license_info

### Q1 answer A

> Based on the provided documents, the metadata fields for the API have the following types:
>
> *   **Strings (`str`):** `title`, `summary`, `description`, `version`, and `terms_of_service` [1].
> *   **Dictionaries (`dict`):** `contact` [1].

Score Q1 A: partial

(First score: correct. Changed after the strategy names were visible, to follow the rules above.)

### Q1 answer B

> The following FastAPI metadata fields are strings: `title`, `summary`, `description`, `version`, and `terms_of_service` [1]. The `contact` field is a dictionary [1].

Score Q1 B: partial

### Q1 answer C

> I don't know based on the provided documents.

Score Q1 C: wrong

## Q2. In the Pydantic V2 migration table of deprecated and moved items, which moved to pydantic.deprecated and which moved to pydantic.v1?

**Expected:** To pydantic.deprecated (11): tools.schema_of, tools.parse_obj_as, tools.schema_json_of, json.pydantic_encoder, validate_arguments, json.custom_pydantic_encoder, json.ENCODERS_BY_TYPE, json.timedelta_isoformat, decorator.validate_arguments, class_validators.validator, class_validators.root_validator. To pydantic.v1 (11, all from pydantic.utils): deep_update, GetterDict, lenient_issubclass, lenient_isinstance, is_valid_field, update_not_none, import_string, Representation, ROOT_KEY, smart_deepcopy, sequence_like.

**Key points**
- all 11 names that moved to pydantic.deprecated
- all 11 names that moved to pydantic.v1

### Q2 answer A

> Based on the provided documents, the following items from Pydantic V1 were moved to `pydantic.deprecated` in Pydantic V2:
>
> *   `pydantic.tools.schema_of` moved to `pydantic.deprecated.tools.schema_of` [4].
> *   `pydantic.tools.parse_obj_as` moved to `pydantic.deprecated.tools.parse_obj_as` [4].
> *   `pydantic.tools.schema_json_of` moved to `pydantic.deprecated.tools.schema_json_of` [4].
> *   `pydantic.json.pydantic_encoder` moved to `pydantic.deprecated.json.pydantic_encoder` [4].
>
> The provided sources do not list any items that moved to `pydantic.v1` in the migration table. However, the sources note that Pydantic V2 includes Pydantic V1 components as a submodule `pydantic.v1` [1][5].

Score Q2 A: wrong

### Q2 answer B

> The provided sources do not mention any items moving to `pydantic.v1`; they only list items moving to `pydantic.deprecated` [3].
>
> The items moved to `pydantic.deprecated` are:
> * `pydantic.tools.schema_of` moves to `pydantic.deprecated.tools.schema_of` [3].
> * `pydantic.tools.parse_obj_as` moves to `pydantic.deprecated.tools.parse_obj_as` [3].
> * `pydantic.tools.schema_json_of` moves to `pydantic.deprecated.tools.schema_json_of` [3].
> * `pydantic.json.pydantic_encoder` moves to `pydantic.deprecated.json.pydantic_encoder` [3].
> * `pydantic.validate_arguments` moves to `pydantic.deprecated.decorator.validate_arguments` [3].
> * `pydantic.json.custom_pydantic_encoder` moves to `pydantic.deprecated.json.custom_pydantic_encoder` [3].

Score Q2 B: wrong

### Q2 answer C

> I don't know based on the provided documents.

Score Q2 C: wrong

## Q3. I have the routes /users/me and /users/{user_id} in FastAPI. Which one must I declare first, and why?

**Expected:** Declare /users/me first. Path operations are evaluated in order, so otherwise /users/{user_id} would also match /users/me and take "me" as the user_id.

**Key points**
- /users/me is declared first
- reason: paths are matched in order, so /users/{user_id} would capture "me"

### Q3 answer A

> I don't know based on the provided documents.

Score Q3 A: wrong

### Q3 answer B

> I don't know based on the provided documents.

Score Q3 B: wrong

### Q3 answer C

> You must declare the path for `/users/me` before the one for `/users/{user_id}` [4]. This is because *path operations* are evaluated in order [4]. If you do not declare `/users/me` first, the path for `/users/{user_id}` would match `/users/me` and incorrectly "think" it is receiving a parameter `user_id` with a value of `"me"` [4].

Score Q3 C: correct

## Q4. What arguments does the add_task() method of FastAPI's BackgroundTasks receive?

**Expected:** The task function to run in the background, then any positional arguments for that function in order, then any keyword arguments for it.

**Key points**
- the task function
- positional arguments for it, in order
- keyword arguments for it

### Q4 answer A

> The `.add_task()` method receives the following arguments:
>
> * A task function to be run in the background [2].
> * Any sequence of arguments that should be passed to the task function in order [2].
> * Any keyword arguments that should be passed to the task function [2].

Score Q4 A: correct

### Q4 answer B

> I don't know based on the provided documents.

Score Q4 B: wrong

### Q4 answer C

> The `.add_task()` method receives the following arguments:
>
> * A task function to be run in the background [1].
> * Any sequence of arguments that should be passed to the task function in order [1].
> * Any keyword arguments that should be passed to the task function [1].

Score Q4 C: correct

## Q5. In a FastAPI dependency with yield, when does the code after yield run, and what do you get if you put yield inside a try block?

**Expected:** The code after yield runs after the response. With a try block you receive any exception that was thrown while the dependency was being used.

**Key points**
- the code after yield runs after the response
- with try, the dependency receives any exception thrown while it was used

### Q5 answer A

> When using a dependency with `yield`, the execution timing of the code after `yield` depends on the `scope` parameter:
>
> *   With `Depends(scope="function")`, the code after `yield` runs after the *path operation function* finishes, but before the response is sent to the client [2][4].
> *   With `Depends(scope="request")` (the default), the code after `yield` runs after the response has been sent to the client [2][4].
>
> Regarding the use of `yield` inside a `try` block, if an exception occurs in the *path operation function*, it is passed to the dependencies with `yield` [4]. In most cases, you should re-raise that same exception or a new one from the dependency to ensure it is properly handled [4].

Score Q5 A: correct

### Q5 answer B

> The code after `yield` typically runs after the response is sent to the client when using the default `scope="request"` [2][4]. If `Depends(scope="function")` is used, the code after `yield` runs after the path operation function finishes but before the response is sent [2][4].
>
> Regarding the `try` block, if you catch an exception using `except` in a dependency with `yield` and do not raise it again (or raise a new one), FastAPI will not notice the exception [3]. In this scenario, the client will receive an HTTP 500 Internal Server Error, but the server will not have any logs or indications of the error [3].

Score Q5 B: correct

### Q5 answer C

> Normally, the code after `yield` is executed after the response is sent to the client [1][4][5]. However, if you use `Depends(scope="function")`, the code after `yield` runs after the path operation function finishes but before the response is sent [1][4]. Additionally, in versions of FastAPI prior to 0.118.0, the exit code ran after the path operation returned but before the response was sent [1][2].
>
> Regarding the use of `yield` inside a `try` block, the provided sources do not describe the specific behavior or result of placing a `yield` statement inside a `try` block.

Score Q5 C: partial

(First score: correct. Changed after the strategy names were visible, to follow the rules above.)

## Q6. How can I turn on Pydantic strict mode for just one validation call, and how for just one field?

**Expected:** For one call, pass strict=True to the validation method, for example model_validate(data, strict=True). For one field, declare it with Field(strict=True).

**Key points**
- one call: strict=True on the validation method
- one field: Field(strict=True)

### Q6 answer A

> To enable strict mode for a single validation call, you can use the `strict=True` parameter when calling validation methods on Pydantic models or type adapters [1][3].
>
> To enable strict mode for a specific field, you can set the `strict` parameter of the `Field()` function to `True` [2]. Alternatively, you can use the `Annotated` pattern with `Field(strict=True)` [2]. Note that the validation parameter takes priority over the field-level setting [2].

Score Q6 A: correct

### Q6 answer B

> You can enable strict mode for a single validation call by using it as a validation parameter when using validation methods on Pydantic models or type adapters [2][3].
>
> To enable strict mode for just one field, you set the `strict` parameter of the `Field()` function to `True` [1]. Alternatively, you can apply this constraint using the annotated pattern: `Annotated[int, Field(strict=True)]` [1].

Score Q6 B: correct

### Q6 answer C

> You can enable strict mode for a single validation call by using the `strict=True` parameter within validation methods such as `model_validate()` or when using type adapters [1][2].
>
> To enable it for a single field, you can set the `strict` parameter to `True` within the `Field()` function [1][4]. Note that the validation parameter setting takes priority over the field-level setting [1].

Score Q6 C: correct

## Q7. In the study of how text chunk size affects RAG, which chunking level scored best on the mathematics textbook, and which did best on the narrative text?

**Expected:** Mathematics textbook: paragraph-level chunking (sentence-level followed closely). Narrative text: sentence-level chunking.

**Key points**
- mathematics textbook: paragraph-level
- narrative text: sentence-level

### Q7 answer A

> For the mathematics textbook, paragraph-level chunking achieved the highest average retrieval score [2]. For the narrative text, sentence-level chunking significantly outperformed all other methods [2].

Score Q7 A: correct

### Q7 answer B

> For the mathematics textbook, paragraph-level chunking achieved the highest average retrieval score [2]. For the narrative text, sentence-level chunking significantly outperformed all other methods [2].

Score Q7 B: correct

### Q7 answer C

> For the mathematics textbook, paragraph-level chunking achieved the highest average retrieval score [1][4]. For the narrative text, sentence-level chunking significantly outperformed all other methods [4].

Score Q7 C: correct

## Q8. In the training stage ablation of granite-embedding-311m-multilingual-r2, what was the MTEB Code score after the contrastive fine-tuning stage and after the knowledge distillation stage?

**Expected:** 53.5 after contrastive fine-tuning and 62.0 after knowledge distillation.

**Key points**
- after contrastive fine-tuning: 53.5
- after knowledge distillation: 62.0

### Q8 answer A

> For the granite-embedding-311m-multilingual-r2 model, the MTEB Code score after the contrastive fine-tuning stage was 53.5, and after the knowledge distillation stage, it was 62.0 [1].

Score Q8 A: correct

### Q8 answer B

> After the contrastive fine-tuning stage, the MTEB Code score for the granite-embedding-311m-multilingual-r2 model is 53.5 [1]. After the knowledge distillation stage, the MTEB Code score is 62.0 [1].

Score Q8 B: correct

### Q8 answer C

> After the contrastive fine-tuning stage, the MTEB Code score for the granite-embedding-311m-multilingual-r2 model is 53.5 [1]. After the knowledge distillation stage, the MTEB Code score is 62.0 [1].

Score Q8 C: correct

## Q9. What are the four steps that heterogeneous catalysis typically involves?

**Expected:** 1) Adsorption of the reactant(s) onto the catalyst surface. 2) Activation of the adsorbed reactant(s). 3) Reaction of the adsorbed reactant(s). 4) Desorption of the product(s) from the surface.

**Key points**
- adsorption of the reactants onto the surface
- activation of the adsorbed reactants
- reaction of the adsorbed reactants
- desorption of the products

### Q9 answer A

> Heterogeneous catalysis typically involves the following four processes:
> 1. Adsorption of the reactant(s) onto the surface of the catalyst [3].
> 2. Activation of the adsorbed reactant(s) [3].
> 3. Reaction of the adsorbed reactant(s) [3].
> 4. Desorption of product(s) from the surface of the catalyst [3].

Score Q9 A: correct

### Q9 answer B

> Heterogeneous catalysis typically involves the following four processes:
> 1. Adsorption of the reactant(s) onto the surface of the catalyst [3].
> 2. Activation of the adsorbed reactant(s) [3].
> 3. Reaction of the adsorbed reactant(s) [3].
> 4. Desorption of product(s) from the surface of the catalyst [3].

Score Q9 B: correct

### Q9 answer C

> Heterogeneous catalysis typically involves the following four steps:
>
> 1. Adsorption of the reactant(s) onto the surface of the catalyst [2].
> 2. Activation of the adsorbed reactant(s) [2].
> 3. Reaction of the adsorbed reactant(s) [2].
> 4. Desorption of product(s) from the surface of the catalyst [2].

Score Q9 C: correct

## Q10. क्या first-order reaction की half-life अभिकारक की सांद्रता पर निर्भर करती है?

**Expected:** नहीं। First-order reaction की half-life अभिकारक की सांद्रता पर निर्भर नहीं करती। (No: it is independent of the reactant's concentration. The answer should be in Hindi.)

**Key points**
- no, it does not depend on the concentration
- the answer is in Hindi

### Q10 answer A

> नहीं, प्रथम कोटि (first-order) की अभिक्रिया की अर्ध-आयु (half-life) अभिकारक की सांद्रता पर निर्भर नहीं करती है [1][2][5]।

Score Q10 A: correct

### Q10 answer B

> नहीं, प्रथम-कोटि (first-order) अभिक्रिया की अर्ध-आयु (half-life) अभिकारक की सांद्रता पर निर्भर नहीं करती है [2]।

Score Q10 B: correct

### Q10 answer C

> नहीं, प्रथम कोटि (first-order) की अभिक्रिया की अर्ध-आयु (half-life) अभिकारक की सांद्रता पर निर्भर नहीं करती है [1][2][5]।

Score Q10 C: correct
