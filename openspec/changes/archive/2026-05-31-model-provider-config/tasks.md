## 1. Data Model And API

- [x] 1.1 Add model provider storage models and Pydantic schemas.
- [x] 1.2 Implement provider management service methods.
- [x] 1.3 Add API routes for listing, creating, inspecting, updating, disabling, and validating providers.

## 2. Provider Adapters

- [x] 2.1 Implement OpenAI-compatible provider adapter.
- [x] 2.2 Implement Anthropic provider adapter.
- [x] 2.3 Implement model provider factory with role-based default selection.

## 3. Validation And Security

- [x] 3.1 Validate required provider fields and supported provider types.
- [x] 3.2 Resolve API key environment variables at runtime without persisting plaintext secrets.
- [x] 3.3 Mask secret values in API responses and logs.

## 4. Verification

- [x] 4.1 Add unit tests for provider validation and secret handling.
- [x] 4.2 Add unit tests for OpenAI-compatible and Anthropic factory behavior using mocked clients.
- [x] 4.3 Add API tests for provider management endpoints.
