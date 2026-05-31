## Context

The application must support third-party model platforms but the first implementation is intentionally narrow: OpenAI-compatible APIs and Anthropic. This module should isolate provider details from intent, planning, execution, and evaluation services.

## Goals / Non-Goals

**Goals:**
- Store provider configuration safely using secret environment-variable references.
- Validate provider configuration before it is selected for runtime use.
- Build chat model instances through a single factory interface.
- Support default provider roles for intent recognition, planning, execution, and evaluation.

**Non-Goals:**
- Support every LangChain provider.
- Implement model routing optimization or cost-based dynamic selection.
- Store API keys directly in the database.

## Decisions

- Use a provider adapter interface with OpenAI-compatible and Anthropic implementations.
- Keep provider records in local storage so API consumers can manage them without editing files manually.
- Allow OpenAI-compatible providers to specify `base_url`, `api_key_env`, and model name because many third-party platforms share that protocol.
- Validate connectivity with an explicit validation API instead of doing network calls during every config read.
- Return masked configuration values through APIs so secret references are visible but secret values are not.

## Risks / Trade-offs

- Provider SDK behavior can vary -> keep provider-specific code isolated in adapters and cover config validation with tests.
- Connectivity validation may cost money or tokens -> use minimal validation requests and make validation explicit.
- Incorrect defaults could route expensive tasks to the wrong model -> store role-specific defaults and expose them through API.

## Migration Plan

- Implement after `core-service-foundation`.
- Use foundation storage and secret resolution.
- Later proposals consume only the provider factory interface.
