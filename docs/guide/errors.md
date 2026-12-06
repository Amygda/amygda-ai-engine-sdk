# When something goes wrong

Every error the SDK raises is an `AIEngineSDKError`, and its message says what to do.

| Error | Usually means |
|---|---|
| `ConfigurationError` | no API key set, or `AIENGINE_BASE_URL` is mistyped |
| `AuthenticationError` | the key is wrong, revoked or expired |
| `CompatibilityError` | the SDK and the AI Engine are too far apart; the message says which to update |
| `ValidationError` | a setting is out of range; the message names it |
| `RateLimitError` | too many requests at once; wait and retry |
| `RunFailed` | the analysis could not finish; the message says why |
| `RunTimeout` | the analysis is still running; it keeps going, so call `run.wait()` again |
| `DatasetFailed` | the file could not be read; the message says what is wrong with it |

Brief network problems are retried automatically.

To check a set of settings without running the analysis:

```python
session.change_detection.validate("tune", dataset, {"n_trials": 5000})
```

See [Errors](../reference/errors.md) for every error class.
