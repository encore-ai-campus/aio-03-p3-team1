const storageKey = 'benefit-guardian-service-v2'

export function initialSavedData() {
  return { saved: ['p3'], scheduled: [], docs: {} }
}

export function readSavedData(storage, allowedIds) {
  try {
    const raw = JSON.parse(storage.getItem(storageKey) || 'null')
    if (!Array.isArray(raw?.saved) || !Array.isArray(raw?.scheduled))
      return initialSavedData()
    const allowed = new Set(allowedIds)
    const keep = (ids) => [...new Set(ids.filter((id) => allowed.has(id)))]
    const docs = Object.fromEntries(
      Object.entries(raw.docs ?? {}).filter(
        ([id, checks]) =>
          allowed.has(id) &&
          checks &&
          typeof checks === 'object' &&
          !Array.isArray(checks),
      ),
    )
    return { saved: keep(raw.saved), scheduled: keep(raw.scheduled), docs }
  } catch {
    return initialSavedData()
  }
}

export function writeSavedData(storage, value) {
  try {
    storage.setItem(storageKey, JSON.stringify(value))
  } catch {
    // The demo still works in memory if browser storage is unavailable.
  }
}
