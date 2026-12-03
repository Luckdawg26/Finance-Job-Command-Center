// Run from the project root with Node 24+: node --test frontend/tests/refresh-errors.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { stripTypeScriptTypes } from 'node:module'
import { api, errorMessage, latestTriggerCheck, pollTriggerScan, responseError, scanJobActive, settlePanels, reloadNotice, triggerScanNotice } from '../src/api.ts'

const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8')
const styles = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
const pollingStart = '  useEffect(() => {\n    if (!scanJobActive(scanJob))'
function declaration(start, end) {
  const from = app.indexOf(start)
  const to = app.indexOf(end, from)
  assert.ok(from >= 0 && to > from, `Missing handler ${start}`)
  return stripTypeScriptTypes(app.slice(from, to))
}

async function withFetch(mock, run) {
  const original = globalThis.fetch
  globalThis.fetch = mock
  try { await run() } finally { globalThis.fetch = original }
}

// These tests evaluate the actual App handlers, not copies of their implementation.
function makeApp({ failures = new Set(), initialJob = null, startJob = { job_id: 'job-1', state: 'queued', started_at: '2026-12-03T15:00:00Z' }, statusJob = { job_id: null, state: 'idle' } } = {}) {
  const state = { dashboard: 'saved dashboard', jobs: 'saved jobs', sources: 'saved sources', gmail: 'saved Gmail', accounts: 'saved accounts', sec: 'saved SEC', coverage: 'saved coverage', lists: { companies: null, partners: null }, triggerErrors: {}, errors: [], loadedAt: null, loading: false, starting: false, scanJob: initialJob, statusError: null, toast: null }
  const called = [], notices = []
  const refs = { scanJobRef: { current: initialJob }, scanStartPending: { current: false }, trackedScanJob: { current: null }, finishedScanJobs: { current: new Set() }, scanNoticeVersion: { current: 0 }, scanRequestVersion: { current: 0 }, mounted: { current: true } }
  const fakeApi = async (path, options = {}) => {
    called.push({ path, options })
    if (failures.has(path)) throw new Error('Unavailable')
    if (path === '/triggers/scan/start') {
      if (startJob instanceof Error) throw startJob
      return typeof startJob === 'function' ? startJob() : startJob
    }
    if (path === '/triggers/scan/status') {
      if (statusJob instanceof Error) throw statusJob
      return typeof statusJob === 'function' ? statusJob() : statusJob
    }
    return path.startsWith('/triggers?') ? { last_scan: null, last_attempt: null, sec_ready: true, leads: [{ id: path.includes('partners') ? 2 : 1 }] } : `new:${path}`
  }
  const setter = key => value => { state[key] = typeof value === 'function' ? value(state[key]) : value }
  const setToast = value => { state.toast = value; if (value) notices.push(value) }
  const args = { api: fakeApi, errorMessage, latestTriggerCheck, scanJobActive, settlePanels, reloadNotice, triggerScanNotice, ...refs, setDashboard: setter('dashboard'), setJobs: setter('jobs'), setSources: setter('sources'), setGmail: setter('gmail'), setAccounts: setter('accounts'), setSec: setter('sec'), setCoverage: setter('coverage'), setTriggerLists: setter('lists'), setTriggerErrors: setter('triggerErrors'), setRefreshErrors: setter('errors'), setLastLoadedAt: setter('loadedAt'), setLoading: setter('loading'), setStartingScan: setter('starting'), setScanJob: setter('scanJob'), setScanStatusError: setter('statusError'), setToast, notify: (message, severity) => setToast({ message, severity }) }
  const code = declaration('  const loadTriggers = async', '  useEffect(')
    + declaration('  const reloadScanPanels = async', pollingStart)
    + declaration('  const load = async', '  useEffect(() => { void reloadSavedData(false)')
    + declaration('  const runTriggerScan = async', '  const openJob = async')
    + '; return { load, loadTriggers, runTriggerScan, recoverScanStatus, acceptScanStatus, reloadSavedData, reloadScanPanels };'
  const handlers = new Function(...Object.keys(args), code)(...Object.values(args))
  // Observe actual completion GETs rather than substituting a copied refresh implementation.
  return { state, called, notices, refs, fakeApi, ...handlers, accept: handlers.acceptScanStatus, refreshCount: () => called.filter(call => call.path === '/accounts').length }
}

async function flush() { for (let i = 0; i < 30; i++) await Promise.resolve() }
async function withTimers(run) {
  const originalSet = globalThis.setTimeout, originalClear = globalThis.clearTimeout
  const timers = new Map(), delays = []
  let id = 0
  globalThis.setTimeout = (callback, delay) => { timers.set(++id, callback); delays.push(delay); return id }
  globalThis.clearTimeout = timer => timers.delete(timer)
  const clock = { timers, delays, fire: async () => {
    const entry = timers.entries().next().value
    assert.ok(entry, 'Expected a scheduled poll')
    timers.delete(entry[0]); entry[1](); await flush()
  } }
  try { await run(clock) } finally { globalThis.setTimeout = originalSet; globalThis.clearTimeout = originalClear }
}
function actualPollEffect(scanJob, apiMock, acceptScanStatus, mounted, setScanStatusError) {
  let cleanup
  const useEffect = callback => { cleanup = callback() }
  const args = { scanJob, api: apiMock, acceptScanStatus, mounted, setScanStatusError, scanJobActive, pollTriggerScan, errorMessage, useEffect }
  new Function(...Object.keys(args), declaration(pollingStart, '  const load = async'))(...Object.values(args))
  return cleanup
}

const oldSuccess = { at: '2026-11-27T17:00:00Z', status: 'success', scanned_filings: 13 }
const latestPartial = { at: '2026-12-03T17:00:00Z', status: 'partial', scanned_filings: 204, candidates: 821, enriched: 600, errors: ['Metadata incomplete'] }
const completeResult = { at: '2026-12-03T18:00:00Z', status: 'success', scanned_filings: 333, candidates: 821, enriched: 821, scope: { complete: true, coverage: { restatement: { complete: true } } }, errors: [] }
const activeJob = { job_id: 'job-1', state: 'running', started_at: '2026-12-03T17:30:00Z', progress: { phase: 'enrichment', trigger: 'cfo_departure', trigger_index: 3, triggers_total: 6, scanned_filings: 333, candidates_total: 821, candidates_processed: 200, sec_requests: 123 } }

test('FastAPI detail strings and validation arrays become readable messages', async () => {
  assert.equal((await responseError(new Response(JSON.stringify({ detail: 'SEC feed is unavailable' }), { status: 503 }))).message, 'SEC feed is unavailable')
  assert.equal((await responseError(new Response(JSON.stringify({ detail: [
    { loc: ['body', 'email'], msg: 'Invalid email', type: 'value_error' },
    { loc: ['body', 'name'], msg: 'Field required', type: 'missing' },
  ] }), { status: 422 }))).message, 'email: Invalid email; name: Field required')
})

test('plain-text, nested JSON and empty HTTP errors remain usable', async () => {
  assert.equal((await responseError(new Response('Gateway unavailable', { status: 502 }))).message, 'Gateway unavailable')
  assert.equal((await responseError(new Response(JSON.stringify({ detail: { errors: ['Feed timed out', 'Metadata failed'] } }), { status: 500 }))).message, 'Feed timed out; Metadata failed')
  assert.equal((await responseError(new Response('', { status: 500 }))).message, 'Request failed (500)')
})

test('API always bypasses caches and retains caller headers', async () => {
  await withFetch(async (url, options) => {
    assert.equal(url, '/api/triggers?kind=companies')
    assert.equal(options.cache, 'no-store')
    assert.equal(options.headers.get('X-Test'), 'present')
    assert.equal(options.headers.get('Content-Type'), 'application/json')
    return new Response(JSON.stringify({ leads: [] }), { headers: { 'Content-Type': 'application/json' } })
  }, async () => assert.deepEqual(await api('/triggers?kind=companies', { cache: 'force-cache', headers: new Headers({ 'X-Test': 'present' }) }), { leads: [] }))
})

test('API accepts 202 job responses without treating them as terminal scan results', async () => {
  await withFetch(async (url, options) => {
    assert.equal(url, '/api/triggers/scan/start'); assert.equal(options.method, 'POST')
    return new Response(JSON.stringify({ job_id: 'job-1', state: 'queued' }), { status: 202, headers: { 'Content-Type': 'application/json' } })
  }, async () => assert.deepEqual(await api('/triggers/scan/start', { method: 'POST' }), { job_id: 'job-1', state: 'queued' }))
})

test('uploads use shared API errors and do not force a JSON content type', async () => {
  const body = new FormData()
  body.append('file', new Blob(['resume']), 'resume.txt')
  await withFetch(async (_url, options) => {
    assert.equal(options.body, body); assert.equal(options.headers.has('Content-Type'), false); assert.equal(options.cache, 'no-store')
    return new Response(JSON.stringify({ detail: 'Invalid upload' }), { status: 422 })
  }, async () => assert.rejects(api('/profile/resume', { method: 'POST', body }), /Invalid upload/))
})

test('panel fan-out applies successes and retains failed panel state', async () => {
  const state = { jobs: 'old jobs', gmail: 'old Gmail', triggers: 'old leads' }
  let release
  const pending = settlePanels([
    { label: 'Jobs', run: async () => { state.jobs = 'new jobs' } },
    { label: 'Gmail status', run: async () => { throw new Error('Sign-in failed') } },
    { label: 'Trigger leads', run: async () => { await new Promise(resolve => { release = resolve }); state.triggers = 'new leads' } },
    { label: 'Synchronous error', run: () => { throw new Error('Unexpected failure') } },
  ])
  await flush(); release()
  assert.deepEqual(await pending, ['Gmail status: Sign-in failed', 'Synchronous error: Unexpected failure'])
  assert.deepEqual(state, { jobs: 'new jobs', gmail: 'old Gmail', triggers: 'new leads' })
})

test('operation success never overwrites reload failure with green success', () => {
  const notice = reloadNotice('Candidate profile saved.', ['Gmail status: unavailable'])
  assert.equal(notice.severity, 'error'); assert.match(notice.message, /profile saved/)
  assert.match(notice.message, /reload incomplete/); assert.match(notice.message, /Gmail status: unavailable/)
  assert.equal(reloadNotice('Partial scan.', [], 'warning').severity, 'warning')
  assert.equal(reloadNotice('Scan failed.', [], 'error').severity, 'error')
})

test('scan notices preserve legacy success/partial/error/unknown behavior and limit scope claims', () => {
  const counts = { scanned_filings: 12, candidates: 3, created: 1, updated: 2, partner_signals: 4, seconds: 5 }
  const success = triggerScanNotice({ ...counts, status: 'success', errors: [] })
  assert.equal(success.severity, 'success'); assert.match(success.message, /12 filings checked/)
  assert.match(success.message, /not comprehensive coverage/); assert.match(success.message, /legacy result does not confirm completion/)
  const partial = triggerScanNotice({ ...counts, status: 'partial', errors: ['Some filings could not be classified'] })
  assert.equal(partial.severity, 'warning'); assert.match(partial.message, /Some filings could not be classified/)
  assert.match(partial.message, /Saved leads are retained/)
  const failed = triggerScanNotice({ ...counts, status: 'error', errors: ['SEC feed unavailable'] })
  assert.equal(failed.severity, 'error'); assert.match(failed.message, /SEC feed unavailable/)
  assert.equal(triggerScanNotice({ ...counts, status: 'unexpected' }).severity, 'error')
  assert.equal(triggerScanNotice({ ...counts, status: 'success', errors: ['Inconsistent response'] }).severity, 'warning')
  assert.equal(triggerScanNotice({ ...counts, status: 'success', scope: { complete: false } }).severity, 'warning')
  const complete = triggerScanNotice(completeResult)
  assert.equal(complete.severity, 'success'); assert.match(complete.message, /Completed configured trigger queries, date windows and candidate processing/)
  assert.match(complete.message, /821\/821/); assert.match(complete.message, /not comprehensive coverage of the entire market/)
})

test('actual latest-check binding uses Dec 3 partial date/counts, never Nov 27 successful history', () => {
  const code = declaration('  const latestCheck = latestTriggerCheck', '  useEffect(')
  const data = { last_scan: oldSuccess, last_attempt: latestPartial }
  const check = new Function('triggerData', 'scanJob', 'latestTriggerCheck', code + ';return latestCheck')(data, null, latestTriggerCheck)
  assert.equal(check.at, latestPartial.at); assert.equal(check.scanned_filings, 204); assert.equal(check.status, 'partial')
  assert.equal(triggerScanNotice(check.scan).severity, 'warning')
  const absent = latestTriggerCheck(null)
  assert.equal(absent.at, undefined); assert.equal(absent.scanned_filings, undefined)
  assert.equal(latestTriggerCheck({ ...latestPartial, scanned_filings: 0 }).scanned_filings, 0)
})

test('active and failed checks use real job timestamps and own counts; no invented current date', () => {
  const running = latestTriggerCheck(oldSuccess, activeJob)
  assert.equal(running.at, activeJob.started_at); assert.equal(running.status, 'running'); assert.equal(running.scanned_filings, 333)
  assert.equal(latestTriggerCheck(oldSuccess, { job_id: 'q', state: 'queued' }).at, undefined)
  assert.equal(latestTriggerCheck(oldSuccess, { job_id: 'q', state: 'queued' }).scanned_filings, undefined)
  const failed = latestTriggerCheck(oldSuccess, { job_id: 'failed', state: 'failed', updated_at: '2026-12-03T19:00:00Z', result: null })
  assert.equal(failed.at, '2026-12-03T19:00:00Z'); assert.equal(failed.status, 'error'); assert.equal(failed.scanned_filings, undefined)
  const complete = latestTriggerCheck(latestPartial, { job_id: 'done', state: 'completed', result: completeResult })
  assert.equal(complete.at, completeResult.at); assert.equal(complete.scanned_filings, 333)
  assert.equal(latestTriggerCheck(completeResult, { job_id: 'older', state: 'completed', result: oldSuccess }).at, completeResult.at)
  assert.equal(latestTriggerCheck(null, { job_id: 'failed', state: 'failed', result: completeResult }).scan.status, 'error')
  const unknownTime = latestTriggerCheck(oldSuccess, { job_id: 'failed', state: 'failed', result: null })
  assert.equal(unknownTime.status, 'error'); assert.equal(unknownTime.at, undefined); assert.equal(unknownTime.scanned_filings, undefined)
})

test('actual App load recovers status, reloads both lists and independently settles panel failures', async () => {
  const { load, state, called } = makeApp({ failures: new Set(['/gmail/status', '/sec/status']) })
  const errors = await load()
  assert.equal(errors.length, 2); assert.equal(state.jobs, 'new:/jobs?limit=250')
  assert.equal(state.gmail, 'saved Gmail'); assert.equal(state.sec, 'saved SEC')
  assert.ok(state.lists.companies.leads.length && state.lists.partners.leads.length)
  assert.ok(called.some(call => call.path === '/triggers/scan/status'))
  assert.ok(!called.some(call => call.options.method === 'POST' || /discovery|scan\/start/.test(call.path)))
  assert.equal(state.loadedAt, null); assert.equal(state.loading, false)
})

test('actual trigger loader rejects visibly while retaining old leads; full load resolves failures safely', async () => {
  const { load, loadTriggers, state } = makeApp({ failures: new Set(['/triggers?kind=companies']) })
  state.lists.companies = { leads: [{ id: 99 }] }
  await assert.rejects(loadTriggers('companies'), /Unavailable/)
  assert.equal(state.lists.companies.leads[0].id, 99); assert.equal(state.triggerErrors.companies, 'Unavailable')
  assert.match((await load()).join('; '), /Company trigger leads: Unavailable/)
  assert.equal(state.lists.companies.leads[0].id, 99); assert.equal(state.loading, false)
})

test('actual full load moves saved-data reload timestamp only on complete success', async () => {
  const app = makeApp(); assert.deepEqual(await app.load(), []); assert.ok(app.state.loadedAt instanceof Date)
  const failure = makeApp({ statusJob: new Error('Status unavailable') })
  assert.match((await failure.load()).join('; '), /SEC scan status: Status unavailable/)
  assert.equal(failure.state.loadedAt, null); assert.equal(failure.state.statusError, 'Status unavailable')
  assert.equal(failure.state.jobs, 'new:/jobs?limit=250')
})

test('actual start returns as soon as queued/running is accepted, without result notice or panel reload', async () => {
  for (const state of ['queued', 'running']) {
    const app = makeApp({ startJob: { ...activeJob, state } })
    await app.runTriggerScan()
    assert.equal(app.state.starting, false); assert.equal(app.state.scanJob.state, state)
    assert.equal(app.notices.length, 0); assert.equal(app.called.length, 1)
    assert.equal(app.called[0].path, '/triggers/scan/start'); assert.equal(app.called[0].options.method, 'POST')
    await app.runTriggerScan(); assert.equal(app.called.length, 1, 'active jobs must not be started again')
  }
})

test('actual start guards double clicks while request is pending and reports HTTP/API failure without false date', async () => {
  let release
  const app = makeApp({ startJob: () => new Promise(resolve => { release = resolve }) })
  const first = app.runTriggerScan(); await app.runTriggerScan()
  assert.equal(app.called.length, 1); assert.equal(app.state.starting, true)
  release({ job_id: 'job-1', state: 'queued' }); await first
  assert.equal(app.state.starting, false)
  const failure = makeApp({ startJob: new Error('SEC service unavailable') })
  await failure.runTriggerScan()
  assert.equal(failure.state.starting, false); assert.equal(failure.state.scanJob, null)
  assert.equal(failure.notices[0].severity, 'error'); assert.match(failure.notices[0].message, /SEC service unavailable/)
  assert.match(failure.notices[0].message, /Start was not confirmed/); assert.equal(failure.called.length, 1)
})

test('actual start acceptance invalidates overlapping recovery so stale idle cannot hide an active job', async () => {
  let releaseStart, releaseStatus
  const app = makeApp({ startJob: () => new Promise(resolve => { releaseStart = resolve }), statusJob: () => new Promise(resolve => { releaseStatus = resolve }) })
  const start = app.runTriggerScan()
  const recovery = app.recoverScanStatus()
  releaseStart(activeJob); await start
  releaseStatus({ job_id: null, state: 'idle' }); await recovery
  assert.equal(app.state.scanJob.state, 'running'); assert.equal(app.refs.trackedScanJob.current, 'job-1')
  assert.equal(app.notices.length, 0)
})

test('actual terminal callbacks show success/partial/error once and refresh relevant stored panels only', async () => {
  for (const result of [completeResult, latestPartial, { ...latestPartial, status: 'error' }]) {
    const app = makeApp()
    await app.runTriggerScan()
    const terminal = { job_id: 'job-1', state: result.status === 'error' ? 'failed' : 'completed', result }
    await Promise.all([app.accept(terminal), app.accept(terminal)])
    assert.equal(app.notices.length, 1); assert.equal(app.notices[0].severity, triggerScanNotice(result).severity)
    assert.equal(app.refreshCount(), 1)
    assert.ok(app.called.some(call => call.path === '/accounts'))
    assert.ok(app.called.some(call => call.path === '/dashboard'))
    assert.ok(app.called.some(call => call.path === '/triggers?kind=companies'))
    assert.ok(app.called.some(call => call.path === '/triggers?kind=partners'))
    assert.ok(!app.called.some(call => /discovery/.test(call.path)))
    await app.accept(activeJob)
    assert.equal(app.state.scanJob.state, terminal.state, 'delayed active response cannot revive a completed job')
  }
})

test('actual terminal reload failure remains red and missing terminal result never fabricates success', async () => {
  const app = makeApp({ failures: new Set(['/accounts']) })
  await app.runTriggerScan(); await app.accept({ job_id: 'job-1', state: 'completed', result: completeResult })
  assert.equal(app.notices[0].severity, 'error'); assert.match(app.notices[0].message, /Accounts: Unavailable/)
  assert.ok(app.state.lists.companies.leads.length, 'independent trigger list still updated')
  const missing = makeApp({ startJob: { job_id: 'job-1', state: 'failed', updated_at: '2026-12-03T19:00:00Z', result: null } })
  await missing.runTriggerScan(); assert.equal(missing.notices[0].severity, 'error')
  assert.match(missing.notices[0].message, /without a recorded result/)
})

test('actual initial-load/Reload saved data recovery tracks active jobs without POST and announces completion once', async () => {
  const recovered = makeApp({ statusJob: activeJob })
  await recovered.reloadSavedData(false)
  assert.equal(recovered.state.scanJob.state, 'running'); assert.equal(recovered.refs.trackedScanJob.current, 'job-1')
  assert.equal(recovered.notices.length, 0); assert.ok(recovered.called.every(call => call.options.method !== 'POST'))
  await recovered.accept({ job_id: 'job-1', state: 'completed', result: completeResult })
  assert.equal(recovered.notices.length, 1)
  const historical = makeApp({ statusJob: { job_id: 'historic', state: 'completed', result: oldSuccess } })
  await historical.reloadSavedData(false)
  assert.equal(historical.notices.length, 0, 'historical terminal jobs do not repeat result notices on browser refresh')
  const secondRecovery = makeApp({ statusJob: { ...activeJob, state: 'queued' } })
  await secondRecovery.reloadSavedData()
  assert.equal(secondRecovery.state.scanJob.state, 'queued'); assert.ok(secondRecovery.called.every(call => call.options.method !== 'POST'))
})

test('actual Reload saved data does not overwrite a newly tracked terminal notice or repeat refresh side effects', async () => {
  let status = activeJob
  const app = makeApp({ statusJob: () => status })
  await app.reloadSavedData(false)
  status = { job_id: 'job-1', state: 'completed', result: latestPartial }
  await app.reloadSavedData()
  assert.equal(app.notices.length, 1); assert.equal(app.notices[0].severity, 'warning')
  assert.match(app.notices[0].message, /partial/)
  const scansBefore = app.called.filter(call => call.path === '/accounts').length
  await app.recoverScanStatus()
  assert.equal(app.notices.length, 1)
  assert.equal(app.called.filter(call => call.path === '/accounts').length, scansBefore)
})

test('actual polling effect reads every three seconds only while active, displays running progress and stops at completion', async () => {
  await withTimers(async clock => {
    const app = makeApp()
    await app.accept({ ...activeJob, state: 'queued' })
    const jobs = [activeJob, { job_id: 'job-1', state: 'completed', result: completeResult }]
    const reads = []
    const cleanup = actualPollEffect(app.state.scanJob, async (path, options) => { reads.push({ path, options }); return jobs.shift() }, app.accept, app.refs.mounted, value => { app.state.statusError = value })
    assert.equal(clock.timers.size, 1); assert.deepEqual(clock.delays, [3000]); assert.equal(reads.length, 0)
    await clock.fire()
    assert.equal(app.state.scanJob.progress.phase, 'enrichment'); assert.equal(app.state.scanJob.progress.candidates_processed, 200)
    assert.equal(clock.timers.size, 1); assert.equal(app.notices.length, 0)
    await clock.fire()
    assert.equal(clock.timers.size, 0); assert.equal(app.notices.length, 1)
    assert.equal(reads[0].path, '/triggers/scan/status'); assert.ok(reads[0].options.signal instanceof AbortSignal)
    cleanup(); assert.equal(reads[0].options.signal.aborted, true)
    for (const state of ['idle', 'completed', 'failed']) assert.equal(actualPollEffect({ job_id: 'x', state }, app.fakeApi, app.accept, app.refs.mounted, () => {}), undefined)
    assert.equal(clock.timers.size, 0)
  })
})

test('polling retries status errors without inferring completion and stops on failed terminal outcome', async () => {
  await withTimers(async clock => {
    let count = 0
    const errors = [], statuses = []
    const cleanup = pollTriggerScan(async () => { if (++count === 1) throw new Error('Network down'); return { job_id: 'job-1', state: 'failed', result: null } }, async job => { statuses.push(job) }, error => errors.push(errorMessage(error)))
    await clock.fire(); assert.deepEqual(errors, ['Network down']); assert.equal(statuses.length, 0); assert.equal(clock.timers.size, 1)
    await clock.fire(); assert.equal(statuses[0].state, 'failed'); assert.equal(clock.timers.size, 0); cleanup()
  })
})

test('actual poll cleanup cancels the timer and aborts in-flight read; unmounted callbacks have no side effects', async () => {
  await withTimers(async clock => {
    const app = makeApp()
    let unmount
    const useEffect = callback => { unmount = callback() }
    new Function('useEffect', 'mounted', declaration('  useEffect(() => { mounted.current = true;', '  const loadTriggers = async'))(useEffect, app.refs.mounted)
    let release, signal
    const cleanup = actualPollEffect(activeJob, async (_path, options) => { signal = options.signal; return new Promise(resolve => { release = resolve }) }, app.accept, app.refs.mounted, () => assert.fail('No errors after cleanup'))
    await clock.fire(); assert.equal(signal.aborted, false)
    cleanup(); unmount(); assert.equal(app.refs.mounted.current, false); assert.equal(signal.aborted, true)
    release({ job_id: 'job-1', state: 'completed', result: completeResult }); await flush()
    assert.equal(app.called.length, 0); assert.equal(app.notices.length, 0); assert.equal(clock.timers.size, 0)
    const second = actualPollEffect(activeJob, app.fakeApi, app.accept, app.refs.mounted, () => {})
    assert.equal(clock.timers.size, 1); second(); assert.equal(clock.timers.size, 0)
    await app.accept(activeJob); assert.equal(app.state.scanJob, null)
  })
})

test('UI wiring keeps operations distinct, labels latest counts honestly and styles partial/failure correctly', () => {
  assert.match(app, /Reload saved data/); assert.match(app, /Run live job discovery/); assert.match(app, /Run SEC trigger scan/)
  assert.match(app, /Latest SEC check/); assert.match(app, /Filings checked \(latest run\)/)
  assert.match(app, /formatTimestamp\(latestCheck.at\)/); assert.match(app, /latestCheck.scanned_filings \?\? '—'/)
  const kpis = app.slice(app.indexOf('<div className="account-kpis" aria-live'), app.indexOf('{latestCheck.active && <div'))
  assert.doesNotMatch(kpis, /last_scan/)
  assert.match(app, /<details className="scan-history"/); assert.match(app, /Last recorded successful scan/)
  assert.match(app, /Historical scans marked successful by older versions/); assert.match(app, /Last attempt:/)
  assert.match(app, /Search and enrichment progress/); assert.match(app, /candidates_processed/); assert.match(app, /candidates_total/)
  assert.doesNotMatch(app, /api<TriggerScan>\('\/triggers\/scan'/)
  assert.match(app, /not measured market capitalization/); assert.match(app, /excludes large accelerated filers, funds and pre-merger SPACs/)
  assert.match(styles, /\.toast-warning \{ background:#fff3d8/); assert.match(styles, /\.toast-error \{ background:#fbe9e6/)
  assert.doesNotMatch(app, /catch \{ \/\* shown via scan errors/); assert.doesNotMatch(app, /setToast\(error/)
  for (const name of ['ProfileModal', 'SourceModal', 'ManualModal', 'AccountModal', 'SecWatchModal']) {
    const section = app.slice(app.indexOf(`function ${name}(`), app.indexOf('\nfunction ', app.indexOf(`function ${name}(`) + 1))
    assert.match(section, /catch \(error\)/, `${name} catches async callback errors`)
    assert.match(section, /reportError\(error,/, `${name} reports errors`)
  }
})
