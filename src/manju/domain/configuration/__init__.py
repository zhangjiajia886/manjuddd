"""Configuration Context.

This context manages runtime configuration as a domain concept: a RuntimeConfig
aggregate composed of ConfigField entities, with secret values reduced to a
SecretValue value object that never carries plaintext on the read path.

The domain layer here must never read environment variables, touch the file
system, or depend on pydantic_settings. Loading and persistence belong to the
infrastructure layer (e.g. DotenvConfigStore); the Model Governance Context only
consumes a read-only "is the credential configured" view through an ACL.
"""
