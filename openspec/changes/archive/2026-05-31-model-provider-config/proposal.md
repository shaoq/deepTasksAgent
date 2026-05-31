## Why

Intent recognition, planning, execution, and evaluation all need a common way to configure and instantiate language models. Supporting OpenAI-compatible and Anthropic providers first covers the requested MVP while keeping later provider expansion localized.

## What Changes

- Add model provider configuration records for OpenAI-compatible and Anthropic providers.
- Add API endpoints to create, list, inspect, update, disable, and validate provider configurations.
- Add a model provider factory that returns runtime chat model instances from stored configuration.
- Add validation for provider type, base URL, default model, API key environment variable, timeout, and retry settings.
- Add a default provider selection mechanism for different roles such as intent, planning, execution, and evaluation.

## Capabilities

### New Capabilities
- `model-provider-configuration`: Model provider configuration and runtime model construction for OpenAI-compatible and Anthropic providers.

### Modified Capabilities

## Impact

- Depends on `core-service-foundation` for API, configuration, storage, and secret reference handling.
- Adds provider-specific dependencies only behind the integration layer.
- Enables later proposals to request a chat model without depending on provider-specific code.

## Dependencies

- `core-service-foundation`
