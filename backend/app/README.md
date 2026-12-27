# Application package

The application package will be organized by domain modules. Suggested structure:

```text
app/
├── api/
├── core/
├── models/
├── schemas/
├── services/
├── modules/
│   ├── identity/
│   ├── business_profiles/
│   ├── source_registry/
│   ├── ingestion/
│   ├── legal_documents/
│   ├── change_detection/
│   ├── classification/
│   ├── applicability/
│   ├── impact_assessment/
│   ├── recommendations/
│   ├── notifications/
│   ├── reporting/
│   ├── administration/
│   └── ai_gateway/
└── main.py
```

This is a planned package map, not an implementation. Each module should expose explicit service interfaces and tests.
