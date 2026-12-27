# ADR-0006 — Unified business profile for IP and small-business entities

**Status:** accepted  
**Context:** BMS targets both individual entrepreneurs and legal entities that qualify as small businesses. Their legal form and applicable conditions differ.  
**Decision:** represent the business subject as a common business profile with an explicit legal_form and extensible attributes. Keep person/user identity separate from the business entity.  
**Consequences:** applicability rules can be shared where appropriate and specialized by legal form, while access control and data minimization remain consistent.
