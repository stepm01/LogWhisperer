import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Tests import Vitest explicitly, so RTL's global afterEach hook is unavailable.
afterEach(() => {
  cleanup()
})
