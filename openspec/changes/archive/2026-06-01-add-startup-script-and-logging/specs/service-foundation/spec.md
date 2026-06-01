## ADDED Requirements

### Requirement: Local startup script
The system SHALL provide a project-level startup script for running the local FastAPI service.

#### Scenario: Service starts from the script
- **WHEN** a developer runs the project startup script from the repository
- **THEN** the script SHALL start the local FastAPI service using the configured host and port

#### Scenario: Startup summary is printed
- **WHEN** the startup script begins launching the service
- **THEN** it SHALL print the effective service address and debug mode before handing control to the service process

### Requirement: Configuration-driven service startup
The system SHALL use application settings when starting the local service instead of hard-coded runtime values.

#### Scenario: Host and port come from configuration
- **WHEN** `DEEPTASKS_HOST` or `DEEPTASKS_PORT` are set
- **THEN** the service startup SHALL bind Uvicorn to the configured host and port

#### Scenario: Debug mode controls development behavior
- **WHEN** debug mode is enabled in application settings
- **THEN** the service startup SHALL enable development-oriented logging and reload behavior

### Requirement: Startup and lifecycle logging
The system SHALL initialize consistent application logging during service startup and emit lifecycle diagnostics for local troubleshooting.

#### Scenario: Logging is configured before startup
- **WHEN** the service entrypoint starts
- **THEN** application logs SHALL include timestamp, severity, logger name, and message fields

#### Scenario: Startup lifecycle is logged
- **WHEN** the application lifecycle initializes persistence
- **THEN** the system SHALL log startup begin and successful persistence initialization

#### Scenario: Startup failure includes exception context
- **WHEN** application startup fails during lifecycle initialization
- **THEN** the system SHALL log the failure with exception context before the startup error propagates

#### Scenario: Shutdown lifecycle is logged
- **WHEN** the service shuts down
- **THEN** the system SHALL log application shutdown and persistence closure
