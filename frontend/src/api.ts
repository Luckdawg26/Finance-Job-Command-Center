export type ToastSeverity = 'success' | 'warning' | 'error'
export type ToastNotice = { message: string; severity: ToastSeverity }
export type TriggerScan = {
  at?: string; status: 'success' | 'partial' | 'error'; errors?: string[];
  scanned_filings?: number; candidates?: number; created?: number; updated?: number;
  new_signals?: number; partner_signals?: number; skipped?: Record<string, number>;
  seconds?: number; trigger_counts?: Record<string, number>;
  enriched?: number; selected?: number; candidates_processed?: number; sec_requests?: number;
  scope?: { complete?: boolean; coverage?: Record<string, unknown>; [key: string]: unknown };
}

export type TriggerScanJob = {
  job_id: string | null; state: 'queued' | 'running' | 'completed' | 'failed' | 'idle';
  started_at?: string; updated_at?: string; result?: TriggerScan | null;
  progress?: {
    phase?: string; trigger?: string; trigger_index?: number; triggers_total?: number;
    scanned_filings?: number; candidates_total?: number; candidates_processed?: number; sec_requests?: number;
  };
}

export function scanJobActive(job?: TriggerScanJob | null): boolean {
  return job?.state === 'queued' || job?.state === 'running'
}

/** Never borrow a previous successful run's date or counts for a newer check. */
export function latestTriggerCheck(attempt?: TriggerScan | null, job?: TriggerScanJob | null) {
  if (scanJobActive(job)) return { at: job?.started_at, status: job!.state, scanned_filings: job?.progress?.scanned_filings, scan: null, active: true }
  const terminal = job?.state === 'completed' || job?.state === 'failed'
  const result = terminal ? job?.result : null
  const jobAt = result?.at || job?.updated_at || job?.started_at
  const newer = terminal && (!jobAt || !attempt?.at || Date.parse(jobAt) >= Date.parse(attempt.at))
  const selected = newer ? result ? { ...result, at: jobAt, status: job?.state === 'failed' ? 'error' as const : result.status } : null : attempt ?? null
  const scan = selected?.status === 'success' && (selected.errors?.length || selected.scope?.complete === false) ? { ...selected, status: 'partial' as const } : selected
  return { at: newer ? jobAt : scan?.at, status: newer && job?.state === 'failed' ? 'error' : scan?.status || (newer ? 'unknown' : 'idle'), scanned_filings: scan?.scanned_filings, scan, active: false }
}

/** One request at a time; retry read errors, stop at a terminal state, and abort on cleanup. */
export function pollTriggerScan(
  read: (signal: AbortSignal) => Promise<TriggerScanJob>,
  onStatus: (job: TriggerScanJob) => Promise<void>,
  onError: (error: unknown) => void,
  delay = 3000,
): () => void {
  let stopped = false
  let timer: ReturnType<typeof setTimeout>
  const controller = new AbortController()
  const tick = async () => {
    try {
      const job = await read(controller.signal)
      if (stopped) return
      await onStatus(job)
      if (!scanJobActive(job)) stopped = true
    } catch (error) {
      if (!stopped) onError(error)
    } finally {
      if (!stopped) timer = setTimeout(() => void tick(), delay)
    }
  }
  timer = setTimeout(() => void tick(), delay)
  return () => { stopped = true; clearTimeout(timer); controller.abort() }
}

export function errorMessage(error: unknown, fallback = 'Request failed.'): string {
  return error instanceof Error && error.message ? error.message : fallback
}

function readableDetail(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(readableDetail).filter(Boolean).join('; ')
  if (value && typeof value === 'object') {
    const item = value as Record<string, unknown>
    if (item.detail != null) return readableDetail(item.detail)
    if (typeof item.msg === 'string') {
      const location = Array.isArray(item.loc) ? item.loc.filter(part => part !== 'body').join('.') : ''
      return location ? `${location}: ${item.msg}` : item.msg
    }
    if (item.message != null) return readableDetail(item.message)
    if (item.errors != null) return readableDetail(item.errors)
    return Object.entries(item).map(([key, detail]) => `${key}: ${readableDetail(detail)}`).join('; ')
  }
  return value == null ? '' : String(value)
}

export async function responseError(response: Response): Promise<Error> {
  const text = await response.text()
  let detail = text.trim()
  try { detail = readableDetail(JSON.parse(text)) } catch { /* A plain-text server error is already readable. */ }
  return new Error(detail || `Request failed (${response.status})`)
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const response = await fetch(`/api${path}`, {
    ...options,
    cache: 'no-store',
    headers,
  })
  if (!response.ok) throw await responseError(response)
  const type = response.headers.get('content-type') || ''
  return (type.includes('application/json') ? response.json() : response.text()) as Promise<T>
}

/** Apply each successful panel even when an unrelated endpoint is unavailable. */
export async function settlePanels(panels: { label: string; run: () => Promise<void> }[]): Promise<string[]> {
  const results = await Promise.allSettled(panels.map(panel => Promise.resolve().then(panel.run)))
  return results.flatMap((result, index) => result.status === 'rejected'
    ? [`${panels[index].label}: ${errorMessage(result.reason)}`]
    : [])
}

export function reloadNotice(message: string, failures: string[], severity: ToastSeverity = 'success'): ToastNotice {
  return failures.length
    ? { severity: 'error', message: `${message} Saved-data reload incomplete: ${failures.join('; ')}. Panels that loaded were updated; previously loaded data in failed panels is retained.` }
    : { severity, message }
}

export function triggerScanNotice(scan: TriggerScan): ToastNotice {
  const counts = `${scan.scanned_filings ?? 0} filings checked, ${scan.candidates ?? 0} candidates, ${scan.created ?? 0} new leads, ${scan.updated ?? 0} accounts updated, ${scan.partner_signals ?? 0} auditor referral signals${scan.seconds != null ? ` (${scan.seconds}s)` : ''}.`
  const processed = scan.candidates_processed ?? scan.enriched
  const processing = processed != null && scan.candidates != null ? ` ${scan.candidates_processed != null ? 'Candidate processing' : 'Successful enrichment'}: ${processed}/${scan.candidates}.` : ''
  const errors = scan.errors?.length ? ` Issues: ${scan.errors.join('; ')}.` : ''
  if (scan.status === 'success' && !scan.errors?.length && scan.scope?.complete !== false) {
    const scope = scan.scope?.complete === true
      ? 'Completed configured trigger queries, date windows and candidate processing.'
      : 'Recorded success for checked filings only; this legacy result does not confirm completion of all configured trigger queries, date windows or candidate processing.'
    return { severity: 'success', message: `SEC trigger scan: ${scope} ${counts}${processing} This is not comprehensive coverage of the entire market.` }
  }
  if (scan.status === 'partial' || (scan.status === 'success' && (scan.errors?.length || scan.scope?.complete === false))) {
    return { severity: 'warning', message: `SEC trigger scan was partial: ${counts}${processing}${errors} Saved leads are retained. Configured query/date-window or candidate processing coverage is incomplete; review the issues before relying on these results.` }
  }
  return { severity: 'error', message: `SEC trigger scan ${scan.status === 'error' ? 'failed' : 'returned an unrecognized status'}: ${counts}${processing}${errors} Saved leads are retained. This attempt does not establish coverage.` }
}
