## 1. Registry Core

- [x] 1.1 Define common executor metadata, permission, and result schemas.
- [x] 1.2 Implement executor registry service with capability-based lookup.
- [x] 1.3 Implement policy-aware executor availability checks.

## 2. Tool And MCP Configuration

- [x] 2.1 Add storage models and schemas for tool configurations.
- [x] 2.2 Add storage models and schemas for MCP server configurations.
- [x] 2.3 Add API routes for tool and MCP configuration management.

## 3. Skill Registry

- [x] 3.1 Implement configured skill directory scanning.
- [x] 3.2 Implement SKILL.md frontmatter and markdown body parsing.
- [x] 3.3 Implement skill reload, list, and inspect APIs.

## 4. Executors

- [x] 4.1 Register an LLM executor backed by the model provider factory.
- [x] 4.2 Add local tool executor adapter interfaces.
- [x] 4.3 Add MCP executor adapter placeholders with lazy startup semantics.

## 5. Verification

- [x] 5.1 Add tests for executor registry lookup and policy checks.
- [x] 5.2 Add tests for SKILL.md discovery with and without frontmatter.
- [x] 5.3 Add API tests for skill, tool, and MCP configuration routes.
