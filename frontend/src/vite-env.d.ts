/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend base URL. Defaults to http://localhost:8000 (see src/api.ts). */
  readonly VITE_API_URL?: string
  /** "true" serves GET /api/anomalies from sample data until #63 is merged (see src/mocks/). */
  readonly VITE_MOCK_ANOMALIES?: string
  /** "true" serves POST /api/ask from a typed fixture until #69 is merged. */
  readonly VITE_MOCK_ASK?: string
  /** "true" enables query model selection with a backend implementing #152. */
  readonly VITE_ASK_MODEL_SELECTION?: string
  /** "true" enables a fixed, visibly labeled timeline fixture of #143's proposal. */
  readonly VITE_MOCK_HISTOGRAM?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
