export const LOCATION_PRESETS = [
  { value: 'р-к Садовод', label: 'р-к Садовод', branch: 'sadovod' },
  { value: 'ТЯК Москва', label: 'ТЯК Москва', branch: 'building' },
  { value: 'р-к Южные ворота', label: 'р-к Южные ворота', branch: 'building' },
  { value: 'Апрашка', label: 'Апрашка', branch: 'building' },
  { value: 'Северные ворота', label: 'Северные ворота', branch: 'building' },
  { value: 'Бывш. гостиница Хмельницкий', label: 'Бывш. гостиница Хмельницкий', branch: 'building' },
  { value: 'Свой вариант', label: 'Свой вариант', branch: 'custom' },
  { value: 'Поставщики из Китая', label: 'Поставщик из Китая', branch: 'custom' }
]

const MARKET_ALIASES = new Map([
  ['садовод', 'р-к Садовод'],
  ['р-к садовод', 'р-к Садовод'],
  ['рынок садовод', 'р-к Садовод'],
  ['тяк москва', 'ТЯК Москва'],
  ['южные ворота', 'р-к Южные ворота'],
  ['р-к южные ворота', 'р-к Южные ворота'],
  ['рынок южные ворота', 'р-к Южные ворота'],
  ['апрашка', 'Апрашка'],
  ['апраксин двор', 'Апрашка'],
  ['северные ворота', 'Северные ворота'],
  ['бывш. гостиница хмельницкий', 'Бывш. гостиница Хмельницкий'],
  ['гостиница хмельницкий', 'Бывш. гостиница Хмельницкий'],
  ['хмельницкий', 'Бывш. гостиница Хмельницкий'],
  ['поставщик из китая', 'Поставщики из Китая'],
  ['поставщики из китая', 'Поставщики из Китая'],
  ['свой вариант', 'Свой вариант']
])

export function resolveLocationPreset(nameOfPlace) {
  const normalized = String(nameOfPlace || '').trim().toLowerCase().replace(/\s+/g, ' ')
  if (!normalized) return 'р-к Садовод'
  return MARKET_ALIASES.get(normalized) || 'Свой вариант'
}

export function getLocationBranch(presetValue) {
  const found = LOCATION_PRESETS.find((item) => item.value === presetValue)
  return found ? found.branch : 'custom'
}
