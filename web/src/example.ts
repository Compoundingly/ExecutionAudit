import log from '../../examples/synthetic-own-log.csv?raw'
import venue from '../../examples/synthetic-kraken-trades.csv?raw'
import type { Settings } from './types'

export const EXAMPLE = () => [
  new File([venue], 'synthetic-kraken-trades.csv'),
  new File([log], 'synthetic-own-log.csv'),
]
export const EXAMPLE_SETTINGS: Settings = { instruments: {}, files: {} }
