# ADR-0005 — Provenance and immutable document versions

**Status:** accepted  
**Context:** recommendations must remain verifiable even after a source publishes a newer edition or a parser changes.  
**Decision:** each captured document version is immutable and records source, capture time, content hash, parser version and verification state. Recommendation evidence references an exact version and fragment.  
**Consequences:** storage requirements increase, but auditability and reproducibility improve. Retention and licensed-content restrictions must be enforced per source.
