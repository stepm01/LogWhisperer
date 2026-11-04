/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Backend base URL. Defaults to http://localhost:8000 (see src/api.ts). */
  readonly VITE_API_URL?: string
  /** "true" serves GET /api/anomalies from sample data until #63 is merged (see src/mocks/). */
  readonly VITE_MOCK_ANOMALIES?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
