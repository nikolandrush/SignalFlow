"""Per-source fetch adapters. `base.SourceAdapter` is the contract every
adapter implements; `registry.build_adapter()` selects one based on
`Source.config["adapter"]`."""
