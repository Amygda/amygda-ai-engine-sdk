# Errors and what to do

Every SDK error derives from `AIEngineSDKError`. API errors (`ApiError` and subclasses) carry
`status_code`, `code`, `message`, `details` and `request_id`; quote the `request_id` when the
user needs to contact support.

```python
from amygda_ai_engine_sdk import (
    AIEngineSDKError,
    ApiError,
    AuthenticationError,
    CompatibilityError,
    ConfigurationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
    RunCancelled,
    RunFailed,
    RunTimeout,
    ServerError,
    ValidationError,
)

try:
    result = session.change_detection.tune(dataset, objective="f1")
except ValidationError as error:  # 422: bad config or unusable data
    print(error.message, error.errors, error.issues)
except RunFailed as error:  # the run itself failed on the server
    print(error.code, error.message, error.details, error.run.id)
```

| Error | Typical cause | What to do |
|---|---|---|
| `ConfigurationError` | `AIENGINE_API_KEY` not set, malformed base URL | ask the user to set the environment variable (see `setup.md`); do not ask for the key in chat |
| `CompatibilityError` | API and SDK versions incompatible | follow the message: usually `python -m pip install -U "amygda-ai-engine-sdk[plot] @ git+https://github.com/Amygda/amygda-ai-engine-sdk"` |
| `AuthenticationError` (401/403) | wrong, expired or revoked key; feature not allowed for this key | ask the user to check the key; never retry with guessed keys |
| `NotFoundError` (404) | session expired or deleted, wrong dataset/run id, unknown operation | `client.sessions()`; if the session is gone the data is gone: re-upload and say so |
| `ConflictError` (409) | name already used in the session, result requested before the run succeeded, dataset not ready | pick another name, `run.wait()`, `dataset.wait()` |
| `ValidationError` (422) | unknown config field, value out of bounds, missing required input (events, `state_labels`), mapping not confirmed, too few rows | read `error.issues` / `error.errors`; fix the config from `describe()`; never "fix" by dropping the user's requirement silently |
| `RateLimitError` (429) | too many requests or concurrent runs for this key | wait `error.retry_after` seconds; run fewer things in parallel (limits: `client.me().limits`) |
| `ServerError` (5xx) | server problem; 501 `dependency_missing` names an extra the server lacks | retry once later; for 501 choose an option that does not need it (e.g. `engine="native"`) and tell the user |
| `RunFailed` | the analysis raised on the server (`error.code`, `error.message`) | read the message: often data-related (flat signal, too few rows); change the input, not the numbers |
| `RunTimeout` | the client stopped waiting; the run continues | `session.get_run(run_id).wait()` later, or `run.cancel()` |
| `RunCancelled` | someone cancelled the run | ask before re-running |
| `DatasetFailed` / `DatasetTimeout` | a database load failed or is slow | read the message; narrow the query (`start`, `end`, `row_limit`) |
| `ValueError` from `upload` | file larger than the key's upload limit, unsupported extension | split by time or equipment, or convert to Parquet |
| `AttributeError` on `session.<module>.<operation>` | the server does not offer that module/operation | the message lists what it offers; check `client.describe()` |

Rules:

- Do not hide errors. Tell the user what failed, why (from the message), and what you will try.
- Do not work around a failed ai-engine run by computing the answer yourself. If you offer an
  outside-ai-engine fallback, label it as such and ask first.
- Warnings are not errors: a run can succeed with warnings that change the conclusion (small
  clusters, few events, unreliable forecasts). They belong in the answer.
