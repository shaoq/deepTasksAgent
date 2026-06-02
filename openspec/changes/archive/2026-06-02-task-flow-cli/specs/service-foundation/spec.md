## MODIFIED Requirements

### Requirement: Local startup script
The system SHALL provide a project-level startup path for running the local FastAPI service through the CLI and startup script.

#### Scenario: Service starts from the script
- **WHEN** a developer runs the project startup script from the repository
- **THEN** the script SHALL start the local FastAPI service using the configured host and port

#### Scenario: Service starts from the CLI serve command
- **WHEN** a developer runs `deeptasks serve`
- **THEN** the command SHALL start the local FastAPI service using the configured host and port

#### Scenario: Legacy CLI startup remains compatible
- **WHEN** a developer runs the existing bare `deeptasks` command during the compatibility period
- **THEN** the command SHALL continue to start the local FastAPI service or provide a documented compatibility path that does not silently break service startup

#### Scenario: Startup summary is printed
- **WHEN** the startup script or CLI serve command begins launching the service
- **THEN** it SHALL print the effective service address and debug mode before handing control to the service process
