# Judge calibration: scoring sheet, part 2 of 3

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

## C11

**Question:** Which of the FastAPI metadata fields for the API are strings, and which are dictionaries?

**Answer to score:**

~~~~text
The following FastAPI metadata fields are strings: `title`, `summary`, `description`, `version`, and `terms_of_service` [1]. The `contact` field is a dictionary [1].
~~~~

**Expected answer:** Strings (str): title, summary, description, version, terms_of_service. Dictionaries (dict): contact, license_info.

**Key points:**
- str: title
- str: summary
- str: description
- str: version
- str: terms_of_service
- dict: contact
- dict: license_info

**Sources that were sent:**

**[1]** `fastapi-docs/tutorial/metadata.md`

~~~~text
# Metadata and Docs URLs

You can customize several metadata configurations in your **FastAPI** application.

## Metadata for API

You can set the following fields that are used in the OpenAPI specification and the automatic API docs UIs:

| Parameter | Type | Description |
|------------|------|-------------|
| `title` | `str` | The title of the API. |
| `summary` | `str` | A short summary of the API. <small>Available since OpenAPI 3.1.0, FastAPI 0.99.0.</small> |
| `description` | `str` | A short description of the API. It can use Markdown. |
| `version` | `str` | The version of the API. This is the version of your own application, not of OpenAPI. For example `2.5.0`. |
| `terms_of_service` | `str` | A URL to the Terms of Service for the API. If provided, this has to be a URL. |
| `contact` | `dict` | The contact information for the exposed API. It can contain several fields.
~~~~

**[2]** `fastapi-docs/index.md`

~~~~text
For example, for an `int`:

```Python
item_id: int
```

or for a more complex `Item` model:

```Python
item: Item
```

...and with that single declaration you get:

* Editor support, including:
    * Completion.
    * Type checks.
* Validation of data:
    * Automatic and clear errors when the data is invalid.
    * Validation even for deeply nested JSON objects.
* <dfn title="also known as: serialization, parsing, marshalling">Conversion</dfn> of input data: coming from the network to Python data and types. Reading from:
    * JSON.
    * Path parameters.
    * Query parameters.
    * Cookies.
    * Headers.
    * Forms.
    * Files.
* <dfn title="also known as: serialization, parsing, marshalling">Conversion</dfn> of output data: converting from Python data and types to network data (as JSON):
    * Convert Python types (`str`, `int`, `float`, `bool`, `list`, etc).
    * `datetime` objects.
    * `UUID` objects.
    * Database models.
    * ...and many more.
* Automatic interactive API documentation, including 2 alternative user interfaces:
    * Swagger UI.
    * ReDoc.

---

Coming back to the previous code example, **FastAPI** will:
~~~~

**[3]** `fastapi-docs/tutorial/first-steps.md`

~~~~text
### OpenAPI

**FastAPI** generates a "schema" with all your API using the **OpenAPI** standard for defining APIs.

#### "Schema"

A "schema" is a definition or description of something. Not the code that implements it, but just an abstract description.

#### API "schema"

In this case, [OpenAPI](https://github.com/OAI/OpenAPI-Specification) is a specification that dictates how to define a schema of your API.

This schema definition includes your API paths, the possible parameters they take, etc.

#### Data "schema"

The term "schema" might also refer to the shape of some data, like a JSON content.

In that case, it would mean the JSON attributes, and data types they have, etc.

#### OpenAPI and JSON Schema

OpenAPI defines an API schema for your API. And that schema includes definitions (or "schemas") of the data sent and received by your API using **JSON Schema**, the standard for JSON data schemas.

#### Check the `openapi.json`

If you are curious about what the raw OpenAPI schema looks like, FastAPI automatically generates a JSON (schema) with the descriptions of all your API.

You can see it directly at: [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json).

It will show a JSON starting with something like:
~~~~

**[4]** `fastapi-docs/tutorial/body-multiple-params.md`

~~~~text
Note:

Notice that even though the `item` was declared the same way as before, it is now expected to be inside of the body with a key `item`.

**FastAPI** will do the automatic conversion from the request, so that the parameter `item` receives its specific content and the same for `user`.

It will perform the validation of the compound data, and will document it like that for the OpenAPI schema and automatic docs.

## Singular values in body

The same way there is a `Query` and `Path` to define extra data for query and path parameters, **FastAPI** provides an equivalent `Body`.

For example, extending the previous model, you could decide that you want to have another key `importance` in the same body, besides the `item` and `user`.

If you declare it as is, because it is a singular value, **FastAPI** will assume that it is a query parameter.

But you can instruct **FastAPI** to treat it as another body key using `Body`:

In this case, **FastAPI** will expect a body like:

```JSON
{
    "item": {
        "name": "Foo",
        "description": "The pretender",
        "price": 42.0,
        "tax": 3.2
    },
    "user": {
        "username": "dave",
        "full_name": "Dave Grohl"
    },
    "importance": 5
}
```

Again, it will convert the data types, validate, document, etc.

## Multiple body params and query

Of course, you can also declare additional query parameters whenever you need, additional to any body parameters.
~~~~

**[5]** `fastapi-docs/features.md`

~~~~text
### Editor support

The whole framework was designed to be easy and intuitive to use, all the decisions were tested on multiple editors even before starting development, to ensure the best development experience.

In the Python developer surveys, it's clear [that one of the most used features is "autocompletion"](https://www.jetbrains.com/research/python-developers-survey-2017/#tools-and-features).

The whole **FastAPI** framework is designed to satisfy that. Autocompletion works everywhere.

You will rarely need to come back to the docs.

Here's how your editor might help you:

* in [Visual Studio Code](https://code.visualstudio.com/):

![editor support](https://fastapi.tiangolo.com/img/vscode-completion.png)

* in [PyCharm](https://www.jetbrains.com/pycharm/):

![editor support](https://fastapi.tiangolo.com/img/pycharm-completion.png)

You will get completion in code you might even consider impossible before. As for example, the `price` key inside a JSON body (that could have been nested) that comes from a request.

No more typing the wrong key names, coming back and forth between docs, or scrolling up and down to find if you finally used `username` or `user_name`.

### Short

It has sensible **defaults** for everything, with optional configurations everywhere. All the parameters can be fine-tuned to do what you need and to define the API you need.

But by default, it all **"just works"**.

### Validation
~~~~

**C11 correct:**

**C11 faithful:**

**My note:**

---

## C12

**Question:** What is the new name of the anystr_strip_whitespace config setting in Pydantic V2?

**Answer to score:**

~~~~text
The `anystr_strip_whitespace` config setting has been renamed to `str_strip_whitespace` [1].
~~~~

**Expected answer:** str_strip_whitespace.

**Key points:**
- str_strip_whitespace

**Sources that were sent:**

**[1]** `pydantic-docs/migration.md`

~~~~text
* The following config settings have been renamed:
    * `allow_population_by_field_name` → `populate_by_name` (or `validate_by_name` starting in v2.11)
    * `anystr_lower` → `str_to_lower`
    * `anystr_strip_whitespace` → `str_strip_whitespace`
    * `anystr_upper` → `str_to_upper`
    * `keep_untouched` → `ignored_types`
    * `max_anystr_length` → `str_max_length`
    * `min_anystr_length` → `str_min_length`
    * `orm_mode` → `from_attributes`
    * `schema_extra` → `json_schema_extra`
    * `validate_all` → `validate_default`

See the [`ConfigDict` API reference][pydantic.config.ConfigDict] for more details.
~~~~

**[2]** `pydantic-docs/concepts/json.md`

~~~~text
### Caching Strings

**Starting in v2.7.0**, Pydantic's [JSON parser](https://docs.rs/jiter/latest/jiter/) offers support for configuring how Python strings are cached during JSON parsing and validation (when Python strings are constructed from Rust strings during Python validation, e.g. after `strip_whitespace=True`).
The `cache_strings` setting is exposed via both [model config][pydantic.config.ConfigDict] and [`pydantic_core.from_json`][pydantic_core.from_json].

The `cache_strings` setting can take any of the following values:

* `True` or `'all'` (the default): cache all strings
* `'keys'`: cache only dictionary keys, this **only** applies when used with [`pydantic_core.from_json`][pydantic_core.from_json] or when parsing JSON using [`Json`][pydantic.types.Json]
* `False` or `'none'`: no caching

Using the string caching feature results in performance improvements, but increases memory usage slightly.

Note: String Caching Details
~~~~

**[3]** `pydantic-docs/migration.md`

~~~~text
## Removed in Pydantic V2

* `pydantic.ConstrainedBytes`
* `pydantic.ConstrainedDate`
* `pydantic.ConstrainedDecimal`
* `pydantic.ConstrainedFloat`
* `pydantic.ConstrainedFrozenSet`
* `pydantic.ConstrainedInt`
* `pydantic.ConstrainedList`
* `pydantic.ConstrainedSet`
* `pydantic.ConstrainedStr`
* `pydantic.JsonWrapper`
* `pydantic.NoneBytes`
    * This was an alias to `None | bytes`.
* `pydantic.NoneStr`
    * This was an alias to `None | str`.
* `pydantic.NoneStrBytes`
    * This was an alias to `None | str | bytes`.
* `pydantic.Protocol`
* `pydantic.Required`
* `pydantic.StrBytes`
    * This was an alias to `str | bytes`.
* `pydantic.compiled`
* `pydantic.config.get_config`
* `pydantic.config.inherit_config`
* `pydantic.config.prepare_config`
* `pydantic.create_model_from_namedtuple`
* `pydantic.create_model_from_typeddict`
* `pydantic.dataclasses.create_pydantic_model_from_dataclass`
* `pydantic.dataclasses.make_dataclass_validator`
* `pydantic.dataclasses.set_validation`
*
~~~~

**[4]** `pydantic-docs/migration.md`

~~~~text
#### Patterns / regex on strings

Pydantic V1 used Python's regex library. Pydantic V2 uses the Rust [regex crate].
This crate is not just a "Rust version of regular expressions", it's a completely different approach to regular expressions.
In particular, it promises linear time searching of strings in exchange for dropping a couple of features (namely look arounds and backreferences).
We believe this is a tradeoff worth making, in particular because Pydantic is used to validate untrusted input where ensuring things don't accidentally run in exponential time depending on the untrusted input is important.
On the flipside, for anyone not using these features complex regex validation should be orders of magnitude faster because it's done in Rust and in linear time.

If you still want to use Python's regex library, you can use the [`regex_engine`](./api/config.md#pydantic.config.ConfigDict.regex_engine) config setting.

[regex crate]: https://github.com/rust-lang/regex
~~~~

**[5]** `pydantic-docs/concepts/config.md`

~~~~text
## Configuration on other supported types

If you are using [standard library dataclasses][dataclasses] or [`TypedDict`][typing.TypedDict] classes,
the configuration can be set in two ways:

* Using the `__pydantic_config__` class attribute:

    ```python
    from dataclasses import dataclass

    from pydantic import ConfigDict

    @dataclass
    class User:
        __pydantic_config__ = ConfigDict(strict=True)

        id: int
        name: str = 'John Doe'
    ```

* Using the [`@with_config`][pydantic.config.with_config] decorator (this avoids static type checking errors with
  [`TypedDict`][typing.TypedDict]):

    ```python
    from typing_extensions import TypedDict

    from pydantic import ConfigDict, with_config

    @with_config(ConfigDict(str_to_lower=True))
    class Model(TypedDict):
        x: str
    ```
~~~~

**C12 correct:**

**C12 faithful:**

**My note:**

---

## C13

**Question:** How can I turn on Pydantic strict mode for just one validation call, and how for just one field?

**Answer to score:**

~~~~text
You can enable strict mode for a single validation call by using the `strict=True` parameter within validation methods such as `model_validate()` or when using type adapters [1][2]. 

To enable it for a single field, you can set the `strict` parameter to `True` within the `Field()` function [1][4]. Note that the validation parameter setting takes priority over the field-level setting [1].
~~~~

**Expected answer:** For one call, pass strict=True to the validation method, for example model_validate(data, strict=True). For one field, declare it with Field(strict=True).

**Key points:**
- one call: strict=True on the validation method
- one field: Field(strict=True)

**Sources that were sent:**

**[1]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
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
[`Field()`][pydantic.Field] function to `True`. The [validation parameter](#as-a-validation-parameter)
takes priority over the field level setting.
~~~~

**[2]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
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
* [At the configuration level](#as-a-configuration-value) (with the possibility to override at the field level).
~~~~

**[3]** `pydantic-docs/why.md`

~~~~text
??? example "Example - Strict mode that's actually useful"

    ```python
    from datetime import datetime

    from pydantic import BaseModel, ValidationError

    class Meeting(BaseModel):
        when: datetime
        where: bytes

    m = Meeting.model_validate({'when': '2020-01-01T12:00', 'where': 'home'})
    print(m)
    #> when=datetime.datetime(2020, 1, 1, 12, 0) where=b'home'
    try:
        m = Meeting.model_validate(
            {'when': '2020-01-01T12:00', 'where': 'home'}, strict=True
        )
    except ValidationError as e:
        print(e)
        """
        2 validation errors for Meeting
        when
          Input should be a valid datetime [type=datetime_type, input_value='2020-01-01T12:00', input_type=str]
        where
          Input should be a valid bytes [type=bytes_type, input_value='home', input_type=str]
        """

    m_json = Meeting.model_validate_json(
        '{"when": "2020-01-01T12:00", "where": "home"}'
    )
    print(m_json)
    #> when=datetime.datetime(2020, 1, 1, 12, 0) where=b'home'
    ```

Tip: Learn more
See the [documentation on strict mode](concepts/strict_mode.md).

## Dataclasses, TypedDicts, and more

Pydantic provides four ways to create schemas and perform validation and serialization:
~~~~

**[4]** `pydantic-docs/concepts/strict_mode.md`

~~~~text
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
    [`pydantic.types.Strict`][pydantic.types.Strict]<br>
~~~~

**[5]** `pydantic-docs/concepts/strict_mode.md`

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
~~~~

**C13 correct:**

**C13 faithful:**

**My note:**

---

## C14

**Earlier messages:**
- user: Le Chatelier ka principle kya hai?
- assistant: Equilibrium system par stress aaye to wo aise shift hota hai ki equilibrium phir se ban jaye.

**Question:** Aur kaun se do stress usko shift kar sakte hain?

**Answer to score:**

~~~~text
Le Chatelier's principle ke anusar, concentration aur temperature mein badlav (changes) wo do mukhy stress hain jo equilibrium ko shift kar sakte hain [1].
~~~~

**Expected answer:** Concentration me change aur temperature me change.

**Key points:**
- concentration
- temperature

**Sources that were sent:**

**[1]** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`

~~~~text
13.3 Shifting Equilibria: Le Châtelier’s Principle
LEARNING OBJECTIVES
By the end of this section, you will be able to:
• Describe the ways in which an equilibrium system can be stressed
• Predict the response of a stressed equilibrium using Le Châtelier’s principle
A system at equilibrium is in a state of dynamic balance, with forward and reverse reactions taking place at equal
rates. If an equilibrium system is subjected to a change in conditions that affects these reaction rates differently (a
stress), then the rates are no longer equal and the system is not at equilibrium. The system will subsequently
experience a net reaction in the direction of greater rate (a shift) that will re-establish the equilibrium. This
phenomenon is summarized by Le Châtelier’s principle: if an equilibrium system is stressed, the system will
experience a shift in response to the stress that re-establishes equilibrium.
Reaction rates are affected primarily by concentrations, as described by the reaction’s rate law, and temperature, as
described by the Arrhenius equation. Consequently, changes in concentration and temperature are the two stresses
that can shift an equilibrium.
13.3 • Shifting Equilibria: Le Châtelier’s Principle 655
Effect of a Change in Concentration
If an equilibrium system is subjected to a change in the concentration of a reactant or product species, the rate of
either the forward or the reverse reaction will change. As an example, consider the equilibrium reaction
The rate laws for the forward and reverse reactions are
When this system is at equilibrium, the forward and reverse reaction rates are equal.
~~~~

**[2]** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`

~~~~text
As an example, consider the equilibrium reaction
The rate laws for the forward and reverse reactions are
When this system is at equilibrium, the forward and reverse reaction rates are equal.
If the system is stressed by adding reactant, either H2 or I2, the resulting increase in concentration causes the rate
of the forward reaction to increase, exceeding that of the reverse reaction:
The system will experience a temporary net reaction in the forward direction to re-establish equilibrium (the
equilibrium will shift right). This same shift will result if some product HI is removed from the system, which
decreases the rate of the reverse reaction, again resulting in the same imbalance in rates.
The same logic can be used to explain the left shift that results from either removing reactant or adding product to
an equilibrium system. These stresses both result in an increased rate for the reverse reaction
and a temporary net reaction in the reverse direction to re-establish equilibrium.
As an alternative to this kinetic interpretation, the effect of changes in concentration on equilibria can be
rationalized in terms of reaction quotients. When the system is at equilibrium,
If reactant is added (increasing the denominator of the reaction quotient) or product is removed (decreasing the
numerator), then Qc < Kc and the equilibrium will shift right. Note that the three different ways of inducing this stress
result in three different changes in the composition of the equilibrium mixture. If H2 is added, the right shift will
consume I2 and produce HI as equilibrium is re-established, yielding a mixture with a greater concentrations of H2
and HI and a lesser concentration of I2 than was present before.
~~~~

**[3]** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`

~~~~text
INTRODUCTION
CHAPTER 13
Fundamental Equilibrium Concepts
13.1 Chemical Equilibria
13.2 Equilibrium Constants
13.3 Shifting Equilibria: Le Châtelier’s Principle
13.4 Equilibrium Calculations
Imagine a beach populated with sunbathers and swimmers. As those basking in the sun get too
hot, they enter the surf to swim and cool off. As the swimmers tire, they return to the beach to rest. If the rate at
which sunbathers enter the surf were to equal the rate at which swimmers return to the sand, then the numbers
(though not the identities) of sunbathers and swimmers would remain constant. This scenario illustrates a dynamic
phenomenon known as equilibrium, in which opposing processes occur at equal rates. Chemical and physical
processes are subject to this phenomenon; these processes are at equilibrium when the forward and reverse
reaction rates are equal. Equilibrium systems are pervasive in nature; the various reactions involving carbon dioxide
dissolved in blood are examples (see Figure 13.1). This chapter provides a thorough introduction to the essential
aspects of chemical equilibria.
13.1 Chemical Equilibria
LEARNING OBJECTIVES
By the end of this section, you will be able to:
• Describe the nature of equilibrium systems
• Explain the dynamic nature of a chemical equilibrium
The convention for writing chemical equations involves placing reactant formulas on the left side of a reaction arrow
and product formulas on the right side. By this convention, and the definitions of “reactant” and “product,” a
chemical equation represents the reaction in question as proceeding from left to right.
~~~~

**[4]** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`

~~~~text
If H2 is added, the right shift will
consume I2 and produce HI as equilibrium is re-established, yielding a mixture with a greater concentrations of H2
and HI and a lesser concentration of I2 than was present before. If I2 is added, the new equilibrium mixture will
have greater concentrations of I2 and HI and a lesser concentration of H2. Finally, if HI is removed, the
concentrations of all three species will be lower when equilibrium is reestablished. Despite these differences in
composition, the value of the equilibrium constant will be the same after the stress as it was before (per the law of
mass action). The same logic may be applied for stresses involving removing reactants or adding product, in which
case Qc > Kc and the equilibrium will shift left.
For gas-phase equilibria such as this one, some additional perspectives on changing the concentrations of reactants
and products are worthy of mention. The partial pressure P of an ideal gas is proportional to its molar concentration
M,
and so changes in the partial pressures of any reactant or product are essentially changes in concentrations and
thus yield the same effects on equilibria. Aside from adding or removing reactant or product, the pressures
(concentrations) of species in a gas-phase equilibrium can also be changed by changing the volume occupied by the
system. Since all species of a gas-phase equilibrium occupy the same volume, a given change in volume will cause
the same change in concentration for both reactants and products.
~~~~

**[5]** `openstax-chemistry-2e/chapter-13-fundamental-equilibrium-concepts`

~~~~text
If the molar amounts of reactants and
products are different, a change in volume will shift the equilibrium in a direction that better “accommodates” the
volume change. In the second example, two moles of reactant (NO2) yield three moles of product (2NO + O2), and
so decreasing the system volume causes the equilibrium to shift left since the reverse reaction produces less gas (2
mol) than the forward reaction (3 mol). Conversely, increasing the volume of this equilibrium system would result in
a shift towards products.
LINK TO LEARNING
Check out this link (http://openstax.org/l/16equichange) to see a dramatic visual demonstration of how equilibrium
changes with pressure changes.

CHEMISTRY IN EVERYDAY LIFE
Equilibrium and Soft Drinks
The connection between chemistry and carbonated soft drinks goes back to 1767, when Joseph Priestley
(1733–1804) developed a method of infusing water with carbon dioxide to make carbonated water. Priestley’s
approach involved production of carbon dioxide by reacting oil of vitriol (sulfuric acid) with chalk (calcium
carbonate).
The carbon dioxide was then dissolved in water, reacting to produce hydrogen carbonate, a weak acid that
subsequently ionized to yield bicarbonate and hydrogen ions:
13.3 • Shifting Equilibria: Le Châtelier’s Principle 657
Effect of a Change in Temperature
Consistent with the law of mass action, an equilibrium stressed by a change in concentration will shift to reestablish equilibrium without any change in the value of the equilibrium constant, K.
~~~~

**C14 correct:**

**C14 faithful:**

**My note:**

---

## C15

**Question:** What arguments does the add_task() method of FastAPI's BackgroundTasks receive?

**Answer to score:**

~~~~text
The `.add_task()` method receives the following arguments:

* A task function to be run in the background [1].
* Any sequence of arguments that should be passed to the task function in order [1].
* Any keyword arguments that should be passed to the task function [1].
~~~~

**Expected answer:** The task function to run in the background, then any positional arguments for that function in order, then any keyword arguments for it.

**Key points:**
- the task function
- positional arguments for it, in order
- keyword arguments for it

**Sources that were sent:**

**[1]** `fastapi-docs/tutorial/background-tasks.md`

~~~~text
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

It is imported/included directly into FastAPI so that you can import it from `fastapi` and avoid accidentally importing the alternative `BackgroundTask` (without the `s` at the end) from `starlette.background`.
~~~~

**[2]** `fastapi-docs/tutorial/background-tasks.md`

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
~~~~

**[4]** `fastapi-docs/advanced/advanced-dependencies.md`

~~~~text
This was changed in version 0.110.0 to fix unhandled memory consumption from forwarded exceptions without a handler (internal server errors), and to make it consistent with the behavior of regular Python code.

### Background Tasks and Dependencies with `yield`, Technical Details

Before FastAPI 0.106.0, raising exceptions after `yield` was not possible, the exit code in dependencies with `yield` was executed *after* the response was sent, so [Exception Handlers](../tutorial/handling-errors.md#install-custom-exception-handlers) would have already run.

This was designed this way mainly to allow using the same objects "yielded" by dependencies inside of background tasks, because the exit code would be executed after the background tasks were finished.

This was changed in FastAPI 0.106.0 with the intention to not hold resources while waiting for the response to travel through the network.

Tip:

Additionally, a background task is normally an independent set of logic that should be handled separately, with its own resources (e.g. its own database connection).

So, this way you will probably have cleaner code.

If you used to rely on this behavior, now you should create the resources for background tasks inside the background task itself, and use internally only data that doesn't depend on the resources of dependencies with `yield`.

For example, instead of using the same database session, you would create a new database session inside of the background task, and you would obtain the objects from the database using this new session. And then instead of passing the object from the database as a parameter to the background task function, you would pass the ID of that object and then obtain the object again inside the background task function.
~~~~

**[5]** `fastapi-docs/reference/parameters.md`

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

**C15 correct:**

**C15 faithful:**

**My note:**

---

## C16

**Question:** In the study of how text chunk size affects RAG, which chunking level scored best on the mathematics textbook, and which did best on the narrative text?

**Answer to score:**

~~~~text
For the mathematics textbook, sentence-level chunking achieved the highest average retrieval score [1][4]. For the narrative text, paragraph-level chunking significantly outperformed all other methods [4].
~~~~

**Expected answer:** Mathematics textbook: paragraph-level chunking (sentence-level followed closely). Narrative text: sentence-level chunking.

**Key points:**
- mathematics textbook: paragraph-level
- narrative text: sentence-level

**Sources that were sent:**

**[1]** `arxiv-papers/2607.24767.pdf`

~~~~text
the RAG Pipeline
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

Figure 4: Results from Chunking a Mathematics Textbook
The results demonstrate that chunking strategy has a significant impact on retrieval performance, though this varies depending on the structure of the underlying text. For a mathematics textbook, paragraph-level chunking achieved the highest average retrieval score,
followedcloselybysentence-levelchunking. Thissuggeststhatforstructured,information-dense content, medium-sized chunks such as paragraphs provide the best balance between
precision and contextual completeness. Sentence-level chunks, while
~~~~

**[2]** `arxiv-papers/2607.24767.pdf`

~~~~text
chunks reduce storage overhead but may introduce irrelevant context, negatively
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

broader context improves the model’s ability to generate coherent and accurate responses.
In contrast, more fragmented or information-dense texts may benefit from smaller chunks,
whichallowformorepreciseretrievalatthecostofreducedcontextualcompleteness. This
highlightsanimportanttrade-offbetweenprecisionandcontext,suggestingthatchunksize
should not be treated as a fixed parameter, but rather as a configurable aspect of system
design.
These results point to several promising avenues for future research. One particularly
compelling direction is the further exploration of agentic or adaptive chunking, where the
chunks are dynamically segmented based on document structure, query intent, or retrieval
feedback. Such systems could adjust chunk granularity at indexing
~~~~

**[3]** `arxiv-papers/2607.24767.pdf`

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
Smaller chunks, such
~~~~

**[4]** `arxiv-papers/2607.24767.pdf`

~~~~text
score,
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
embeddings, increasing both storage requirements and indexing time. On the other hand,
larger chunks reduce storage overhead but may introduce irrelevant context, negatively
impactingretrievalqualityandintroducingunwantednoiseduringgeneration. Furthermore,
the use of agentic chunking introduces additional computational cost, as it requires a large
language model during
~~~~

**[5]** `arxiv-papers/2607.24767.pdf`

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

to store chunks of informational text, and a RAG model will then, given a prompt, find
relevant
~~~~

**C16 correct:**

**C16 faithful:**

**My note:**

---

## C17

**Question:** How can I turn on Pydantic strict mode for just one validation call, and how for just one field?

**Answer to score:**

~~~~text
To enable strict mode for a single validation call, you can use the `strict=True` parameter when calling validation methods on Pydantic models or type adapters [1][3].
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

**C17 correct:**

**C17 faithful:**

**My note:**

---

## C18

**Question:** How does Pydantic handle field validation errors?

**Answer to score:**

~~~~text
Pydantic raises a `ValidationError` whenever it finds an error in the data it is validating [1][2]. A single `ValidationError` is raised regardless of the number of errors found, and it contains information about all the errors that occurred [2].

When writing custom validation code, you should raise a `ValueError`, an `AssertionError`, or a `PydanticCustomError` instead of raising a `ValidationError` yourself [1][3]. These exceptions will be caught by Pydantic and used to populate the final `ValidationError` [1]. Raising a `ValueError` during validation results in a `value_error` type in the error details [5].
~~~~

**Expected answer:** It raises a ValidationError when it finds an error in the data it is validating. One exception is raised however many errors there are, and it holds the information about all of them.

**Key points:**
- raises ValidationError
- one exception with all the errors

**Sources that were sent:**

**[1]** `pydantic-docs/errors/errors.md`

~~~~text
Pydantic will raise a [`ValidationError`][pydantic_core.ValidationError] whenever it finds an error in the data it's validating.

Note:
Validation code should not raise the [`ValidationError`][pydantic_core.ValidationError] itself,
but rather raise a [`ValueError`][] or a [`AssertionError`][] (or subclass thereof) which will
be caught and used to populate the final [`ValidationError`][pydantic_core.ValidationError].

For more details, refer to the [dedicated section](../concepts/validators.md#raising-validation-errors)
of the validators documentation.

That [`ValidationError`][pydantic_core.ValidationError] will contain information about all the errors and how they happened.

You can access these errors in several ways:
~~~~

**[2]** `pydantic-docs/concepts/models.md`

~~~~text
## Error handling

Pydantic will raise a [`ValidationError`][pydantic_core.ValidationError] exception whenever it finds an error in the data it's validating.

A single exception will be raised regardless of the number of errors found, and that validation error
will contain information about all of the errors and how they happened.

See [Error Handling](../errors/errors.md) for details on standard and custom errors.

As a demonstration:

```python
from pydantic import BaseModel, ValidationError

class Model(BaseModel):
    list_of_ints: list[int]
    a_float: float

data = {
    'list_of_ints': ['1', 2, 'bad'],
    'a_float': 'not a float',
}

try:
    Model(**data)
except ValidationError as e:
    print(e)
    """
    2 validation errors for Model
    list_of_ints.2
      Input should be a valid integer, unable to parse string as an integer [type=int_parsing, input_value='bad', input_type=str]
    a_float
      Input should be a valid number, unable to parse string as a number [type=float_parsing, input_value='not a float', input_type=str]
    """
```
~~~~

**[3]** `pydantic-docs/concepts/validators.md`

~~~~text
## Raising validation errors

To raise a validation error, three types of exceptions can be used:

* [`ValueError`][]: this is the most common exception raised inside validators.
* [`AssertionError`][]: using the [assert][] statement also works, but be aware that these statements
  are skipped when Python is run with the [-O][] optimization flag.
* [`PydanticCustomError`][pydantic_core.PydanticCustomError]: a bit more verbose, but provides extra flexibility:

    ```python
    from pydantic_core import PydanticCustomError

    from pydantic import BaseModel, ValidationError, field_validator

    class Model(BaseModel):
        x: int

        @field_validator('x', mode='after')
        @classmethod
        def validate_x(cls, v: int) -> int:
            if v % 42 == 0:
                raise PydanticCustomError(
                    'the_answer_error',
                    '{number} is the answer!',
                    {'number': v},
                )
            return v

    try:
        Model(x=42 * 2)
    except ValidationError as e:
        print(e)
        """
        1 validation error for Model
        x
          84 is the answer! [type=the_answer_error, input_value=84, input_type=int]
        """
    ```

When a validator rejects data in production, [Logfire](../errors/troubleshooting.md) can record the
rejected value in its structured errors, so you can see what broke the rule.
~~~~

**[4]** `pydantic-docs/concepts/unions.md`

~~~~text
"""

try:
    DiscriminatedModel.model_validate({'x': {'x': {'x': {}}}})
except ValidationError as e:
    print(e)
    """
    1 validation error for DiscriminatedModel
    x.model.x.model.x.model.x
      Field required [type=missing, input_value={}, input_type=dict]
    """

# The data is still handled properly when valid:
data = {'x': {'x': {'x': 'a'}}}
m = DiscriminatedModel.model_validate(data)
print(m.model_dump())
#> {'x': {'x': {'x': 'a'}}}
```

1. `custom_error_type` is the `type` attribute of the `ValidationError` raised when validation fails.
2. `custom_error_message` is the `msg` attribute of the `ValidationError` raised when validation fails.
3. `custom_error_context` is the `ctx` attribute of the `ValidationError` raised when validation fails.

You can also simplify error messages by labeling each case with a [`Tag`][pydantic.types.Tag].
This is especially useful when you have complex types like those in this example:

```python {lint="skip"}
from typing import Annotated

from pydantic import AfterValidator, Tag, TypeAdapter, ValidationError

DoubledList = Annotated[list[int], AfterValidator(lambda x: x * 2)]
~~~~

**[5]** `pydantic-docs/errors/validation_errors.md`

~~~~text
## `value_error`

This error is raised when a `ValueError` is raised during validation:

```python
from pydantic import BaseModel, ValidationError, field_validator

class Model(BaseModel):
    x: str

    @field_validator('x')
    @classmethod
    def repeat_b(cls, v):
        raise ValueError()

try:
    Model(x='test')
except ValidationError as exc:
    print(repr(exc.errors()[0]['type']))
    #> 'value_error'
```
~~~~

**C18 correct:**

**C18 faithful:**

**My note:**

---

## C19

**Question:** In the Pydantic V2 migration table of deprecated and moved items, which moved to pydantic.deprecated and which moved to pydantic.v1?

**Answer to score:**

~~~~text
Based on the provided documents, the following items from Pydantic V1 were moved to `pydantic.deprecated` in Pydantic V2:

*   `pydantic.tools.schema_of` moved to `pydantic.deprecated.tools.schema_of` [4].
*   `pydantic.tools.parse_obj_as` moved to `pydantic.deprecated.tools.parse_obj_as` [4].
*   `pydantic.tools.schema_json_of` moved to `pydantic.deprecated.tools.schema_json_of` [4].
*   `pydantic.json.pydantic_encoder` moved to `pydantic.deprecated.json.pydantic_encoder` [4].

The provided sources do not list any items that moved to `pydantic.v1` in the migration table. However, the sources note that Pydantic V2 includes Pydantic V1 components as a submodule `pydantic.v1` [1][5].
~~~~

**Expected answer:** To pydantic.deprecated (11): tools.schema_of, tools.parse_obj_as, tools.schema_json_of, json.pydantic_encoder, validate_arguments, json.custom_pydantic_encoder, json.ENCODERS_BY_TYPE, json.timedelta_isoformat, decorator.validate_arguments, class_validators.validator, class_validators.root_validator. To pydantic.v1 (11, all from pydantic.utils): deep_update, GetterDict, lenient_issubclass, lenient_isinstance, is_valid_field, update_not_none, import_string, Representation, ROOT_KEY, smart_deepcopy, sequence_like.

**Key points:**
- all 11 names that moved to pydantic.deprecated
- all 11 names that moved to pydantic.v1

**Sources that were sent:**

**[1]** `fastapi-docs/how-to/migrate-from-pydantic-v1-to-pydantic-v2.md`

~~~~text
from v1 to v2.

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

This FastAPI support for `pydantic.v1` models was added in **FastAPI 0.119.0** and removed in **FastAPI 0.128.0**. It was meant to be a temporary aid for the migration to Pydantic
~~~~

**[2]** `pydantic-docs/migration.md`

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

See more about it on the
~~~~

**[3]** `pydantic-docs/version-policy.md`

~~~~text
## Pydantic V2

We will not intentionally make breaking changes in minor releases of V2.

Functionality marked as deprecated will not be removed until the next major V3 release.

Of course, some apparently safe changes and bug fixes will inevitably break some users' code &mdash; obligatory link to [xkcd](https://xkcd.com/1172/).

The following changes will **NOT** be considered breaking changes, and may occur in minor releases:

* Bug fixes that may result in existing code breaking, provided that such code was relying on undocumented features/constructs.
* Changing the format of JSON Schema [references](https://json-schema.org/understanding-json-schema/structuring#dollarref).
* Changing the `msg`, `ctx`, and `loc` fields of [`ValidationError`][pydantic_core.ValidationError] exceptions. `type` will not change &mdash; if you're programmatically parsing error messages, you should use `type`.
* Adding new keys to [`ValidationError`][pydantic_core.ValidationError] exceptions &mdash; e.g. we intend to add `line_number` and `column_number` to errors when validating JSON once we migrate to a new JSON parser.
* Adding new [`ValidationError`][pydantic_core.ValidationError] errors.
* Changing how `__repr__` behaves, even of public classes.
* The contents of the [core
~~~~

**[4]** `pydantic-docs/migration.md`

~~~~text
| [`pydantic.ValidationError`][pydantic_core.ValidationError] |
| `pydantic.utils.to_camel` | [`pydantic.alias_generators.to_pascal`][pydantic.alias_generators.to_pascal] |
| `pydantic.utils.to_lower_camel` | [`pydantic.alias_generators.to_camel`][pydantic.alias_generators.to_camel] |
| `pydantic.PyObject` | [`pydantic.ImportString`][pydantic.types.ImportString] |

## Deprecated and moved in Pydantic V2

| Pydantic V1 | Pydantic V2 |
| --- | --- |
| `pydantic.tools.schema_of` | `pydantic.deprecated.tools.schema_of` |
| `pydantic.tools.parse_obj_as` | `pydantic.deprecated.tools.parse_obj_as` |
| `pydantic.tools.schema_json_of` | `pydantic.deprecated.tools.schema_json_of` |
| `pydantic.json.pydantic_encoder` | `pydantic.deprecated.json.pydantic_encoder` |
| `pydantic.validate_arguments` |
~~~~

**[5]** `fastapi-docs/how-to/migrate-from-pydantic-v1-to-pydantic-v2.md`

~~~~text
# Migrate from Pydantic v1 to Pydantic v2

If you have an old FastAPI app, you might be using Pydantic version 1.

FastAPI version 0.100.0 had support for either Pydantic v1 or v2. It would use whichever you had installed.

FastAPI version 0.119.0 introduced partial support for Pydantic v1 from inside of Pydantic v2 (as `pydantic.v1`), to facilitate the migration to v2.

FastAPI 0.126.0 dropped support for Pydantic v1, while still supporting `pydantic.v1` for a little while.

FastAPI 0.128.0 dropped support for `pydantic.v1` as well, so the latest versions of FastAPI require Pydantic v2.

Warning:

The Pydantic team stopped support for Pydantic v1 for the latest versions of Python, starting with **Python 3.14**.

This includes `pydantic.v1`, which is no longer supported in Python 3.14 and above.

If you want to use the latest features of Python, you will need to make sure you use Pydantic v2.

If you have an old FastAPI app with Pydantic v1, here I'll show you how to migrate it to Pydantic v2, and the **features in FastAPI 0.119.0** to help you with a gradual migration.

## Official Guide

Pydantic has an official [Migration Guide](https://pydantic.dev/docs/validation/latest/get-started/migration/) from v1 to v2.

It also includes what has changed, how validations are now more correct and strict, possible caveats, etc.

You can read it to understand better what has changed.

## Tests

Make sure you
~~~~

**C19 correct:**

**C19 faithful:**

**My note:**

---

## C20

**Question:** I have the routes /users/me and /users/{user_id} in FastAPI. Which one must I declare first, and why?

**Answer to score:**

~~~~text
You must declare the path for `/users/me` before the one for `/users/{user_id}` [4]. This is because *path operations* are evaluated in order [4]. If you do not declare `/users/me` first, the path for `/users/{user_id}` would match `/users/me` and incorrectly "think" it is receiving a parameter `user_id` with a value of `"me"` [4].
~~~~

**Expected answer:** Declare /users/me first. Path operations are evaluated in order, so otherwise /users/{user_id} would also match /users/me and take "me" as the user_id.

**Key points:**
- /users/me is declared first
- reason: paths are matched in order, so /users/{user_id} would capture "me"

**Sources that were sent:**

**[1]** `fastapi-docs/tutorial/bigger-applications.md`

~~~~text
## `APIRouter`

Let's say the file dedicated to handling just users is the submodule at `/app/routers/users.py`.

You want to have the *path operations* related to your users separated from the rest of the code, to keep it organized.

But it's still part of the same **FastAPI** application/web API (it's part of the same "Python Package").

You can create the *path operations* for that module using `APIRouter`.
~~~~

**[2]** `fastapi-docs/tutorial/bigger-applications.md`

~~~~text
### Include the `APIRouter`s for `users` and `items`

Now, let's include the `router`s from the submodules `users` and `items`:

Note:

`users.router` contains the `APIRouter` inside of the file `app/routers/users.py`.

And `items.router` contains the `APIRouter` inside of the file `app/routers/items.py`.

With `app.include_router()` we can add each `APIRouter` to the main `FastAPI` application.

It will include all the routes from that router as part of it.

Note: Technical Details

FastAPI keeps the original `APIRouter` and its `APIRoute`s active when the router is included in the main application.

That means custom `APIRouter` and `APIRoute` subclasses can still participate after the router is included.

Tip:

You don't have to worry about performance when including routers.

This is designed to be lightweight and to avoid adding overhead to each request.

So it won't affect performance. ⚡
~~~~

**[3]** `fastapi-docs/tutorial/query-params.md`

~~~~text
## Multiple path and query parameters

You can declare multiple path parameters and query parameters at the same time, **FastAPI** knows which is which.

And you don't have to declare them in any specific order.

They will be detected by name:
~~~~

**[4]** `fastapi-docs/tutorial/path-params.md`

~~~~text
## Order matters

When creating *path operations*, you can find situations where you have a fixed path.

Like `/users/me`, let's say that it's to get data about the current user.

And then you can also have a path `/users/{user_id}` to get data about a specific user by some user ID.

Because *path operations* are evaluated in order, you need to make sure that the path for `/users/me` is declared before the one for `/users/{user_id}`:

Otherwise, the path for `/users/{user_id}` would match also for `/users/me`, "thinking" that it's receiving a parameter `user_id` with a value of `"me"`.

Similarly, you cannot redefine a path operation:

The first one will always be used since the path matches first.
~~~~

**[5]** `fastapi-docs/advanced/generate-clients.md`

~~~~text
## FastAPI App with Tags

In many cases, your FastAPI app will be bigger, and you will probably use tags to separate different groups of *path operations*.

For example, you could have a section for **items** and another section for **users**, and they could be separated by tags:
~~~~

**C20 correct:**

**C20 faithful:**

**My note:**
