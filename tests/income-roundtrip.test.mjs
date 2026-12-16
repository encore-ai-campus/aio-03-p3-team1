import { test } from 'node:test'
import assert from 'node:assert/strict'
import { register } from 'node:module'

// Vite 설정만 대체한다. 변환·저장 함수는 실제 제품 코드를 실행한다.
register('data:text/javascript,' + encodeURIComponent(`
export async function load(url, context, nextLoad) {
  if (url.endsWith('/src/shared/config.js')) return {
    format: 'module', shortCircuit: true,
    source: 'export const apiBaseUrl="/"; export const isDemoMode=false;'
  }
  return nextLoad(url, context)
}`), import.meta.url)
const { fromConditions, toConditions, incomeBands } = await import('../src/shared/backend.js')
const { emptyMyProfile, fromJudgeProfile, toJudgeProfile, readMyProfile, writeMyProfile } =
  await import('../src/features/profile/benefitProfile.js')

function reload(profile) {
  const values = new Map()
  const storage = { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value) }
  writeMyProfile(storage, profile)
  return readMyProfile(storage, false)
}

for (const band of ['mid', 'high']) {
  test(`${band}: 서버 → 프로필 → 재접속에서도 세부 소득을 확정하지 않는다`, () => {
    const loaded = fromConditions({ personal: { income_band: band, income_code: null } })
    const local = reload(fromJudgeProfile({}, loaded, emptyMyProfile))
    const saved = toConditions(toJudgeProfile(local)).personal
    assert.equal(saved.income_band, band)
    assert.equal(saved.income_code, null)
  })
  test(`${band}: 서버의 미확인 코드가 오래된 세부 코드를 지운다`, () => {
    const loaded = fromConditions({ personal: { income_band: band, income_code: null } })
    const previous = { income: band, incomeCode: band === 'mid' ? 'JA0203' : 'JA0204' }
    const merged = { ...previous, ...loaded }
    assert.equal(toConditions(merged).personal.income_code, null)
    const local = fromJudgeProfile(previous, loaded, { ...emptyMyProfile, income: previous.incomeCode })
    assert.equal(toConditions(toJudgeProfile(reload(local))).personal.income_code, null)
  })
}
for (const [code, band] of Object.entries(incomeBands)) {
  test(`${code}: 사용자가 확인한 세부 소득은 재접속 후에도 유지한다`, () => {
    const loaded = fromConditions({ personal: { income_band: band, income_code: code } })
    const local = reload(fromJudgeProfile({}, loaded, emptyMyProfile))
    assert.equal(local.income, code)
    assert.equal(toConditions(toJudgeProfile(local)).personal.income_code, code)
  })
}
test('소득과 무관한 부분 업데이트는 기존 소득을 유지한다', () => {
  const local = fromJudgeProfile({}, fromConditions({ personal: { age_years: 29 } }),
    { ...emptyMyProfile, income: 'JA0202' })
  assert.equal(local.income, 'JA0202')
})
test('상담에서 넓은 소득 구간만 바꾸면 이전의 다른 세부 구간을 제거한다', () => {
  const local = fromJudgeProfile({ income: 'mid', incomeCode: 'JA0203' }, { income: 'high' },
    { ...emptyMyProfile, income: 'JA0203' })
  assert.equal(toConditions(toJudgeProfile(reload(local))).personal.income_code, null)
})
