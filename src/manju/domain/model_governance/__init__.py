"""Model Governance Context.

This context is responsible for selecting providers and models, and governing
how every model call point is bound and invoked. It is independent from the
Media Context (which never selects providers/models directly) and the Workflow
Context (which only stores ModelBinding snapshots).

The domain layer here must never depend on model SDKs, HTTP clients, environment
variables, or secrets. Those concerns live in the infrastructure layer.
"""
