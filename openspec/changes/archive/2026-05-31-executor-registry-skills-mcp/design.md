## Context

The application must call multiple execution mechanisms: direct tools, MCP servers, SKILL.md-based instructions, language models, and later Deep Agents. Planning needs to choose among these capabilities, and orchestration needs to execute them with policy enforcement.

## Goals / Non-Goals

**Goals:**
- Provide a registry of available executor types and configured instances.
- Load Codex/Claude-style SKILL.md files from configured directories.
- Store MCP server configuration without starting every server at service boot.
- Expose management APIs for skills, MCP servers, and tool configurations.
- Enforce foundation execution policy before returning executors for use.

**Non-Goals:**
- Implement the full task DAG runtime.
- Implement Deep Agents execution itself.
- Build a public skill marketplace.
- Execute arbitrary MCP operations during registry discovery.

## Decisions

- Treat executors as typed adapters behind a common `execute` contract.
- Separate registry discovery from execution so configuration can be inspected safely.
- Parse SKILL.md frontmatter when present and fall back to directory name plus markdown body when absent.
- Store skill source path and derived metadata, not a mutable copy of the skill content, so reload reflects local file changes.
- Keep MCP server startup lazy and controlled by execution policy to avoid boot-time side effects.

## Risks / Trade-offs

- SKILL.md formats vary -> support a permissive parser and require normalized internal metadata.
- MCP tools may have side effects -> do discovery separately from execution and annotate required permissions.
- Too much registry abstraction can hide failures -> expose validation status and last load errors through APIs.

## Migration Plan

- Implement after foundation and model provider configuration.
- Start with local tools, LLM executor, MCP config records, and skill loading.
- Let the orchestration proposal add DeepAgent executor runtime behavior on top of the registry.
