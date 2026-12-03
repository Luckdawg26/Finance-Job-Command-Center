import { FormEvent, type ChangeEvent, type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle, ArrowUpRight, BriefcaseBusiness, CheckCircle2, ChevronRight, ClipboardCheck,
  DollarSign, ExternalLink, FileText, MapPin, Plus, RefreshCw, Search, Settings2, ShieldCheck,
  Mail, Sparkles, UploadCloud, X, Building2, PhoneCall, Radar, CalendarClock, Landmark, PenLine,
} from 'lucide-react'
import { api, errorMessage, latestTriggerCheck, pollTriggerScan, reloadNotice, scanJobActive, settlePanels, triggerScanNotice, type ToastNotice, type ToastSeverity, type TriggerScan, type TriggerScanJob } from './api'

type Profile = {
  full_name: string; email: string; phone: string; linkedin_url: string; website_url: string;
  location: string; headline: string; work_authorization: string; notice_period: string;
  resume_filename?: string | null; target_titles: string[]; skills: string[]; standard_answers: Record<string, string>;
  minimum_hourly_rate: number; minimum_annual_base: number; hybrid_zip: string; hybrid_radius_miles: number;
}
type Application = { id: number; state: string; cover_letter: string; resume_bullet_plan: string[]; question_answers: Record<string, string>; reviewer_notes: string }
type Job = {
  id: number; source_type: string; company: string; title: string; apply_url: string; location_text: string; workplace_type: string;
  salary_text: string; salary_min_annual?: number | null; salary_max_annual?: number | null; hourly_equivalent?: number | null;
  compensation_verified: boolean; location_verified: boolean; freshness_verified: boolean; qualification_status: string;
  qualification_reason: string; match_score?: number | null; match_summary: string; match_payload?: { strengths?: string[]; caveats?: string[] };
  description_text: string; application?: Application;
}
type Source = { id: number; name: string; source_type: string; identifier: string; region: string; enabled: boolean; config: Record<string, string>; last_synced_at?: string; last_sync_status: string; last_error?: string }
type Dashboard = { counts: Record<string, number>; source_count: number; profile_ready: boolean; review_first: boolean; schedule_enabled: boolean; last_discovery_at?: string | null; profile: Profile }
type SyncResult = { source: string; status: string; count: number; error?: string }
type GmailStatus = { ready: boolean; configured?: boolean; login_ok?: boolean; login_detail?: string; mailbox: string; setup_command: string; source?: Source | null }
type TriggerLead = Account & { latest_trigger_at: string; triggers: string[]; trigger_labels: string[]; signals: AccountSignal[] }
type TriggerList = { last_scan: TriggerScan | null; last_attempt: TriggerScan | null; sec_ready: boolean; leads: TriggerLead[] }
type TriggerKind = 'companies' | 'partners'
type Notify = (message: string, severity: ToastSeverity) => void
type AccountSignal = { id: number; category: string; title: string; summary: string; source_url: string; signal_date?: string | null; observed_at: string; weight: number }
type AccountContact = { id: number; name: string; role: string; email: string; phone: string; linkedin_url: string; data_source: string; notes: string }
type OutreachActivity = { id: number; activity_type: string; outcome: string; notes: string; next_action: string; next_action_at?: string | null; created_at: string }
type Account = {
  id: number; name: string; website_url: string; ticker: string; cik: string; industry: string; ownership: string; headquarters: string;
  target_service: string; outreach_stage: string; service_fit_score: number; trigger_score: number; reachability_score: number; practical_fit_score: number;
  account_score: number; next_action: string; next_action_at?: string | null; last_contacted_at?: string | null; notes: string;
  signals?: AccountSignal[]; contacts?: AccountContact[]; activities?: OutreachActivity[];
}
type SecStatus = { ready: boolean; lookback_days: number; setup_hint: string; setup_command: string }
type CoverageItem = { key: string; name: string; lane: string; ready: boolean; setup: string; detail: string }
type AlertCoverageItem = { name: string; setup_url: string; detail: string }
type Coverage = { direct: CoverageItem[]; alerts: AlertCoverageItem[]; manual: { name: string; detail: string }[]; gmail_ready: boolean }

const stages = [
  { key: 'evergreen', label: 'Open public leads' }, { key: 'discovered', label: 'Discovered' }, { key: 'potential', label: 'Pay to verify' }, { key: 'matched', label: 'Matched' },
  { key: 'pending_review', label: 'Pending review' }, { key: 'applied', label: 'Applied' },
  { key: 'interview', label: 'Interview' },
]
const metricCategories = [
  { key: 'pending_review', label: 'Ready for review', accent: 'gold' },
  { key: 'potential', label: 'Pay to verify' },
  { key: 'matched', label: 'Matched below 80%' },
  { key: 'applied', label: 'Manually applied' },
  { key: 'excluded', label: 'Excluded by rules' },
]

const initialManual = { title: '', company: '', apply_url: '', location_text: 'Remote — United States', workplace_type: 'remote', salary_text: '', description_text: '' }

function money(value?: number | null) {
  if (value == null) return 'Not verified'
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value)
}
function titleCase(value: string) { return value.replace(/_/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase()) }
function toLines(values: string[]) { return values.join(', ') }
function fromLines(value: string) { return value.split(',').map(v => v.trim()).filter(Boolean) }
function formatTimestamp(value?: string | Date | null) {
  if (!value) return 'Not yet'
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not yet'
  return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(date)
}

export default function App() {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [sources, setSources] = useState<Source[]>([])
  const [selected, setSelected] = useState<Job | null>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const [sourceOpen, setSourceOpen] = useState(false)
  const [editingSource, setEditingSource] = useState<Source | null>(null)
  const [manualOpen, setManualOpen] = useState(false)
  const [gmailOpen, setGmailOpen] = useState(false)
  const [accountOpen, setAccountOpen] = useState(false)
  const [editingAccount, setEditingAccount] = useState<Account | null>(null)
  const [selectedAccount, setSelectedAccount] = useState<Account | null>(null)
  const [gmail, setGmail] = useState<GmailStatus | null>(null)
  const [accounts, setAccounts] = useState<Account[]>([])
  const [sec, setSec] = useState<SecStatus | null>(null)
  const [coverage, setCoverage] = useState<Coverage | null>(null)
  const [coverageOpen, setCoverageOpen] = useState(false)
  const [newSourceType, setNewSourceType] = useState('greenhouse')
  const [secOpen, setSecOpen] = useState(false)
  const [lastLoadedAt, setLastLoadedAt] = useState<Date | null>(null)
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState(false)
  const [toast, setToast] = useState<ToastNotice | null>(null)
  const notify: Notify = (message, severity) => setToast({ message, severity })
  const [refreshErrors, setRefreshErrors] = useState<string[]>([])
  const [activeMetric, setActiveMetric] = useState<{ key: string; label: string } | null>(null)
  const [drillLimit, setDrillLimit] = useState(12)
  const [triggerKind, setTriggerKind] = useState<TriggerKind>('companies')
  const previousTriggerKind = useRef<TriggerKind>(triggerKind)
  const [triggerLists, setTriggerLists] = useState<Record<TriggerKind, TriggerList | null>>({ companies: null, partners: null })
  const [triggerErrors, setTriggerErrors] = useState<Partial<Record<TriggerKind, string>>>({})
  const triggerData = triggerLists[triggerKind]
  const secReady = triggerData?.sec_ready ?? sec?.ready ?? false
  const [triggerLimit, setTriggerLimit] = useState(15)
  const [startingScan, setStartingScan] = useState(false)
  const [scanJob, setScanJob] = useState<TriggerScanJob | null>(null)
  const [scanStatusError, setScanStatusError] = useState<string | null>(null)
  const scanJobRef = useRef<TriggerScanJob | null>(null)
  const scanStartPending = useRef(false)
  const trackedScanJob = useRef<string | null>(null)
  const finishedScanJobs = useRef(new Set<string>())
  const scanNoticeVersion = useRef(0)
  const scanRequestVersion = useRef(0)
  const mounted = useRef(true)
  const scanning = startingScan || scanJobActive(scanJob)
  const latestCheck = latestTriggerCheck(triggerData?.last_attempt, scanJob)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  const loadTriggers = async (kind: TriggerKind) => {
    try {
      const data = await api<TriggerList>(`/triggers?kind=${kind}`)
      setTriggerLists(current => ({ ...current, [kind]: data }))
      setTriggerErrors(current => ({ ...current, [kind]: undefined }))
    } catch (error) {
      setTriggerErrors(current => ({ ...current, [kind]: errorMessage(error, 'Could not load saved trigger leads.') }))
      throw error
    }
  }
  useEffect(() => {
    // The initial saved-data reload already loads both lists. Refresh either tab on a later switch.
    if (previousTriggerKind.current === triggerKind) return
    previousTriggerKind.current = triggerKind
    void loadTriggers(triggerKind).catch(error => notify(`Saved trigger leads could not reload: ${errorMessage(error)}. Previously loaded leads are retained.`, 'error'))
  }, [triggerKind])

  const reloadScanPanels = async () => settlePanels([
    { label: 'Dashboard', run: async () => setDashboard(await api<Dashboard>('/dashboard')) },
    { label: 'Accounts', run: async () => setAccounts(await api<Account[]>('/accounts')) },
    { label: 'SEC status', run: async () => setSec(await api<SecStatus>('/sec/status')) },
    { label: 'Company trigger leads', run: () => loadTriggers('companies') },
    { label: 'Referral trigger leads', run: () => loadTriggers('partners') },
  ])
  const acceptScanStatus = async (job: TriggerScanJob) => {
    if (!mounted.current) return
    // A delayed active response must not revive a job whose terminal result we already handled.
    if (job.job_id && finishedScanJobs.current.has(job.job_id) && scanJobActive(job)) return
    scanJobRef.current = job
    setScanJob(job)
    setScanStatusError(null)
    if (scanJobActive(job)) {
      if (job.job_id) trackedScanJob.current = job.job_id
      return
    }
    if (!job.job_id || job.job_id !== trackedScanJob.current || finishedScanJobs.current.has(job.job_id) || (job.state !== 'completed' && job.state !== 'failed')) return
    // Mark handled before awaiting reads: polling/reload races cannot repeat result side effects.
    finishedScanJobs.current.add(job.job_id)
    scanNoticeVersion.current += 1
    const notice = job.result
      ? triggerScanNotice(job.state === 'failed' ? { ...job.result, status: 'error' } : job.result)
      : { severity: 'error' as const, message: 'SEC scan ended without a recorded result. Saved leads are retained; this job does not establish coverage.' }
    const failures = await reloadScanPanels()
    if (mounted.current) setToast(reloadNotice(notice.message, failures, notice.severity))
  }
  const recoverScanStatus = async () => {
    const version = ++scanRequestVersion.current
    try {
      const job = await api<TriggerScanJob>('/triggers/scan/status')
      if (version === scanRequestVersion.current) await acceptScanStatus(job)
    } catch (error) {
      if (mounted.current && version === scanRequestVersion.current) setScanStatusError(errorMessage(error, 'Could not read SEC scan status.'))
      throw error
    }
  }
  useEffect(() => {
    if (!scanJobActive(scanJob)) return
    return pollTriggerScan(
      signal => api<TriggerScanJob>('/triggers/scan/status', { signal }),
      acceptScanStatus,
      error => { if (mounted.current) setScanStatusError(errorMessage(error, 'Could not read SEC scan progress.')) },
    )
  }, [scanJob?.job_id, scanJob?.state])

  const load = async (): Promise<string[]> => {
    setLoading(true)
    try {
      const failures = await settlePanels([
        { label: 'Dashboard', run: async () => setDashboard(await api<Dashboard>('/dashboard')) },
        { label: 'Jobs', run: async () => setJobs(await api<Job[]>('/jobs?limit=250')) },
        { label: 'Sources', run: async () => setSources(await api<Source[]>('/sources')) },
        { label: 'Gmail status', run: async () => setGmail(await api<GmailStatus>('/gmail/status')) },
        { label: 'Accounts', run: async () => setAccounts(await api<Account[]>('/accounts')) },
        { label: 'SEC status', run: async () => setSec(await api<SecStatus>('/sec/status')) },
        { label: 'Source coverage', run: async () => setCoverage(await api<Coverage>('/source-coverage')) },
        { label: 'Company trigger leads', run: () => loadTriggers('companies') },
        { label: 'Referral trigger leads', run: () => loadTriggers('partners') },
        { label: 'SEC scan status', run: recoverScanStatus },
      ])
      setRefreshErrors(failures)
      if (!failures.length) setLastLoadedAt(new Date())
      return failures
    } catch (error) {
      const failures = [errorMessage(error, 'Could not reload saved data.')]
      setRefreshErrors(failures)
      return failures
    } finally { setLoading(false) }
  }
  const reloadAfter = async (message: string, severity: ToastSeverity = 'success') => {
    setToast(reloadNotice(message, await load(), severity))
  }
  const reloadSavedData = async (announce = true) => {
    const before = scanNoticeVersion.current
    const failures = await load()
    if (before === scanNoticeVersion.current && (announce || failures.length)) setToast(reloadNotice(announce ? 'Reloaded saved data only; no live discovery or SEC scan was run.' : 'Initial saved-data load.', failures))
  }
  useEffect(() => { void reloadSavedData(false) }, [])

  const refreshAccount = async (): Promise<string[]> => {
    const [panelErrors, accountErrors] = await Promise.all([
      load(),
      settlePanels([{ label: 'Account details', run: async () => {
        if (selectedAccount) setSelectedAccount(await api<Account>(`/accounts/${selectedAccount.id}`))
      } }]),
    ])
    return [...panelErrors, ...accountErrors]
  }
  const runTriggerScan = async () => {
    if (scanStartPending.current || scanJobActive(scanJobRef.current)) return
    scanStartPending.current = true
    setStartingScan(true)
    ++scanRequestVersion.current
    try {
      const job = await api<TriggerScanJob>('/triggers/scan/start', { method: 'POST' })
      if (!mounted.current) return
      ++scanRequestVersion.current // Ignore status reads that overlapped the start request.
      if (job.job_id) trackedScanJob.current = job.job_id
      await acceptScanStatus(job)
      if (scanJobActive(job)) setToast(null) // Accepted is not success; the progress panel reports queued/running.
      else if (job.state === 'idle') notify('No SEC scan job was started. Reload saved data to check status; no coverage was established.', 'warning')
    } catch (error) {
      if (mounted.current) notify(`${errorMessage(error, 'SEC trigger scan could not start.')} Start was not confirmed. Reload saved data to recover status before retrying; saved leads are retained and no new coverage is established.`, 'error')
    } finally {
      scanStartPending.current = false
      if (mounted.current) setStartingScan(false)
    }
  }

  const openJob = async (job: Job) => {
    try { setSelected(await api<Job>(`/jobs/${job.id}`)) }
    catch (error) { notify(errorMessage(error, 'Could not load opportunity.'), 'error') }
  }
  const runDiscovery = async () => {
    setWorking(true)
    try {
      const result = await api<{ detail: string; results: SyncResult[] }>('/discovery/run', { method: 'POST' })
      const failed = result.results.filter(item => item.status === 'error').map(item => item.source)
      await reloadAfter(failed.length ? `${result.detail} Sources needing attention: ${failed.join(', ')}. Open each affected source to correct its identifier.` : result.detail, failed.length ? 'warning' : 'success')
    }
    catch (error) { notify(errorMessage(error, 'Discovery could not start.'), 'error') }
    finally { setWorking(false) }
  }
  const installCatalog = async () => {
    setWorking(true)
    try {
      const result = await api<{ created: string[]; repaired: string[]; total: number; detail?: string; results?: SyncResult[]; public_leads?: { created: string[]; total: number } }>('/sources/catalog', { method: 'POST' })
      const failures = result.results?.filter(item => item.status === 'error') || []
      await reloadAfter((result.detail || `Finance Focus catalog ready: ${result.created.length} added and ${result.repaired.length} repaired across ${result.total} public boards.`) + (failures.length ? ` Sources needing attention: ${failures.map(item => item.source).join(', ')}.` : ''), failures.length ? 'warning' : 'success')
    } catch (error) { notify(errorMessage(error, 'Could not install the verified source catalog.'), 'error') }
    finally { setWorking(false) }
  }
  const installAccountCatalog = async () => {
    setWorking(true)
    try {
      const result = await api<{ created: string[]; retained: string[]; signals_added: number; total: number }>('/accounts/catalog', { method: 'POST' })
      await reloadAfter(`Account Radar catalog saved: ${result.created.length} researched target(s) added, ${result.retained.length} existing account(s) retained, and ${result.signals_added} public-context signal(s) linked.`)
    } catch (error) { notify(errorMessage(error, 'Could not install the researched Account Radar catalog.'), 'error') }
    finally { setWorking(false) }
  }
  const syncGmail = async () => {
    setWorking(true)
    try {
      const result = await api<{ detail: string }>('/gmail/sync', { method: 'POST' })
      await reloadAfter(result.detail)
    } catch (error) { notify(errorMessage(error, 'Could not sync Gmail job alerts.'), 'error') }
    finally { setWorking(false) }
  }
  const openAccount = async (account: Account) => {
    try { setSelectedAccount(await api<Account>(`/accounts/${account.id}`)) }
    catch (error) { notify(errorMessage(error, 'Could not load account details.'), 'error') }
  }
  const syncSecWatch = async () => {
    setWorking(true)
    try {
      const result = await api<{ results: { account: string; status: string; created: number }[] }>('/accounts/sec/sync-all', { method: 'POST' })
      const created = result.results.reduce((sum, item) => sum + (item.created || 0), 0)
      const errors = result.results.filter(item => item.status === 'error').length
      await reloadAfter(`SEC Watch reviewed ${result.results.length} account(s): ${created} new public filing signal(s) saved${errors ? `; ${errors} need attention` : ''}.`, errors ? 'warning' : 'success')
    } catch (error) { notify(errorMessage(error, 'SEC Watch could not sync.'), 'error') }
    finally { setWorking(false) }
  }
  const addJobToAccount = async () => {
    if (!selected) return
    setWorking(true)
    try {
      const account = await api<Account>(`/accounts/from-job/${selected.id}`, { method: 'POST' })
      setSelectedAccount(account); await reloadAfter(`${account.name} is now in Account Radar with the observed hiring signal.`)
    } catch (error) { notify(errorMessage(error, 'Could not add this company to Account Radar.'), 'error') }
    finally { setWorking(false) }
  }
  const prepare = async () => {
    if (!selected) return
    setWorking(true)
    try {
      const app = await api<Application>(`/jobs/${selected.id}/prepare`, { method: 'POST' })
      setSelected({ ...selected, qualification_status: 'pending_review', application: app })
      await reloadAfter('Review packet prepared. Edit it before applying.')
    } catch (error) { notify(errorMessage(error, 'Could not prepare application.'), 'error') }
    finally { setWorking(false) }
  }
  const setStage = async (state: string) => {
    if (!selected) return
    setWorking(true)
    try {
      const job = await api<Job>(`/jobs/${selected.id}/status`, { method: 'PUT', body: JSON.stringify({ state, reviewer_notes: selected.application?.reviewer_notes || '' }) })
      setSelected(job); await reloadAfter(`Marked ${titleCase(state)}. This records your manual action; it does not submit anything.`)
    } catch (error) { notify(errorMessage(error, 'Could not update status.'), 'error') }
    finally { setWorking(false) }
  }
  const saveDraft = async () => {
    if (!selected?.application) return
    setWorking(true)
    try {
      const draft = await api<Application>(`/applications/${selected.application.id}`, { method: 'PUT', body: JSON.stringify({ cover_letter: selected.application.cover_letter, resume_bullet_plan: selected.application.resume_bullet_plan, question_answers: selected.application.question_answers, reviewer_notes: selected.application.reviewer_notes }) })
      setSelected({ ...selected, application: draft }); notify('Review packet saved locally.', 'success')
    } catch (error) { notify(errorMessage(error, 'Could not save review packet.'), 'error') }
    finally { setWorking(false) }
  }

  const qualified = useMemo(() => jobs.filter(job => job.qualification_status !== 'excluded'), [jobs])
  const excluded = useMemo(() => jobs.filter(job => job.qualification_status === 'excluded').slice(0, 8), [jobs])
  const callQueue = useMemo(() => accounts.filter(account => account.outreach_stage === 'call_this_week'), [accounts])
  const radarAccounts = useMemo(() => accounts.filter(account => account.outreach_stage !== 'call_this_week'), [accounts])
  const drillJobs = useMemo(() => activeMetric ? jobs.filter(job => job.qualification_status === activeMetric.key) : [], [activeMetric, jobs])
  const openMetric = (key: string, label: string) => {
    setDrillLimit(12)
    setActiveMetric({ key, label })
    window.setTimeout(() => document.getElementById('metric-drilldown')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0)
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark">FJ</div><div><strong>Finance Job</strong><span>Command Center</span></div></div>
      <nav>
        <a className="nav-active" href="#triggers"><Landmark size={18} /> SEC trigger leads</a>
        <a href="#accounts"><Radar size={18} /> Account Radar</a>
        <a href="#pipeline"><BriefcaseBusiness size={18} /> Pipeline</a>
        <a href="#sources"><Search size={18} /> Sources</a>
        <a href="#profile" onClick={(e) => { e.preventDefault(); setProfileOpen(true) }}><Settings2 size={18} /> Candidate profile</a>
      </nav>
      <div className="sidebar-rule" />
      <div className="safety-card"><ShieldCheck size={18} /><div><b>Review-first mode</b><span>Every application stays under your control.</span></div></div>
      <div className="sidebar-footer">US finance & accounting<br />Verified pay • Local data</div>
    </aside>

    <main className="main-content">
      <header className="topbar"><div><p className="eyebrow">OPPORTUNITY INTELLIGENCE</p><h1>High-signal finance roles.<br /><em>Nothing sent without you.</em></h1></div>
        <div className="top-actions"><div className="refresh-stamps" aria-live="polite"><div><span>Saved data fully reloaded</span><b>{formatTimestamp(lastLoadedAt)}</b></div><div><span>Last live discovery</span><b>{formatTimestamp(dashboard?.last_discovery_at)}</b></div></div><button className="ghost" onClick={() => void reloadSavedData()} disabled={loading || working}><RefreshCw size={16} className={loading ? 'spin' : ''} /> Reload saved data</button><button className="primary" onClick={runDiscovery} disabled={working || loading || scanning || !sources.length}><Search size={16} /> {working ? 'Discovering…' : 'Run live job discovery'}</button></div>
      </header>

      <p className="refresh-explanation">Reload saved data reads stored dashboard panels, both trigger lists and SEC job status only. It recovers an existing scan without starting another. Run live job discovery checks configured job sources; Run SEC trigger scan separately checks EDGAR in the background. Neither starts when saved data is reloaded.</p>
      {toast && <div className={`toast toast-${toast.severity}`} role={toast.severity === 'success' ? 'status' : 'alert'}>{toast.severity === 'success' ? <CheckCircle2 size={17} /> : <AlertTriangle size={17} />}<span>{toast.message}</span><button aria-label="Dismiss notification" onClick={() => setToast(null)}><X size={16} /></button></div>}
      {refreshErrors.length > 0 && <div className="refresh-error" role="alert"><AlertTriangle size={17} /><div><b>Saved-data reload is incomplete.</b> Successful panels were updated; failed panels retain previously loaded data and may be stale.<ul>{refreshErrors.map(error => <li key={error}>{error}</li>)}</ul></div></div>}

      <section className="signal-grid">
        {metricCategories.map(category => <Metric key={category.key} value={dashboard?.counts[category.key] || 0} label={category.label} accent={category.accent} active={activeMetric?.key === category.key} onClick={() => openMetric(category.key, category.label)} />)}
        <div className="profile-signal"><div className={dashboard?.profile_ready ? 'signal-dot ready' : 'signal-dot'} /><div><span>Candidate profile</span><strong>{dashboard?.profile_ready ? 'Ready to match' : 'Needs attention'}</strong></div><button onClick={() => setProfileOpen(true)}><ChevronRight size={17} /></button></div>
      </section>

      <section className="operating-note"><Sparkles size={18} /><p><b>Qualification engine:</b> US remote or reviewable local hybrid, title in scope, verified pay ≥ $100/hr or $208k base, and freshness inside 72 hours (14 days for CFO, CAO, Controller, VP Finance and similar senior titles). Senior roles with unknown pay, an undisclosed posting date, or an on-site Georgia location are held in <b>Pay to verify</b> with the open question spelled out, never guessed or treated as qualified.</p></section>

      <section className="trigger-section" id="triggers"><div className="section-head"><div><p className="eyebrow">SEC FILING TRIGGERS · DAILY</p><h2>SEC trigger leads</h2><p className="section-note">Small and mid-size public companies with recent filings that may warrant senior finance help: restatements (4.02), auditor changes (4.01), CFO departures (5.02), late filings (NT 10-K/Q), de-SPACs and new registrations. Going-concern and material-weakness language add weight. Auditors named in 4.01 filings become referral-partner research leads. The scope includes accelerated, non-accelerated and smaller-reporting operating companies, and excludes large accelerated filers, funds and pre-merger SPACs. These filer-status categories are size proxies, not measured market capitalization. Completion covers configured trigger queries, date windows and candidate processing—not full-market coverage. Read every filing before you call.</p></div><div className="section-actions"><button className="primary" onClick={() => secReady ? void runTriggerScan() : setSecOpen(true)} disabled={scanning || loading || working}><Landmark size={16} className={scanning ? 'spin' : ''} /> {startingScan ? 'Starting SEC scan…' : scanJob?.state === 'queued' ? 'SEC scan queued…' : scanJob?.state === 'running' ? 'Scanning EDGAR…' : secReady ? 'Run SEC trigger scan' : 'Configure SEC access'}</button></div></div>
        <div className="account-kpis" aria-live="polite"><div><span>Latest SEC check</span><strong className="kpi-small">{formatTimestamp(latestCheck.at)}</strong><span className={`scan-status ${latestCheck.status}`}>{latestCheck.status === 'idle' ? 'Not yet' : latestCheck.active ? `${titleCase(latestCheck.status)} · started, not completed` : titleCase(latestCheck.status)}</span></div><div><span>Filings checked (latest run)</span><strong>{latestCheck.scanned_filings ?? '—'}</strong>{latestCheck.active && <span>In progress · not final coverage</span>}</div><div><span>{triggerKind === 'partners' ? 'Referral partners' : 'Company leads'}</span><strong>{triggerData?.leads.length ?? 0}</strong></div><div><span>Score ≥ 70</span><strong>{triggerData?.leads.filter(l => l.account_score >= 70).length ?? 0}</strong></div></div>
        {latestCheck.active && <div className="scan-progress" role="status" aria-live="polite"><RefreshCw size={17} className="spin" /><div><b>{scanJob?.state === 'queued' ? 'Queued for background SEC processing' : `Running · ${titleCase(scanJob?.progress?.phase || 'Starting')}`}</b><span>{scanJob?.progress?.trigger ? `Trigger search: ${titleCase(scanJob.progress.trigger)}${scanJob.progress.trigger_index != null && scanJob.progress.triggers_total != null ? ` (${scanJob.progress.trigger_index}/${scanJob.progress.triggers_total})` : ''}. ` : ''}Search and enrichment progress: {scanJob?.progress?.scanned_filings ?? '—'} filings checked; candidate processing {scanJob?.progress?.candidates_processed ?? '—'}/{scanJob?.progress?.candidates_total ?? '—'}; {scanJob?.progress?.sec_requests ?? '—'} SEC requests.</span><small>The job continues in the background. Refresh or Reload saved data recovers its status; it does not start another scan. Counts are provisional until a result is recorded.</small></div></div>}
        {scanStatusError && <div className="scan-notice toast-error" role="alert"><AlertTriangle size={17} /><span>SEC scan status could not reload: {scanStatusError}. {latestCheck.active ? 'Last known progress may be stale; polling will retry. The background job may still be running.' : 'Reload saved data to recover status before starting another scan.'} No completion or new coverage is inferred.</span></div>}
        {latestCheck.scan && <div className={`scan-notice toast-${triggerScanNotice(latestCheck.scan).severity}`} role={triggerScanNotice(latestCheck.scan).severity === 'success' ? 'status' : 'alert'}>{triggerScanNotice(latestCheck.scan).severity === 'success' ? <CheckCircle2 size={17} /> : <AlertTriangle size={17} />}<span>{triggerScanNotice(latestCheck.scan).message}</span></div>}
        {!latestCheck.active && !latestCheck.scan && latestCheck.status !== 'idle' && <div className="scan-notice toast-error" role="alert"><AlertTriangle size={17} /><span>The latest SEC job ended without a recorded result. Saved leads are retained; no coverage is established and filings checked are unknown.</span></div>}
        <details className="scan-history"><summary>Recorded successful history (not the latest check)</summary><span><b>Last recorded successful scan:</b> {formatTimestamp(triggerData?.last_scan?.at)} · {triggerData?.last_scan?.scanned_filings ?? '—'} filings checked in that historical run.</span><span><b>Last attempt:</b> {formatTimestamp(triggerData?.last_attempt?.at)} · {triggerData?.last_attempt?.status ? titleCase(triggerData.last_attempt.status) : 'Not yet'}.</span><span>Saved leads are retained after partial or failed attempts. Historical scans marked successful by older versions may have been bounded without reporting coverage limits. New incomplete attempts are labeled partial and do not advance the recorded-success timestamp.</span></details>
        {triggerErrors[triggerKind] && <div className="scan-notice toast-error" role="alert"><AlertTriangle size={17} /><span>Saved {triggerKind === 'partners' ? 'referral partners' : 'company leads'} could not reload: {triggerErrors[triggerKind]}. Previously loaded leads are retained and may be stale.</span></div>}
        <div className="trigger-tabs" role="tablist"><button role="tab" aria-selected={triggerKind === 'companies'} className={triggerKind === 'companies' ? 'active' : ''} onClick={() => { setTriggerLimit(15); setTriggerKind('companies') }}>Companies</button><button role="tab" aria-selected={triggerKind === 'partners'} className={triggerKind === 'partners' ? 'active' : ''} onClick={() => { setTriggerLimit(15); setTriggerKind('partners') }}>Referral partners (auditors)</button></div>
        {triggerData?.leads.length ? <><div className="trigger-list">{triggerData.leads.slice(0, triggerLimit).map(lead => <button key={lead.id} className="trigger-row" onClick={() => void openAccount(lead)}><div className="trigger-score"><b>{lead.account_score}</b><span>/100</span></div><div className="trigger-main"><strong>{lead.name}{lead.ticker ? <em> · {lead.ticker.toUpperCase()}</em> : null}</strong><span>{[lead.industry, lead.headquarters].filter(Boolean).join(' · ') || (triggerKind === 'partners' ? 'Audit firm' : 'Public company')}</span><div className="trigger-chips">{lead.trigger_labels.slice(0, 4).map(label => <i key={label}>{label}</i>)}</div></div><div className="trigger-side"><span>{formatTimestamp(lead.latest_trigger_at)}</span><small>{titleCase(lead.outreach_stage)}</small>{lead.signals[0]?.source_url && <a href={lead.signals[0].source_url} target="_blank" rel="noreferrer" onClick={e => e.stopPropagation()}>Filing <ExternalLink size={11} /></a>}</div></button>)}</div>{triggerData.leads.length > triggerLimit && <button className="soft show-more" onClick={() => setTriggerLimit(n => n + 25)}>Show more ({triggerData.leads.length - triggerLimit} remaining)</button>}</> : <div className="empty-inline"><Landmark size={17} /> {triggerErrors[triggerKind] ? 'Saved trigger leads are unavailable. Reload saved data to retry; an empty panel does not establish that there are no leads.' : !triggerData ? 'Loading saved trigger leads…' : secReady ? 'No saved trigger leads for this view. Run the separate SEC trigger scan to check recent filings within its bounded scope.' : 'Configure SEC access (one PowerShell step) to scan EDGAR for small and mid-size public-company finance triggers.'}</div>}
      </section>

      <section className="account-section" id="accounts"><div className="section-head"><div><p className="eyebrow">BUSINESS DEVELOPMENT</p><h2>Account Radar</h2><p className="section-note">Company signals and outreach preparation stay local and review-controlled. Nothing contacts anyone automatically.</p></div><div className="section-actions"><button className="soft" onClick={() => void installAccountCatalog()} disabled={working}><Building2 size={16} /> {working ? 'Working…' : 'Install 20 researched targets'}</button><button className="soft" onClick={() => { setEditingAccount(null); setAccountOpen(true) }}><Plus size={16} /> Add account</button><button className="primary" onClick={() => sec?.ready ? void syncSecWatch() : setSecOpen(true)} disabled={working}><Landmark size={16} /> {working ? 'Syncing…' : sec?.ready ? 'Sync SEC Watch' : 'Configure SEC Watch'}</button></div></div>
        <div className="account-kpis"><div><span>Accounts tracked</span><strong>{accounts.length}</strong></div><div><span>Call this week</span><strong>{callQueue.length}</strong></div><div><span>Live public signals</span><strong>{accounts.reduce((sum, account) => sum + (account.trigger_score > 0 ? 1 : 0), 0)}</strong></div><div><span>SEC Watch</span><strong className={sec?.ready ? 'status-ready' : ''}>{sec?.ready ? 'Ready' : 'Setup needed'}</strong></div></div>
        <div className="call-queue"><div className="queue-title"><PhoneCall size={18} /><div><b>Call this week</b><span>Prioritized accounts you have explicitly placed in the call queue.</span></div></div>{callQueue.length ? <div className="account-grid compact-grid">{callQueue.map(account => <AccountCard key={account.id} account={account} onClick={() => void openAccount(account)} />)}</div> : <div className="empty-inline"><CalendarClock size={17} /> Move a researched account to <b>Call this week</b> when you are ready to make a thoughtful, source-informed outreach attempt.</div>}</div>
        {!accounts.length ? <div className="empty-state account-empty"><div className="empty-icon"><Building2 size={28} /></div><h3>Start with researched company targets.</h3><p>Install twenty source-linked US account leads selected for CFO-advisory research, then review each public context before deciding whether to make contact. You can also add your own account.</p><div><button className="primary" onClick={() => void installAccountCatalog()} disabled={working}><Building2 size={16} /> Install 20 researched targets</button><button className="soft" onClick={() => { setEditingAccount(null); setAccountOpen(true) }}><Plus size={16} /> Add your own account</button></div></div> : radarAccounts.length ? <><div className="radar-subhead"><b>Research and nurture</b><span>Accounts not currently scheduled for a call. Public context is a research input, not a claim of need.</span></div><div className="account-grid">{radarAccounts.map(account => <AccountCard key={account.id} account={account} onClick={() => void openAccount(account)} />)}</div></> : null}
      </section>

      {activeMetric && <section className="drilldown-section" id="metric-drilldown" aria-live="polite"><div className="section-head"><div><p className="eyebrow">CATEGORY DETAIL</p><h2>{activeMetric.label} <span className="drill-count">{drillJobs.length}</span></h2><p className="drill-subtitle">Open any role for its complete screen, scoring, and exact status detail.</p></div><button className="soft" onClick={() => setActiveMetric(null)}><X size={16} /> Clear detail</button></div>{drillJobs.length ? <><div className="drill-list">{drillJobs.slice(0, drillLimit).map(job => <button className="drill-row" key={job.id} onClick={() => void openJob(job)}><div className="drill-primary"><span className="drill-company">{job.company || 'Company pending'}</span><strong>{job.title}</strong><span>{job.location_text || 'Location not stated'} · {titleCase(job.workplace_type)}</span></div><div className="drill-status"><b>{job.match_score != null ? `${job.match_score}% fit` : job.compensation_verified ? money(job.salary_min_annual) : 'Needs verification'}</b><span>{job.qualification_reason}</span></div><ChevronRight size={18} /></button>)}</div>{drillJobs.length > drillLimit && <button className="soft drill-more" onClick={() => setDrillLimit(limit => limit + 12)}>Show 12 more ({drillJobs.length - drillLimit} remaining)</button>}</> : <div className="empty-inline"><ShieldCheck size={17} /> No roles are currently in this category. Run live job discovery to check sources, or reload saved data to update the displayed pipeline.</div>}</section>}

      <section className="pipeline-section" id="pipeline"><div className="section-head"><div><p className="eyebrow">REVIEW QUEUE</p><h2>Pipeline</h2></div><div className="section-actions"><button className="soft" onClick={() => setManualOpen(true)}><Plus size={16} /> Add a job</button><button className="soft" onClick={() => setGmailOpen(true)}><Mail size={16} /> Gmail alerts</button><button className="primary" onClick={() => void installCatalog()} disabled={working}><Sparkles size={16} /> {working ? 'Installing and screening...' : 'Install finance source pack'}</button></div></div>
        <div className="board">{stages.map(stage => <div className="lane" key={stage.key}><div className="lane-head"><span>{stage.label}</span><b>{jobs.filter(j => j.qualification_status === stage.key).length}</b></div>{jobs.filter(j => j.qualification_status === stage.key).map(job => <JobCard job={job} key={job.id} onClick={() => void openJob(job)} />)}</div>)}</div>
        <PipelineStatus jobCount={jobs.length} eligibleCount={qualified.length} sourceCount={sources.length} working={working} installCatalog={installCatalog} openExcluded={() => openMetric('excluded', 'Excluded by rules')} openSources={() => setSourceOpen(true)} />
      </section>

      <section className="source-section" id="sources"><div className="section-head"><div><p className="eyebrow">PUBLIC DISCOVERY</p><h2>Source health</h2></div><div className="section-actions"><button className="soft" onClick={() => setCoverageOpen(true)}><Radar size={16} /> Source coverage</button><button className="soft" onClick={() => setGmailOpen(true)}><Mail size={16} /> Gmail alerts</button><button className="soft" onClick={() => { setEditingSource(null); setNewSourceType('greenhouse'); setSourceOpen(true) }}><Plus size={16} /> Add source</button></div></div>
        <div className="source-list">{sources.length ? sources.map(source => <div className="source-row" key={source.id}><div className="source-icon">{source.source_type === 'greenhouse' ? 'GH' : source.source_type === 'lever' ? 'LV' : source.source_type === 'ashby' ? 'AS' : source.source_type === 'smartrecruiters' ? 'SR' : source.source_type === 'adzuna' ? 'AZ' : source.source_type === 'gmail_alert' ? 'GM' : 'MI'}</div><div className="source-copy"><strong>{source.name}</strong><span>{source.source_type === 'gmail_alert' ? `Gmail label · ${gmail?.mailbox || 'JobAlerts'} · label-only access` : source.source_type === 'adzuna' ? `${titleCase(source.source_type)} · query: ` : `${titleCase(source.source_type)} · board: `}<b>{source.source_type === 'gmail_alert' ? '' : source.identifier}</b>{source.source_type !== 'gmail_alert' && ` · ${source.enabled ? 'Enabled' : 'Paused'}`}</span>{source.last_error && <small className="source-error">{source.last_error}</small>}</div><div className="source-health"><div className={`sync-state ${source.last_sync_status}`}>{source.last_sync_status}</div><small>{source.last_synced_at ? new Date(source.last_synced_at).toLocaleString() : 'Not synced yet'}</small></div>{source.source_type !== 'gmail_alert' && <button className="soft compact" onClick={() => { setEditingSource(source); setSourceOpen(true) }}>Edit</button>}</div>) : <div className="empty-inline"><AlertTriangle size={17} /> Install the verified starter catalog to begin without entering board tokens. You can also add a public source or a manual/CSV listing.</div>}</div>
      </section>

      <section className="screening-section"><div className="section-head"><div><p className="eyebrow">SCREENING EVIDENCE</p><h2>Why roles were not shown</h2></div></div><div className="screening-list">{excluded.length ? excluded.map(job => <article className="screening-row" key={job.id}><div><strong>{job.title}</strong><span>{job.company} · {job.location_text || 'Location not stated'}</span></div><p>{job.qualification_reason}</p></article>) : <div className="empty-inline"><ShieldCheck size={17} /> Run discovery to see each role the hard gates excluded and its exact reason.</div>}</div></section>
    </main>

    {selected && <JobDrawer job={selected} working={working} close={() => setSelected(null)} prepare={prepare} saveDraft={saveDraft} setStage={setStage} onChange={setSelected} addToAccount={addJobToAccount} />}
    {profileOpen && dashboard && <ProfileModal profile={dashboard.profile} close={() => setProfileOpen(false)} notify={notify} saved={async () => { setProfileOpen(false); await reloadAfter('Candidate profile saved locally.') }} />}
    {sourceOpen && <SourceModal source={editingSource || undefined} defaultType={newSourceType} close={() => { setSourceOpen(false); setEditingSource(null) }} notify={notify} saved={async (mode) => { setSourceOpen(false); setEditingSource(null); await reloadAfter(mode === 'updated' ? 'Source corrected. Run live job discovery to test the configured direct board or query.' : 'Source saved. Use Run live job discovery to fetch published positions.') }} />}
    {coverageOpen && <SourceCoverageModal coverage={coverage} close={() => setCoverageOpen(false)} openSource={(type) => { setCoverageOpen(false); setEditingSource(null); setNewSourceType(type); setSourceOpen(true) }} openGmail={() => { setCoverageOpen(false); setGmailOpen(true) }} />}
    {gmailOpen && <GmailModal gmail={gmail} close={() => setGmailOpen(false)} sync={syncGmail} working={working} />}
    {secOpen && <SecWatchModal sec={sec} close={() => setSecOpen(false)} notify={notify} refresh={load} />}
    {manualOpen && <ManualModal close={() => setManualOpen(false)} notify={notify} saved={async () => { setManualOpen(false); await reloadAfter('Manual job screened and added to the pipeline.') }} />}
    {accountOpen && <AccountModal account={editingAccount || undefined} close={() => { setAccountOpen(false); setEditingAccount(null) }} notify={notify} saved={async (message) => { setAccountOpen(false); setEditingAccount(null); await reloadAfter(message) }} />}
    {selectedAccount && <AccountDrawer account={selectedAccount} close={() => setSelectedAccount(null)} edit={() => { setEditingAccount(selectedAccount); setSelectedAccount(null); setAccountOpen(true) }} refresh={refreshAccount} notify={notify} />}
  </div>
}

function Metric({ value, label, accent, active, onClick }: { value: number; label: string; accent?: string; active?: boolean; onClick: () => void }) { return <button className={`metric ${accent || ''} ${active ? 'active' : ''}`} onClick={onClick} aria-pressed={active} aria-label={`Show ${value} ${label.toLowerCase()} roles`}><strong>{value}</strong><span>{label}</span><small>View details <ChevronRight size={13} /></small></button> }
function AccountCard({ account, onClick }: { account: Account; onClick: () => void }) { return <button className="account-card" onClick={onClick}><div className="account-card-top"><span className="account-stage">{titleCase(account.outreach_stage)}</span><b>{account.account_score}/100</b></div><strong>{account.name}</strong><span className="account-meta">{account.industry || account.ownership || 'Target account'}{account.ticker ? ` · ${account.ticker.toUpperCase()}` : ''}</span><div className="account-target">{account.target_service || 'Service fit to define'}</div><div className="account-next">{account.next_action ? <><CalendarClock size={13} /> {account.next_action}</> : <><Radar size={13} /> Add a signal or next action</>}</div></button> }
function JobCard({ job, onClick }: { job: Job; onClick: () => void }) { return <button className="job-card" onClick={onClick}><div className="card-company">{job.company || 'Company pending'}</div><strong>{job.title}</strong><div className="card-meta"><span><MapPin size={13} /> {job.workplace_type}</span>{job.match_score != null && <span className="score">{job.match_score}% fit</span>}</div><div className="card-pay"><DollarSign size={13} />{job.qualification_status === 'evergreen' ? 'Confirm current terms' : job.compensation_verified ? money(job.salary_min_annual) : 'Pay not verified'}</div></button> }
function EmptyState({ onSource, onManual }: { onSource: () => void; onManual: () => void }) { return <div className="empty-state"><div className="empty-icon"><BriefcaseBusiness size={28} /></div><h3>Your queue is ready for signal.</h3><p>Add a public Greenhouse or Lever board token, or paste an opportunity you already found. Every listing will be screened before it reaches review.</p><div><button className="primary" onClick={onSource}><Plus size={16} /> Add a public source</button><button className="soft" onClick={onManual}><FileText size={16} /> Add one job</button></div></div> }
function PipelineStatus({ jobCount, eligibleCount, sourceCount, working, installCatalog, openExcluded, openSources }: { jobCount: number; eligibleCount: number; sourceCount: number; working: boolean; installCatalog: () => Promise<void>; openExcluded: () => void; openSources: () => void }) {
  const message = eligibleCount
    ? `${eligibleCount} item(s) are visible in the active Pipeline. Open any card to review its source and next action.`
    : jobCount
      ? `${jobCount} listing(s) were fetched and screened. No listing currently clears every strict response gate, so use the screening detail to decide whether a direct source review is worthwhile.`
      : 'No source results are loaded yet. Install the finance source pack to add and immediately screen targeted public finance boards plus open public leads.'
  return <div className="pipeline-status"><div><Sparkles size={18} /><p><b>{eligibleCount ? 'Live review work is available.' : 'Nothing is being hidden.'}</b><span>{message}</span></p></div><div><button className="soft compact" onClick={openExcluded} disabled={!jobCount}>View screened results</button><button className="soft compact" onClick={openSources}>Add a source</button><button className="primary compact" onClick={() => void installCatalog()} disabled={working}>{working ? 'Screening...' : sourceCount ? 'Refresh finance pack' : 'Install finance pack'}</button></div></div>
}

function JobDrawer({ job, close, prepare, saveDraft, setStage, onChange, addToAccount, working }: { job: Job; close: () => void; prepare: () => void; saveDraft: () => void; setStage: (s: string) => void; onChange: (j: Job) => void; addToAccount: () => void; working: boolean }) {
  const app = job.application
  const canPrepare = ['matched', 'pending_review'].includes(job.qualification_status) && job.compensation_verified
  const hasMatchInsights = Boolean((job.match_payload?.strengths?.length || 0) + (job.match_payload?.caveats?.length || 0))
  return <aside className="drawer"><div className="drawer-head"><div><p className="eyebrow">OPPORTUNITY REVIEW</p><h2>{job.title}</h2><span>{job.company} · {job.location_text || 'Location not supplied'}</span></div><button className="icon-button" onClick={close}><X size={20} /></button></div>
    <div className="drawer-scroll"><div className="scorecard"><div><span>Match score</span><strong>{job.match_score ?? '—'}{job.match_score != null && '%'}</strong></div><div><span>Verified pay</span><strong>{job.compensation_verified ? money(job.salary_min_annual) : 'No'}</strong></div><div><span>Workplace</span><strong>{titleCase(job.workplace_type)}</strong></div></div>
      <div className="gate-note"><ShieldCheck size={17} /><span>{job.qualification_reason}</span></div>
      {hasMatchInsights && <div className="insight-list"><b>Why it matched</b>{(job.match_payload?.strengths || []).map(x => <span key={x}><CheckCircle2 size={14} /> {x}</span>)}{(job.match_payload?.caveats || []).map(x => <span className="caution" key={x}><AlertTriangle size={14} /> {x}</span>)}</div>}
      {job.qualification_status === 'evergreen' ? <div className="prepare-card"><ArrowUpRight size={20} /><div><b>Open public lead — confirm before responding</b><span>This is a source-linked public opportunity whose posting date, current availability, or final terms need a human check. Use the hosted source below; the app will not qualify or prepare it automatically.</span></div></div> : job.qualification_status === 'potential' ? <div className="prepare-card"><AlertTriangle size={20} /><div><b>Verify compensation before responding</b><span>This is a high-fit opportunity with no verified pay. Confirm the terms from the employer or recruiter first; the app will not prepare, display, or submit a response while it remains in this lane.</span></div></div> : !canPrepare && !app ? <div className="prepare-card"><ShieldCheck size={20} /><div><b>Read-only screening record</b><span>This role does not meet the configured response criteria. Its source link remains available for your reference, but no response packet can be prepared.</span></div></div> : !app ? <div className="prepare-card"><ClipboardCheck size={20} /><div><b>Prepare a review packet</b><span>Generate a local draft cover letter, tailored bullet plan, and standard answers. Nothing will be submitted.</span></div><button className="primary" onClick={prepare} disabled={working}>Prepare</button></div> : <>
        <div className="draft-head"><div><p className="eyebrow">APPLICATION DRAFT</p><h3>Review before you apply</h3></div><a className="outline-link" href={`/api/applications/${app.id}/packet`} target="_blank" rel="noreferrer"><FileText size={15} /> Packet</a></div>
        <label className="field-label">Tailored cover letter<textarea value={app.cover_letter} onChange={e => onChange({ ...job, application: { ...app, cover_letter: e.target.value } })} /></label>
        <label className="field-label">Tailored bullet plan<textarea value={app.resume_bullet_plan.join('\n')} onChange={e => onChange({ ...job, application: { ...app, resume_bullet_plan: e.target.value.split('\n').filter(Boolean) } })} /></label>
        <label className="field-label">Reviewer notes<textarea value={app.reviewer_notes} placeholder="Private notes before you apply" onChange={e => onChange({ ...job, application: { ...app, reviewer_notes: e.target.value } })} /></label>
        <button className="soft wide" onClick={saveDraft} disabled={working}>Save reviewed packet</button>
        <div className="submission-rule"><AlertTriangle size={17} /><span>You control the external application. Open the hosted application, review the final ATS form, and submit it yourself. CAPTCHAs and final submission are never automated.</span></div>
      </>}
      <div className="drawer-actions">{job.apply_url ? <a className="primary" href={job.apply_url} target="_blank" rel="noreferrer"><ExternalLink size={16} /> Open hosted application</a> : <span className="no-link">This alert did not include a direct application link. Open the original job-alert email to continue.</span>}{job.company && <button className="soft" onClick={addToAccount} disabled={working}><Radar size={16} /> Add to Account Radar</button>}{app && job.qualification_status !== 'potential' && <button className="soft" onClick={() => setStage('applied')} disabled={working}>Mark manually applied</button>}<button className="danger" onClick={() => setStage('rejected')} disabled={working}>Dismiss</button></div>
      <details><summary>Job description</summary><p className="description">{job.description_text}</p></details>
    </div>
  </aside>
}

function ProfileModal({ profile, close, saved, notify }: { profile: Profile; close: () => void; saved: () => Promise<void>; notify: Notify }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const [form, setForm] = useState(profile); const [saving, setSaving] = useState(false); const [uploading, setUploading] = useState(false)
  const submit = async (e: FormEvent) => { e.preventDefault(); clearError(); setSaving(true); try { await api<Profile>('/profile', { method: 'PUT', body: JSON.stringify(form) }); await saved() } catch (error) { reportError(error, 'Could not save candidate profile.') } finally { setSaving(false) } }
  const update = (key: keyof Profile, value: string | number | string[] | Record<string, string>) => setForm({ ...form, [key]: value })
  const uploadResume = async (e: ChangeEvent<HTMLInputElement>) => { const file = e.target.files?.[0]; if (!file) return; clearError(); setUploading(true); try { const body = new FormData(); body.append('file', file); await api('/profile/resume', { method: 'POST', body }); setForm({ ...form, resume_filename: file.name }); } catch (error) { reportError(error, 'Could not upload the resume.') } finally { setUploading(false) } }
  return <Modal title="Candidate profile" subtitle="Local-only profile data used to screen and tailor work." close={close}><form className="form-grid" onSubmit={submit}><FormError message={formError} /><label>Full name<input value={form.full_name} onChange={e => update('full_name', e.target.value)} /></label><label>Email<input value={form.email} onChange={e => update('email', e.target.value)} /></label><label>Phone<input value={form.phone} onChange={e => update('phone', e.target.value)} /></label><label>Location<input value={form.location} onChange={e => update('location', e.target.value)} /></label><label className="full">Professional headline<input value={form.headline} onChange={e => update('headline', e.target.value)} /></label><label className="full resume-input">Master resume (PDF, Word, text, or Markdown)<input type="file" accept=".pdf,.doc,.docx,.txt,.md" onChange={uploadResume} /> <small>{uploading ? 'Uploading and extracting locally…' : form.resume_filename ? `Stored locally: ${form.resume_filename}` : 'No resume uploaded yet.'}</small></label><label className="full">Target titles (comma separated)<textarea value={toLines(form.target_titles)} onChange={e => update('target_titles', fromLines(e.target.value))} /></label><label className="full">Core skills (comma separated)<textarea value={toLines(form.skills)} onChange={e => update('skills', fromLines(e.target.value))} /></label><label>Minimum hourly rate<input type="number" value={form.minimum_hourly_rate} onChange={e => update('minimum_hourly_rate', Number(e.target.value))} /></label><label>Minimum annual base<input type="number" value={form.minimum_annual_base} onChange={e => update('minimum_annual_base', Number(e.target.value))} /></label><label>Hybrid ZIP<input value={form.hybrid_zip} onChange={e => update('hybrid_zip', e.target.value)} /></label><label>Hybrid radius (miles)<input type="number" value={form.hybrid_radius_miles} onChange={e => update('hybrid_radius_miles', Number(e.target.value))} /></label><label>Work authorization<input value={form.work_authorization} onChange={e => update('work_authorization', e.target.value)} /></label><label>Notice period<input value={form.notice_period} onChange={e => update('notice_period', e.target.value)} /></label><div className="full modal-footer"><button className="soft" type="button" onClick={close}>Cancel</button><button className="primary" disabled={saving}>{saving ? 'Saving…' : 'Save profile'}</button></div></form></Modal>
}

function SourceModal({ source, defaultType, close, saved, notify }: { source?: Source; defaultType: string; close: () => void; saved: (mode: 'created' | 'updated') => Promise<void>; notify: Notify }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const [form, setForm] = useState({ name: source?.name || '', source_type: source?.source_type || defaultType, identifier: source?.identifier || '', region: source?.region || 'global', enabled: source?.enabled ?? true, company: source?.config?.company || source?.name || '' })
  const [boardUrl, setBoardUrl] = useState('')
  const [sourceNotice, setSourceNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const isEdit = Boolean(source)
  const detectBoardUrl = () => {
    clearError()
    const raw = boardUrl.trim()
    if (!raw) return
    try {
      const url = new URL(raw)
      const host = url.hostname.toLowerCase()
      const firstPathPart = url.pathname.split('/').filter(Boolean)[0] || ''
      if (!firstPathPart) throw new Error('Missing board identifier')
      const detectedType = host === 'boards.greenhouse.io' || host === 'job-boards.greenhouse.io' ? 'greenhouse' : host === 'jobs.lever.co' || host.endsWith('.lever.co') ? 'lever' : host === 'jobs.ashbyhq.com' ? 'ashby' : host === 'jobs.smartrecruiters.com' ? 'smartrecruiters' : ''
      if (!detectedType) throw new Error('Unsupported provider')
      setForm({ ...form, source_type: detectedType, identifier: firstPathPart })
      setSourceNotice(`Detected ${titleCase(detectedType)} and filled identifier “${firstPathPart}”. Review the source name, then save.`)
    } catch {
      const message = 'That link is not a supported public Greenhouse, Lever, Ashby, or SmartRecruiters board URL. Paste the board homepage, not a LinkedIn, Indeed, or single-job page.'
      setSourceNotice('')
      reportError(new Error(message), message)
    }
  }
  const submit = async (e: FormEvent) => { e.preventDefault(); clearError(); setSaving(true); try { await api<Source>(source ? `/sources/${source.id}` : '/sources', { method: source ? 'PUT' : 'POST', body: JSON.stringify({ ...form, config: { ...source?.config, company: form.company } }) }); await saved(source ? 'updated' : 'created') } catch (error) { reportError(error, 'Could not save source.') } finally { setSaving(false) } }
  const sourceHint = form.source_type === 'greenhouse' ? 'e.g. armada' : form.source_type === 'lever' ? 'e.g. crowdhealth' : form.source_type === 'ashby' ? 'Ashby board name, e.g. company-name' : form.source_type === 'smartrecruiters' ? 'SmartRecruiters company identifier, e.g. company-name' : 'Search query, e.g. Fractional CFO'
  const supportsBoardUrl = ['greenhouse', 'lever', 'ashby', 'smartrecruiters'].includes(form.source_type)
  return <Modal title={isEdit ? `Edit ${source?.name}` : 'Add a private-sector job source'} subtitle="Use documented public careers boards or a locally authorized aggregator. No LinkedIn, Indeed, government, or restricted-board scraping." close={close}><form className="form-grid" onSubmit={submit}><FormError message={formError} />{supportsBoardUrl && <div className="full board-url-box"><b>Fastest method: paste the public careers-board homepage</b><div><input type="url" placeholder="https://boards.greenhouse.io/company, https://jobs.lever.co/company, or https://jobs.smartrecruiters.com/company" value={boardUrl} onChange={event => setBoardUrl(event.target.value)} /><button className="soft compact" type="button" onClick={detectBoardUrl}>Use link</button></div><span>{sourceNotice || 'The app extracts the identifier after the supported public board domain. It never parses individual job links from restricted boards.'}</span></div>}<label>Company / source name<input required value={form.name} onChange={e => setForm({ ...form, name: e.target.value, company: e.target.value })} /></label><label>Source type<select value={form.source_type} onChange={e => setForm({ ...form, source_type: e.target.value })}><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option><option value="ashby">Ashby public board</option><option value="smartrecruiters">SmartRecruiters</option><option value="adzuna">Adzuna search</option></select></label><label className="full">{form.source_type === 'adzuna' ? 'Search query' : 'Exact public board identifier'}<input required placeholder={sourceHint} value={form.identifier} onChange={e => setForm({ ...form, identifier: e.target.value.trim() })} /></label><label>Region<select value={form.region} onChange={e => setForm({ ...form, region: e.target.value })}><option value="global">Global</option><option value="eu">EU</option></select></label><div className="full helper">{form.source_type === 'adzuna' ? <><b>Adzuna is optional.</b> Add `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` only to the local `.env`; broad-market results are held as leads until the employer posting confirms terms.</> : form.source_type === 'smartrecruiters' ? <><b>SmartRecruiters:</b> paste a public careers page such as `https://jobs.smartrecruiters.com/company-name`. The app reads public postings for that named employer only.</> : <><b>Where identifiers come from:</b> visit an employer’s own public careers page. Paste it above to avoid manual token hunting.</>}</div><div className="full modal-footer"><button className="soft" type="button" onClick={close}>Cancel</button><button className="primary" disabled={saving}>{saving ? 'Saving…' : isEdit ? 'Save correction' : 'Save source'}</button></div></form></Modal>
}

function SourceCoverageModal({ coverage, close, openSource, openGmail }: { coverage: Coverage | null; close: () => void; openSource: (type: string) => void; openGmail: () => void }) {
  if (!coverage) return <Modal title="Source Coverage Center" subtitle="Supported private-sector intake lanes." close={close}><div className="empty-inline"><AlertTriangle size={17} /> Coverage status is unavailable. Close this dialog and reload saved data to retry.</div></Modal>
  const directBoardTypes = new Set(['greenhouse', 'lever', 'ashby', 'smartrecruiters'])
  return <Modal title="Source Coverage Center" subtitle="Private-sector opportunity coverage only. The app uses permitted public feeds, your own API credentials, and optional Gmail alerts—never restricted-board scraping." close={close}><div className="coverage-center"><section><div className="coverage-head"><div><p className="eyebrow">DIRECT + AUTHORIZED SOURCES</p><h3>Connectors</h3></div><span>{coverage.direct.filter(item => item.ready).length}/{coverage.direct.length} ready</span></div><div className="coverage-grid">{coverage.direct.map(item => <article className="coverage-card" key={item.key}><div className="coverage-card-top"><b>{item.name}</b><span className={item.ready ? 'coverage-ready' : 'coverage-setup'}>{item.ready ? 'Ready' : 'Setup needed'}</span></div><small>{item.lane}</small><p>{item.detail}</p><div className="coverage-setup"><b>Next step</b><span>{item.setup}</span></div>{directBoardTypes.has(item.key) && <button className="soft compact" onClick={() => openSource(item.key)}><Plus size={14} /> Add {item.name}</button>}{item.key === 'adzuna' && <button className="soft compact" onClick={() => openSource('adzuna')}><Plus size={14} /> Add Adzuna search</button>}</article>)}</div></section><section><div className="coverage-head"><div><p className="eyebrow">PERMITTED ALERT INTAKE</p><h3>Job-board alerts</h3></div><button className="soft compact" onClick={openGmail}><Mail size={14} /> {coverage.gmail_ready ? 'Sync Gmail' : 'Set up Gmail'}</button></div><p className="coverage-note">Create the platform’s own candidate alert, then route only those messages to Gmail’s <b>JobAlerts</b> label. This keeps the intake reviewable and avoids scraping or logging into restricted boards.</p><div className="alert-list">{coverage.alerts.map(item => <a key={item.name} className="alert-row" href={item.setup_url} target="_blank" rel="noreferrer"><div><b>{item.name}</b><span>{item.detail}</span></div><ExternalLink size={15} /></a>)}</div></section><section><div className="coverage-head"><div><p className="eyebrow">LICENSED OR MANUAL SOURCES</p><h3>Relationship channels</h3></div></div><div className="manual-coverage">{coverage.manual.map(item => <article key={item.name}><b>{item.name}</b><span>{item.detail}</span></article>)}</div><p className="coverage-note"><ShieldCheck size={15} /> Government job and procurement sources are intentionally excluded. The system never submits an application, bid, email, or message.</p></section></div><div className="modal-footer"><button className="soft" type="button" onClick={close}>Close</button></div></Modal>
}

function GmailModal({ gmail, close, sync, working }: { gmail: GmailStatus | null; close: () => void; sync: () => Promise<void>; working: boolean }) {
  return <Modal title="Gmail job-alert intake" subtitle="Local, label-only monitoring for alerts you choose to route into the command center." close={close}><div className="gmail-setup"><div className={gmail?.ready ? 'gmail-status ready' : 'gmail-status'}><Mail size={18} /><div><b>{!gmail ? 'Gmail status is unavailable; reload saved data to retry' : gmail.ready ? 'Gmail sign-in verified' : gmail.configured ? 'Gmail is configured but sign-in FAILED' : 'Gmail label intake needs one local setup step'}</b><span>{gmail?.login_detail || (gmail?.ready ? `Watching the “${gmail?.mailbox}” label only.` : 'No Gmail password is entered in the browser or stored in the database.')}</span></div></div><ol><li>In Gmail, create a label named <b>JobAlerts</b> and route only the job-alert emails you want reviewed into it.</li><li>Turn on Google 2-Step Verification and create a 16-character Google App Password.</li><li>In this project’s PowerShell window, run <code>.\connect-gmail-alerts.ps1</code>; enter your Gmail address, label, and app password when prompted.</li><li>Restart with <code>.\start-windows.ps1</code>, then click <b>Sync Gmail now</b>.</li></ol><p className="gmail-note">Gmail access is read-only and label-scoped. The app extracts job-alert links and context for review; it never sends email or submits an application.</p><div className="modal-footer"><button className="soft" type="button" onClick={close}>Close</button><button className="primary" onClick={() => void sync()} disabled={!gmail?.ready || working}><RefreshCw size={16} className={working ? 'spin' : ''} /> Sync Gmail now</button></div></div></Modal>
}

function SecWatchModal({ sec, close, refresh, notify }: { sec: SecStatus | null; close: () => void; refresh: () => Promise<string[]>; notify: Notify }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const [checking, setChecking] = useState(false)
  const command = sec?.setup_command || '.\\configure-sec-watch.ps1'
  const refreshStatus = async () => {
    clearError(); setChecking(true)
    try {
      const notice = reloadNotice('SEC Watch status reloaded; no scan was run. If it still says Setup needed, run the setup command once in PowerShell.', await refresh())
      if (notice.severity === 'error') reportError(new Error(notice.message), notice.message)
      else notify(notice.message, notice.severity)
    } catch (error) { reportError(error, 'Could not reload SEC status.') }
    finally { setChecking(false) }
  }
  return <Modal title="Configure SEC Watch" subtitle="Monitor public filing metadata for accounts you choose to watch; no private data or outreach automation." close={close}><div className="sec-setup"><FormError message={formError} /><div className={sec?.ready ? 'gmail-status ready' : 'gmail-status'}><Landmark size={18} /><div><b>{!sec ? 'SEC status is unavailable' : sec.ready ? 'SEC Watch is configured' : 'One local setup step is needed'}</b><span>{!sec ? 'Reload saved data to check status before deciding whether setup is needed.' : sec.ready ? `Public filing monitoring is available with a ${sec.lookback_days}-day lookback.` : 'The browser cannot modify your local .env file. Run the guided PowerShell helper once; it will set the two SEC variables and restart the required services.'}</span></div></div>{sec && !sec.ready && <><ol><li>Keep Docker Desktop running and open PowerShell in the folder that contains <code>start-windows.ps1</code>.</li><li>Run the command below and enter your business email address when prompted.</li><li>Return here and choose <b>Refresh status</b>. The button will become <b>Sync SEC Watch</b> when setup is complete.</li></ol><pre className="command-block">{command}</pre><p className="gmail-note">The helper saves <code>SEC_USER_AGENT=Lucky CFO Advisory your-email</code> and <code>SEC_WATCH_ENABLED=true</code> in local <code>.env</code>. The user agent identifies the application to the SEC; it is not displayed to prospects.</p></>}<div className="modal-footer"><button className="soft" type="button" onClick={close}>Close</button><button className="primary" onClick={() => void refreshStatus()} disabled={checking}><RefreshCw size={16} className={checking ? 'spin' : ''} /> {checking ? 'Checking…' : 'Refresh status'}</button></div></div></Modal>
}

function AccountModal({ account, close, saved, notify }: { account?: Account; close: () => void; saved: (message: string) => Promise<void>; notify: Notify }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const [form, setForm] = useState({
    name: account?.name || '', website_url: account?.website_url || '', ticker: account?.ticker || '', cik: account?.cik || '', industry: account?.industry || '', ownership: account?.ownership || 'private', headquarters: account?.headquarters || '', target_service: account?.target_service || '', outreach_stage: account?.outreach_stage || 'research', service_fit_score: account?.service_fit_score || 0, trigger_score: account?.trigger_score || 0, reachability_score: account?.reachability_score || 0, practical_fit_score: account?.practical_fit_score || 0, next_action: account?.next_action || '', next_action_at: account?.next_action_at ? account.next_action_at.slice(0, 16) : '', notes: account?.notes || '',
  })
  const [saving, setSaving] = useState(false)
  const update = (key: keyof typeof form, value: string | number) => setForm({ ...form, [key]: value })
  const submit = async (event: FormEvent) => {
    event.preventDefault(); clearError(); setSaving(true)
    try {
      const body = { ...form, next_action_at: form.next_action_at ? new Date(form.next_action_at).toISOString() : null }
      await api<Account>(account ? `/accounts/${account.id}` : '/accounts', { method: account ? 'PUT' : 'POST', body: JSON.stringify(body) })
      await saved(account ? 'Account Radar record updated locally.' : 'Account added to the local Radar. Add a signal, contact, or call action next.')
    } catch (error) { reportError(error, 'Could not save Account Radar record.') } finally { setSaving(false) }
  }
  return <Modal title={account ? `Edit ${account.name}` : 'Add an Account Radar target'} subtitle="Create a sourced, review-controlled company record. The app will not contact anyone." close={close}><form className="form-grid" onSubmit={submit}><FormError message={formError} /><label>Company name<input required value={form.name} onChange={event => update('name', event.target.value)} /></label><label>Outreach stage<select value={form.outreach_stage} onChange={event => update('outreach_stage', event.target.value)}><option value="research">Research</option><option value="call_this_week">Call this week</option><option value="nurture">Nurture</option><option value="active_conversation">Active conversation</option><option value="proposal">Proposal</option><option value="do_not_pursue">Do not pursue</option></select></label><label>Website<input type="url" value={form.website_url} onChange={event => update('website_url', event.target.value)} /></label><label>Industry<input value={form.industry} onChange={event => update('industry', event.target.value)} /></label><label>Public ticker (optional)<input placeholder="e.g. AAPL" value={form.ticker} onChange={event => update('ticker', event.target.value.toUpperCase())} /></label><label>SEC CIK (optional)<input value={form.cik} onChange={event => update('cik', event.target.value)} /></label><label>Ownership<select value={form.ownership} onChange={event => update('ownership', event.target.value)}><option value="private">Private</option><option value="public">Public</option><option value="pe_backed">PE-backed</option><option value="nonprofit">Nonprofit</option><option value="referral_partner">Referral partner</option><option value="unknown">Unknown</option></select></label><label>Headquarters<input value={form.headquarters} onChange={event => update('headquarters', event.target.value)} /></label><label className="full">Target service / fit<input placeholder="Fractional CFO, SEC reporting, transaction readiness…" value={form.target_service} onChange={event => update('target_service', event.target.value)} /></label><div className="score-inputs full"><b>Transparent account score</b><span>Use your judgment; these scores explain why a company belongs in the queue.</span><label>Service fit /40<input type="number" min="0" max="40" value={form.service_fit_score} onChange={event => update('service_fit_score', Number(event.target.value))} /></label><label>Live trigger /25<input type="number" min="0" max="25" value={form.trigger_score} onChange={event => update('trigger_score', Number(event.target.value))} /></label><label>Reachability /20<input type="number" min="0" max="20" value={form.reachability_score} onChange={event => update('reachability_score', Number(event.target.value))} /></label><label>Practical fit /15<input type="number" min="0" max="15" value={form.practical_fit_score} onChange={event => update('practical_fit_score', Number(event.target.value))} /></label></div><label className="full">Next action<input placeholder="Research CFO turnover; call CEO; request warm introduction…" value={form.next_action} onChange={event => update('next_action', event.target.value)} /></label><label>Next-action date<input type="datetime-local" value={form.next_action_at} onChange={event => update('next_action_at', event.target.value)} /></label><label className="full">Private notes<textarea value={form.notes} onChange={event => update('notes', event.target.value)} /></label><div className="full modal-footer"><button className="soft" type="button" onClick={close}>Cancel</button><button className="primary" disabled={saving}>{saving ? 'Saving…' : account ? 'Save account' : 'Add account'}</button></div></form></Modal>
}

function AccountDrawer({ account, close, refresh, notify, edit }: { account: Account; close: () => void; refresh: () => Promise<string[]>; notify: Notify; edit: () => void }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const finish = async (message: string) => {
    const notice = reloadNotice(message, await refresh())
    if (notice.severity === 'error') reportError(new Error(notice.message), notice.message)
    else notify(notice.message, notice.severity)
  }
  const [brief, setBrief] = useState<{ opener: string; questions: string[]; objection: string; response: string; follow_up_draft: string } | null>(null)
  const [loadingBrief, setLoadingBrief] = useState(false)
  const [busy, setBusy] = useState(false)
  const [contact, setContact] = useState({ name: '', role: '', email: '', phone: '', linkedin_url: '', notes: '' })
  const [activity, setActivity] = useState({ activity_type: 'call', outcome: '', notes: '', next_action: '', next_action_at: '' })
  const [signal, setSignal] = useState({ category: 'manual', title: '', summary: '', source_url: '', weight: 8 })
  const loadBrief = async () => { clearError(); setLoadingBrief(true); try { setBrief(await api(`/accounts/${account.id}/brief`)) } catch (error) { reportError(error, 'Could not create the local call brief.') } finally { setLoadingBrief(false) } }
  const syncSec = async () => { clearError(); setBusy(true); try { const result = await api<{ created: number }>(`/accounts/${account.id}/sec/sync`, { method: 'POST' }); await finish(`${result.created} new SEC filing signal(s) added for ${account.name}.`) } catch (error) { reportError(error, 'SEC Watch could not sync this account.') } finally { setBusy(false) } }
  const addContact = async (event: FormEvent) => { event.preventDefault(); clearError(); setBusy(true); try { await api(`/accounts/${account.id}/contacts`, { method: 'POST', body: JSON.stringify(contact) }); setContact({ name: '', role: '', email: '', phone: '', linkedin_url: '', notes: '' }); await finish('Contact stored locally.') } catch (error) { reportError(error, 'Could not save contact.') } finally { setBusy(false) } }
  const addActivity = async (event: FormEvent) => { event.preventDefault(); clearError(); setBusy(true); try { await api(`/accounts/${account.id}/activities`, { method: 'POST', body: JSON.stringify({ ...activity, next_action_at: activity.next_action_at ? new Date(activity.next_action_at).toISOString() : null }) }); setActivity({ activity_type: 'call', outcome: '', notes: '', next_action: '', next_action_at: '' }); await finish('Outreach activity recorded locally. No message was sent.') } catch (error) { reportError(error, 'Could not record outreach activity.') } finally { setBusy(false) } }
  const addSignal = async (event: FormEvent) => { event.preventDefault(); clearError(); setBusy(true); try { await api(`/accounts/${account.id}/signals`, { method: 'POST', body: JSON.stringify(signal) }); setSignal({ category: 'manual', title: '', summary: '', source_url: '', weight: 8 }); await finish('Manual company signal saved with its source link.') } catch (error) { reportError(error, 'Could not save company signal.') } finally { setBusy(false) } }
  return <aside className="drawer account-drawer"><div className="drawer-head"><div><p className="eyebrow">ACCOUNT RADAR</p><h2>{account.name}</h2><span>{account.industry || account.ownership || 'Target account'}{account.ticker ? ` · ${account.ticker}` : ''}</span></div><div className="drawer-top-actions"><button className="soft compact" onClick={edit}><PenLine size={15} /> Edit</button><button className="icon-button" onClick={close}><X size={20} /></button></div></div><div className="drawer-scroll"><FormError message={formError} /><div className="account-scorecard"><div><span>Account score</span><strong>{account.account_score}/100</strong></div><div><span>Stage</span><strong>{titleCase(account.outreach_stage)}</strong></div><div><span>Next action</span><strong>{account.next_action || 'Define next step'}</strong></div></div><div className="score-breakdown"><span>Service {account.service_fit_score}/40</span><span>Trigger {account.trigger_score}/25</span><span>Reachability {account.reachability_score}/20</span><span>Practical {account.practical_fit_score}/15</span></div><div className="account-actions"><button className="primary" onClick={() => void loadBrief()} disabled={loadingBrief}><PhoneCall size={16} /> {loadingBrief ? 'Building…' : 'Build call brief'}</button>{(account.ticker || account.cik) && <button className="soft" onClick={() => void syncSec()} disabled={busy}><Landmark size={16} /> Sync SEC filings</button>}</div>{brief && <div className="brief-card"><p className="eyebrow">CALL BRIEF — REVIEW BEFORE USE</p><b>Suggested opener</b><p>{brief.opener}</p><b>Discovery questions</b><ol>{brief.questions.map(question => <li key={question}>{question}</li>)}</ol><b>Likely objection</b><p>{brief.objection}</p><b>Possible response</b><p>{brief.response}</p><b>Follow-up draft</b><textarea value={brief.follow_up_draft} readOnly /><small>The app has not sent this draft. Review and personalize it before any outreach.</small></div>}<section className="drawer-block"><div className="drawer-block-head"><h3>Signals</h3><span>{account.signals?.length || 0}</span></div>{account.signals?.length ? <div className="signal-list">{account.signals.map(item => <article key={item.id}><div><b>{item.title}</b><span>{item.category} · {item.signal_date ? new Date(item.signal_date).toLocaleDateString() : new Date(item.observed_at).toLocaleDateString()}</span></div><p>{item.summary}</p>{item.source_url && <a href={item.source_url} target="_blank" rel="noreferrer">Open source <ArrowUpRight size={13} /></a>}</article>)}</div> : <p className="drawer-empty">Add a sourced manual signal or configure SEC Watch for a public company.</p>}<details><summary>Add manual signal</summary><form className="drawer-form" onSubmit={addSignal}><input required placeholder="Signal title" value={signal.title} onChange={event => setSignal({ ...signal, title: event.target.value })} /><input placeholder="Source URL" value={signal.source_url} onChange={event => setSignal({ ...signal, source_url: event.target.value })} /><textarea placeholder="Brief, factual note — do not infer a problem." value={signal.summary} onChange={event => setSignal({ ...signal, summary: event.target.value })} /><label>Signal strength /25<input type="number" min="0" max="25" value={signal.weight} onChange={event => setSignal({ ...signal, weight: Number(event.target.value) })} /></label><button className="soft" disabled={busy}>Save signal</button></form></details></section><section className="drawer-block"><div className="drawer-block-head"><h3>Contacts</h3><span>{account.contacts?.length || 0}</span></div>{account.contacts?.length ? <div className="contact-list">{account.contacts.map(item => <article key={item.id}><b>{item.name || 'Contact pending'}</b><span>{item.role || 'Role not entered'} · {item.data_source}</span>{item.email && <a href={`mailto:${item.email}`}>{item.email}</a>}{item.phone && <a href={`tel:${item.phone}`}>{item.phone}</a>}</article>)}</div> : <p className="drawer-empty">Add only contact details you have a lawful reason to use.</p>}<details><summary>Add contact</summary><form className="drawer-form" onSubmit={addContact}><input placeholder="Name" value={contact.name} onChange={event => setContact({ ...contact, name: event.target.value })} /><input placeholder="Role (CEO, Controller, Operating Partner…)" value={contact.role} onChange={event => setContact({ ...contact, role: event.target.value })} /><input type="email" placeholder="Email" value={contact.email} onChange={event => setContact({ ...contact, email: event.target.value })} /><input placeholder="Phone" value={contact.phone} onChange={event => setContact({ ...contact, phone: event.target.value })} /><input placeholder="LinkedIn URL" value={contact.linkedin_url} onChange={event => setContact({ ...contact, linkedin_url: event.target.value })} /><button className="soft" disabled={busy}>Save contact</button></form></details></section><section className="drawer-block"><div className="drawer-block-head"><h3>Outreach history</h3><span>{account.activities?.length || 0}</span></div>{account.activities?.length ? <div className="activity-list">{account.activities.map(item => <article key={item.id}><b>{titleCase(item.activity_type)} · {new Date(item.created_at).toLocaleDateString()}</b><p>{item.outcome || item.notes || 'No outcome recorded.'}</p>{item.next_action && <span>Next: {item.next_action}</span>}</article>)}</div> : <p className="drawer-empty">Log a call, research action, email you personally sent, meeting, or proposal. The app never sends on your behalf.</p>}<details><summary>Log outreach activity</summary><form className="drawer-form" onSubmit={addActivity}><select value={activity.activity_type} onChange={event => setActivity({ ...activity, activity_type: event.target.value })}><option value="call">Call</option><option value="email">Email personally sent</option><option value="research">Research</option><option value="meeting">Meeting</option><option value="proposal">Proposal</option><option value="note">Note</option></select><input placeholder="Outcome" value={activity.outcome} onChange={event => setActivity({ ...activity, outcome: event.target.value })} /><textarea placeholder="Private notes" value={activity.notes} onChange={event => setActivity({ ...activity, notes: event.target.value })} /><input placeholder="Next action" value={activity.next_action} onChange={event => setActivity({ ...activity, next_action: event.target.value })} /><input type="datetime-local" value={activity.next_action_at} onChange={event => setActivity({ ...activity, next_action_at: event.target.value })} /><button className="soft" disabled={busy}>Record activity</button></form></details></section></div></aside>
}

function ManualModal({ close, saved, notify }: { close: () => void; saved: () => Promise<void>; notify: Notify }) {
  const { formError, reportError, clearError } = useErrorNotice(notify)
  const [form, setForm] = useState(initialManual); const [saving, setSaving] = useState(false)
  const submit = async (e: FormEvent) => { e.preventDefault(); clearError(); setSaving(true); try { await api<Job>('/jobs/manual', { method: 'POST', body: JSON.stringify(form) }); await saved() } catch (error) { reportError(error, 'Could not screen the manual job.') } finally { setSaving(false) } }
  const importCsv = async (e: ChangeEvent<HTMLInputElement>) => { const file = e.target.files?.[0]; if (!file) return; clearError(); setSaving(true); try { const body = new FormData(); body.append('file', file); await api('/jobs/import/csv', { method: 'POST', body }); await saved() } catch (error) { reportError(error, 'Could not import the CSV.') } finally { setSaving(false) } }
  return <Modal title="Screen a job you already found" subtitle="Paste only public listing information. The same strict pay, location, title, and freshness gates apply."><form className="form-grid" onSubmit={submit}><FormError message={formError} /><label>Company<input required value={form.company} onChange={e => setForm({ ...form, company: e.target.value })} /></label><label>Job title<input required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label><label className="full">Hosted apply URL<input required type="url" value={form.apply_url} onChange={e => setForm({ ...form, apply_url: e.target.value })} /></label><label>Location<input value={form.location_text} onChange={e => setForm({ ...form, location_text: e.target.value })} /></label><label>Work arrangement<select value={form.workplace_type} onChange={e => setForm({ ...form, workplace_type: e.target.value })}><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="unknown">Unknown</option></select></label><label className="full">Explicit salary/rate text<input placeholder="$208,000 - $240,000 annual base" value={form.salary_text} onChange={e => setForm({ ...form, salary_text: e.target.value })} /></label><label className="full">Job description<textarea required value={form.description_text} onChange={e => setForm({ ...form, description_text: e.target.value })} /></label><div className="full csv-import"><b>Or batch import a CSV</b><span>Required headers: title, company, apply_url, description_text. Optional: location_text, workplace_type, country_code, salary_text.</span><input type="file" accept=".csv,text/csv" onChange={importCsv} /></div><div className="full modal-footer"><button className="soft" type="button" onClick={close}>Cancel</button><button className="primary" disabled={saving}>{saving ? 'Screening…' : 'Screen this job'}</button></div></form></Modal>
}

function useErrorNotice(notify: Notify) {
  const [formError, setFormError] = useState('')
  return {
    formError,
    clearError: () => setFormError(''),
    reportError: (error: unknown, fallback: string) => {
      const message = errorMessage(error, fallback)
      setFormError(message)
      notify(message, 'error')
    },
  }
}
function FormError({ message }: { message: string }) { return message ? <div className="form-error" role="alert"><AlertTriangle size={16} /><span>{message}</span></div> : null }

function Modal({ title, subtitle, close, children }: { title: string; subtitle: string; close?: () => void; children: ReactNode }) { return <div className="modal-backdrop"><section className="modal"><div className="modal-head"><div><p className="eyebrow">COMMAND CENTER</p><h2>{title}</h2><span>{subtitle}</span></div>{close && <button className="icon-button" onClick={close}><X size={20} /></button>}</div>{children}</section></div> }
