const storageKey = 'benefit-guardian-service-v2'

export function initialSavedData() {
  return { saved: ['p3'], scheduled: [], docs: {} }
}

export function readSavedData(storage, allowedIds) {
  try {
    const raw = JSON.parse(storage.getItem(storageKey) || 'null')
    if (!Array.isArray(raw?.saved) || !Array.isArray(raw?.scheduled))
      return initialSavedData()
    // allowedIds가 null이면(실제 공고 사용) 공고를 불러오기 전이라 id를 거르지 않는다.
    const allowed = allowedIds ? new Set(allowedIds) : null
    const ok = (id) => (allowed ? allowed.has(id) : typeof id === 'string')
    const keep = (ids) => [...new Set(ids.filter(ok))]
    const docs = Object.fromEntries(
      Object.entries(raw.docs ?? {}).filter(
        ([id, checks]) =>
          ok(id) &&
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
