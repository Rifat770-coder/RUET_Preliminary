export type Decision = 'APPROVE' | 'HOLD' | 'DECLINE' | 'ACK';
export type ServiceHealth = 'healthy' | 'degraded' | 'offline';
export type EventProcessingState =
  | 'PROCESSED'
  | 'OUT_OF_ORDER'
  | 'DUPLICATE'
  | 'GAP_WAITING'
  | 'STALE_SEQ'
  | 'VALIDATION_ERROR'
  | 'COMPILATION_FAILED';

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly endpoint: string;

  constructor(endpoint: string, status: number, code: string, message: string) {
    super(message);
    this.name = 'ApiRequestError';
    this.endpoint = endpoint;
    this.status = status;
    this.code = code;
  }
}

export interface HealthResponse {
  status: 'ok';
}

export interface LatencyPoint {
  time: string;
  p50: number;
  p95: number;
  p99: number;
}

export interface AttentionItem {
  id: string;
  severity: 'signal' | 'risk' | 'hold';
  summary: string;
  detail: string;
  linkTo: string;
}

export interface ActivityRow {
  ts: string;
  sessionId: string;
  seq: number;
  type: string;
  decision: Decision | null;
  httpStatus: number;
  accountId: string | null;
  rulesetVersion: string | null;
  latencyMs: number;
}

export interface OverviewMetrics {
  health: ServiceHealth;
  latencyMs: { p50: number; p95: number; p99: number };
  requestsPerMin: number;
  activeSessions: number;
  eventsProcessed: number;
  duplicateEvents: number;
  outOfOrderEvents: number;
  openHolds: number;
  frozenAccounts: number;
  compileFailures: number;
  decisionDistribution: Record<Decision, number>;
  latencySeries: LatencyPoint[];
  attentionItems: AttentionItem[];
  recentActivity: ActivityRow[];
  updatedAt: string;
}

export interface SessionSummary {
  sessionId: string;
  night: string | null;
  status: 'active' | 'completed' | 'error';
  nextExpectedSeq: number;
  lastProcessedSeq: number;
  rulesetVersion: string | null;
  accountCount: number;
  openHolds: number;
  frozenAccountCount: number;
  lastActivity: string;
  hasGapWait: boolean;
  hasCompileError: boolean;
}

export interface EventRecord {
  sessionId: string;
  seq: number;
  arrivalTime: string;
  eventTs: string;
  type: string;
  accountId: string | null;
  customerId: string | null;
  processingState: EventProcessingState;
  httpStatus: number;
  decision: Decision | null;
  reasonCodes: string[];
  matchedRules: string[];
  hasFreezeAction: boolean;
  balanceAfter: number | null;
  latencyMs: number;
  rulesetVersion: string | null;
  errorCode: string | null;
}

export interface EventFilter {
  sessionId?: string;
  type?: string;
  state?: EventProcessingState | 'ALL';
  decision?: Decision | 'ALL';
  search?: string;
  page?: number;
  pageSize?: number;
}

export interface PaginatedEvents {
  items: EventRecord[];
  total: number;
  page: number;
  pageSize: number;
}

export interface RuleTraceEntry {
  ruleId: string;
  priority: number;
  matched: boolean;
  stopped: boolean;
  decision: string;
  reason: string;
  freeze: boolean;
}

export interface EventDetail {
  record: EventRecord;
  payload: Record<string, unknown>;
  response: Record<string, unknown>;
  factsRead: Record<string, unknown> | null;
  ruleTrace: RuleTraceEntry[] | null;
  ledgerEffect: {
    accountId: string;
    before: number;
    delta: number;
    after: number;
    effect: string;
  } | null;
  timing: {
    eventTs: string;
    receivedAt: string;
    processingMs: number;
    outOfOrderWaitMs: number | null;
  };
}

export type ConditionNode =
  | { fact: string; op: string; value: unknown }
  | { all: ConditionNode[] }
  | { any: ConditionNode[] }
  | { not: ConditionNode };

export interface CompiledRuleView {
  id: string;
  priority: number;
  enabled: boolean;
  originalText: string;
  compileStatus: 'compiled' | 'failed' | 'disabled';
  ast: ConditionNode | null;
  decision: 'APPROVE' | 'HOLD' | 'DECLINE' | null;
  reason: string | null;
  freeze: boolean;
  stop: boolean | null;
  factsUsed: string[];
}

export interface CompiledRulesetView {
  sessionId: string;
  version: string;
  astHash: string | null;
  defaultDecision: 'APPROVE' | 'HOLD' | 'DECLINE';
  defaultReason: string;
  compileStatus: 'compiled' | 'failed';
  rules: CompiledRuleView[];
  factsReadByEnabled: string[];
}

export interface AccountView {
  accountId: string;
  customerId: string;
  openingBalance: number;
  incomingCredits: number;
  approvedDebits: number;
  reservedAmount: number;
  availableBalance: number;
  frozen: boolean;
  openHolds: number;
  lastEventTs: string | null;
}

export interface HoldView {
  seq: number;
  sessionId: string;
  accountId: string;
  amount: number;
  eventType: string;
  createdAt: string;
  capacityHour: string;
  status: 'OPEN' | 'RELEASED' | 'CAPTURED';
  verdict: 'FRAUD' | 'LEGIT' | null;
  resolutionTime: string | null;
  isInternal: boolean;
  receiverAccountId: string | null;
}

export interface LedgerTimelineEntry {
  seq: number;
  ts: string;
  accountId: string;
  type: string;
  decision: string;
  delta: number;
  availableAfter: number;
  note: string;
}

export interface LedgerResponse {
  sessionId: string;
  accounts: AccountView[];
  holds: HoldView[];
  timeline: LedgerTimelineEntry[];
  holdCapacityPerHour: number;
  confirmedFraudPayees: string[];
}

export interface SessionDetail {
  summary: SessionSummary;
  events: EventRecord[];
  ledger: LedgerResponse;
  ruleset: CompiledRulesetView | null;
}

export interface ReplayResponse {
  status: number;
  body: Record<string, unknown>;
  latencyMs: number;
}

export interface DiagnosticsSnapshot {
  latencyHistogram: { bucket: string; count: number }[];
  statusDistribution: { status: string; count: number }[];
  errorDistribution: { code: string; count: number }[];
  compileFailures: number;
  duplicateRatePct: number;
  outOfOrderRatePct: number;
  staleSeqRatePct: number;
  activeSessionCount: number;
  totalEventsInMemory: number;
  slowestRequests: ActivityRow[];
  recentLogs: {
    ts: string;
    level: 'INFO' | 'WARN' | 'ERROR';
    sessionId: string;
    seq: number | null;
    type: string | null;
    rulesetVersion: string | null;
    decision: string | null;
    status: number;
    latencyMs: number;
    message: string;
  }[];
}

export interface NightWatchApiClient {
  readonly isDemo: boolean;
  getHealth(): Promise<HealthResponse>;
  getOverview(): Promise<OverviewMetrics>;
  getSessions(): Promise<SessionSummary[]>;
  getSessionDetail(sessionId: string): Promise<SessionDetail>;
  getEvents(filter?: EventFilter): Promise<PaginatedEvents>;
  getEventDetail(sessionId: string, seq: number): Promise<EventDetail>;
  getRuleset(sessionId: string): Promise<CompiledRulesetView>;
  getLedger(sessionId: string): Promise<LedgerResponse>;
  sendDecideEvent(payload: Record<string, unknown>): Promise<ReplayResponse>;
  getDiagnostics(): Promise<DiagnosticsSnapshot>;
}
