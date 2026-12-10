import type {
  CompiledRulesetView,
  DiagnosticsSnapshot,
  EventDetail,
  EventRecord,
  LedgerResponse,
  OverviewMetrics,
  SessionSummary,
} from './types';

export const DEMO_SESSIONS: SessionSummary[] = [
  {
    sessionId: 'S-014',
    night: 'P-03 (Night 0 practice)',
    status: 'completed',
    nextExpectedSeq: 8,
    lastProcessedSeq: 7,
    rulesetVersion: 'R-2',
    accountCount: 1,
    openHolds: 1,
    frozenAccountCount: 0,
    lastActivity: '2026-12-10T23:30:00+06:00',
    hasGapWait: false,
    hasCompileError: false,
  },
  {
    sessionId: 'S-019',
    night: 'Sim-Mule-02',
    status: 'active',
    nextExpectedSeq: 6,
    lastProcessedSeq: 5,
    rulesetVersion: 'R-4',
    accountCount: 2,
    openHolds: 2,
    frozenAccountCount: 1,
    lastActivity: '2026-12-10T23:42:11+06:00',
    hasGapWait: true,
    hasCompileError: false,
  },
  {
    sessionId: 'S-022',
    night: 'Sim-Gap-07',
    status: 'error',
    nextExpectedSeq: 5,
    lastProcessedSeq: 4,
    rulesetVersion: 'R-1',
    accountCount: 1,
    openHolds: 0,
    frozenAccountCount: 0,
    lastActivity: '2026-12-10T23:44:05+06:00',
    hasGapWait: false,
    hasCompileError: true,
  },
];

export const DEMO_EVENTS: EventRecord[] = [
  {
    sessionId: 'S-014', seq: 1, arrivalTime: '2026-12-10T22:30:00+06:00', eventTs: '2026-12-10T22:30:00+06:00',
    type: 'SESSION_START', accountId: null, customerId: null, processingState: 'PROCESSED', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 2.1, rulesetVersion: 'R-1', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 2, arrivalTime: '2026-12-10T22:40:02+06:00', eventTs: '2026-12-10T22:40:00+06:00',
    type: 'LOGIN', accountId: null, customerId: 'C-113', processingState: 'PROCESSED', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 0.4, rulesetVersion: 'R-1', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 3, arrivalTime: '2026-12-10T23:06:10+06:00', eventTs: '2026-12-10T23:03:00+06:00',
    type: 'LOGIN', accountId: null, customerId: 'C-113', processingState: 'OUT_OF_ORDER', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 0.5, rulesetVersion: 'R-1', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 4, arrivalTime: '2026-12-10T23:05:04+06:00', eventTs: '2026-12-10T23:05:00+06:00',
    type: 'SIM_SWAP', accountId: null, customerId: 'C-113', processingState: 'OUT_OF_ORDER', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 31.4, rulesetVersion: 'R-1', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 5, arrivalTime: '2026-12-10T23:10:00+06:00', eventTs: '2026-12-10T23:10:00+06:00',
    type: 'RULES_UPDATE', accountId: null, customerId: null, processingState: 'PROCESSED', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 1.9, rulesetVersion: 'R-2', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 6, arrivalTime: '2026-12-10T23:20:03+06:00', eventTs: '2026-12-10T23:20:00+06:00',
    type: 'TRANSFER', accountId: 'A-113', customerId: 'C-113', processingState: 'PROCESSED', httpStatus: 200,
    decision: 'HOLD', reasonCodes: ['ACCOUNT_TAKEOVER'], matchedRules: ['R-ATO-03'], hasFreezeAction: false,
    balanceAfter: 65000, latencyMs: 1.2, rulesetVersion: 'R-2', errorCode: null,
  },
  {
    sessionId: 'S-014', seq: 7, arrivalTime: '2026-12-10T23:30:00+06:00', eventTs: '2026-12-10T23:30:00+06:00',
    type: 'SESSION_END', accountId: null, customerId: null, processingState: 'PROCESSED', httpStatus: 200,
    decision: 'ACK', reasonCodes: ['NONE'], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 0.3, rulesetVersion: 'R-2', errorCode: null,
  },
  {
    sessionId: 'S-019', seq: 4, arrivalTime: '2026-12-10T23:41:02+06:00', eventTs: '2026-12-10T23:41:00+06:00',
    type: 'TRANSFER', accountId: 'A-201', customerId: 'C-201', processingState: 'PROCESSED', httpStatus: 200,
    decision: 'DECLINE', reasonCodes: ['MULE_ACTIVITY'], matchedRules: ['R-MULE-01'], hasFreezeAction: true,
    balanceAfter: 42000, latencyMs: 1.7, rulesetVersion: 'R-4', errorCode: null,
  },
  {
    sessionId: 'S-019', seq: 5, arrivalTime: '2026-12-10T23:42:11+06:00', eventTs: '2026-12-10T23:42:10+06:00',
    type: 'MFS_CASHOUT', accountId: 'A-202', customerId: 'C-202', processingState: 'PROCESSED', httpStatus: 200,
    decision: 'APPROVE', reasonCodes: ['HOLD_CAPACITY_EXCEEDED'], matchedRules: ['R-HOLD-02'], hasFreezeAction: false,
    balanceAfter: 18500, latencyMs: 1.4, rulesetVersion: 'R-4', errorCode: null,
  },
  {
    sessionId: 'S-022', seq: 3, arrivalTime: '2026-12-10T23:43:12+06:00', eventTs: '2026-12-10T23:43:10+06:00',
    type: 'RULES_UPDATE', accountId: null, customerId: null, processingState: 'COMPILATION_FAILED', httpStatus: 422,
    decision: null, reasonCodes: [], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 2.6, rulesetVersion: 'R-1', errorCode: 'COMPILATION_FAILED',
  },
  {
    sessionId: 'S-022', seq: 2, arrivalTime: '2026-12-10T23:44:05+06:00', eventTs: '2026-12-10T23:42:00+06:00',
    type: 'TRANSFER', accountId: 'A-301', customerId: 'C-301', processingState: 'STALE_SEQ', httpStatus: 409,
    decision: null, reasonCodes: [], matchedRules: [], hasFreezeAction: false, balanceAfter: null,
    latencyMs: 0.2, rulesetVersion: 'R-1', errorCode: 'STALE_SEQ',
  },
];

export const DEMO_RULESETS: Record<string, CompiledRulesetView> = {
  'S-014': {
    sessionId: 'S-014',
    version: 'R-2',
    astHash: '9d1ea87beca631a3',
    defaultDecision: 'APPROVE',
    defaultReason: 'NONE',
    compileStatus: 'compiled',
    factsReadByEnabled: ['f.mins_since_sim_swap', 'counterparty.is_new', 'f.out_count_10m', 'f.failed_logins_45m'],
    rules: [
      {
        id: 'R-ATO-02',
        priority: 10,
        enabled: true,
        compileStatus: 'compiled',
        originalText:
          "Decline it as an account takeover and freeze the account when three things come together: the customer's latest SIM swap was 60 minutes ago or less, it's a transfer to a payee this customer has never paid before, and either the amount is at least 50000 Taka or this account already made at least 1 outgoing payment (a transfer, MFS cash-out, card payment or bill payment) in the 10 minutes before this one. Once that matches, don't check any further rules.",
        ast: {
          all: [
            { fact: 'f.mins_since_sim_swap', op: 'lte', value: 60 },
            { fact: 'counterparty.is_new', op: 'eq', value: true },
            {
              any: [
                { fact: 'event.amount', op: 'gte', value: 50000 },
                { fact: 'f.out_count_10m', op: 'gte', value: 1 },
              ],
            },
          ],
        },
        decision: 'DECLINE',
        reason: 'ACCOUNT_TAKEOVER',
        freeze: true,
        stop: true,
        factsUsed: ['f.mins_since_sim_swap', 'counterparty.is_new', 'event.amount', 'f.out_count_10m'],
      },
      {
        id: 'R-ATO-03',
        priority: 20,
        enabled: true,
        compileStatus: 'compiled',
        originalText:
          'If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.',
        ast: {
          all: [
            { fact: 'f.failed_logins_45m', op: 'gte', value: 2 },
            { fact: 'f.mins_since_sim_swap', op: 'lte', value: 60 },
          ],
        },
        decision: 'HOLD',
        reason: 'ACCOUNT_TAKEOVER',
        freeze: false,
        stop: false,
        factsUsed: ['f.failed_logins_45m', 'f.mins_since_sim_swap'],
      },
    ],
  },
  'S-019': {
    sessionId: 'S-019',
    version: 'R-4',
    astHash: '4f81c20e77b1209a',
    defaultDecision: 'APPROVE',
    defaultReason: 'NONE',
    compileStatus: 'compiled',
    factsReadByEnabled: ['f.senders_to_cp_60m', 'counterparty.confirmed_fraud'],
    rules: [
      {
        id: 'R-MULE-01',
        priority: 10,
        enabled: true,
        compileStatus: 'compiled',
        originalText:
          "If the bank's analysts have confirmed this payee as a fraudster, then decline it as mule activity, freeze the account, and don't check any further rules.",
        ast: { fact: 'counterparty.confirmed_fraud', op: 'eq', value: true },
        decision: 'DECLINE',
        reason: 'MULE_ACTIVITY',
        freeze: true,
        stop: true,
        factsUsed: ['counterparty.confirmed_fraud'],
      },
    ],
  },
  'S-022': {
    sessionId: 'S-022',
    version: 'R-1',
    astHash: null,
    defaultDecision: 'APPROVE',
    defaultReason: 'NONE',
    compileStatus: 'failed',
    factsReadByEnabled: [],
    rules: [
      {
        id: 'R-BROKEN-01',
        priority: 10,
        enabled: true,
        compileStatus: 'failed',
        originalText: 'Unparseable rule text without valid outcome or stop clause.',
        ast: null,
        decision: null,
        reason: null,
        freeze: false,
        stop: null,
        factsUsed: [],
      },
    ],
  },
};

export const DEMO_LEDGERS: Record<string, LedgerResponse> = {
  'S-014': {
    sessionId: 'S-014',
    holdCapacityPerHour: 5,
    confirmedFraudPayees: [],
    accounts: [
      {
        accountId: 'A-113',
        customerId: 'C-113',
        openingBalance: 80000,
        incomingCredits: 0,
        approvedDebits: 0,
        reservedAmount: 15000,
        availableBalance: 65000,
        frozen: false,
        openHolds: 1,
        lastEventTs: '2026-12-10T23:20:00+06:00',
      },
    ],
    holds: [
      {
        seq: 6,
        sessionId: 'S-014',
        accountId: 'A-113',
        amount: 15000,
        eventType: 'TRANSFER',
        createdAt: '2026-12-10T23:20:00+06:00',
        capacityHour: '2026-12-10 23:00+06',
        status: 'OPEN',
        verdict: null,
        resolutionTime: null,
        isInternal: false,
        receiverAccountId: null,
      },
    ],
    timeline: [
      {
        seq: 1, ts: '2026-12-10T22:30:00+06:00', accountId: 'A-113', type: 'SESSION_START',
        decision: 'ACK', delta: 0, availableAfter: 80000, note: 'Opening balance',
      },
      {
        seq: 6, ts: '2026-12-10T23:20:00+06:00', accountId: 'A-113', type: 'TRANSFER',
        decision: 'HOLD', delta: -15000, availableAfter: 65000, note: 'Reserved by R-ATO-03 (ACCOUNT_TAKEOVER)',
      },
    ],
  },
  'S-019': {
    sessionId: 'S-019',
    holdCapacityPerHour: 2,
    confirmedFraudPayees: ['X-909'],
    accounts: [
      {
        accountId: 'A-201', customerId: 'C-201', openingBalance: 42000, incomingCredits: 0,
        approvedDebits: 0, reservedAmount: 0, availableBalance: 42000, frozen: true, openHolds: 0,
        lastEventTs: '2026-12-10T23:41:00+06:00',
      },
      {
        accountId: 'A-202', customerId: 'C-202', openingBalance: 30000, incomingCredits: 5000,
        approvedDebits: 10500, reservedAmount: 6000, availableBalance: 18500, frozen: false, openHolds: 2,
        lastEventTs: '2026-12-10T23:42:10+06:00',
      },
    ],
    holds: [
      {
        seq: 2, sessionId: 'S-019', accountId: 'A-202', amount: 3000, eventType: 'TRANSFER',
        createdAt: '2026-12-10T23:35:00+06:00', capacityHour: '2026-12-10 23:00+06',
        status: 'OPEN', verdict: null, resolutionTime: null, isInternal: false, receiverAccountId: null,
      },
      {
        seq: 3, sessionId: 'S-019', accountId: 'A-202', amount: 3000, eventType: 'TRANSFER',
        createdAt: '2026-12-10T23:38:00+06:00', capacityHour: '2026-12-10 23:00+06',
        status: 'OPEN', verdict: null, resolutionTime: null, isInternal: true, receiverAccountId: 'A-201',
      },
    ],
    timeline: [
      {
        seq: 4, ts: '2026-12-10T23:41:00+06:00', accountId: 'A-201', type: 'TRANSFER',
        decision: 'DECLINE', delta: 0, availableAfter: 42000, note: 'Declined & frozen by R-MULE-01',
      },
      {
        seq: 5, ts: '2026-12-10T23:42:10+06:00', accountId: 'A-202', type: 'MFS_CASHOUT',
        decision: 'APPROVE', delta: -10500, availableAfter: 18500, note: 'HOLD_CAPACITY_EXCEEDED -> APPROVE',
      },
    ],
  },
  'S-022': {
    sessionId: 'S-022',
    holdCapacityPerHour: 5,
    confirmedFraudPayees: [],
    accounts: [
      {
        accountId: 'A-301', customerId: 'C-301', openingBalance: 50000, incomingCredits: 0,
        approvedDebits: 0, reservedAmount: 0, availableBalance: 50000, frozen: false, openHolds: 0,
        lastEventTs: '2026-12-10T23:42:00+06:00',
      },
    ],
    holds: [],
    timeline: [],
  },
};

export function getDemoEventDetail(sessionId: string, seq: number): EventDetail | null {
  const record = DEMO_EVENTS.find((e) => e.sessionId === sessionId && e.seq === seq);
  if (!record) return null;

  if (sessionId === 'S-014' && seq === 6) {
    return {
      record,
      payload: {
        session_id: 'S-014', seq: 6, type: 'TRANSFER',
        ts: '2026-12-10T23:20:00+06:00', received_at: '2026-12-10T23:20:03+06:00',
        account_id: 'A-113', amount: 15000, rail: 'NPSB', device_id: 'D-ff02', geo: 'Dhaka',
        counterparty: { account_id: 'X-771', bank: 'Eastern Bank', name: 'Rakib Traders', first_seen: null },
        memo: 'invest bonus',
      },
      response: {
        decision: 'HOLD',
        reason_codes: ['ACCOUNT_TAKEOVER'],
        matched_rules: ['R-ATO-03'],
        actions: [],
        balance_after: 65000,
        facts: {
          'f.mins_since_sim_swap': 15,
          'counterparty.is_new': true,
          'f.out_count_10m': 0,
          'f.failed_logins_45m': 2,
        },
        explanation:
          'HOLD by R-ATO-03 (ACCOUNT_TAKEOVER); facts: f.mins_since_sim_swap=15, counterparty.is_new=true, f.out_count_10m=0, f.failed_logins_45m=2.',
      },
      factsRead: {
        'f.mins_since_sim_swap': 15,
        'counterparty.is_new': true,
        'f.out_count_10m': 0,
        'f.failed_logins_45m': 2,
      },
      ruleTrace: [
        { ruleId: 'R-ATO-02', priority: 10, matched: false, stopped: false, decision: 'DECLINE', reason: 'ACCOUNT_TAKEOVER', freeze: true },
        { ruleId: 'R-ATO-03', priority: 20, matched: true, stopped: false, decision: 'HOLD', reason: 'ACCOUNT_TAKEOVER', freeze: false },
      ],
      ledgerEffect: { accountId: 'A-113', before: 80000, delta: -15000, after: 65000, effect: 'HOLD reservation' },
      timing: { eventTs: record.eventTs, receivedAt: record.arrivalTime, processingMs: record.latencyMs, outOfOrderWaitMs: 0 },
    };
  }

  return {
    record,
    payload: {
      session_id: record.sessionId,
      seq: record.seq,
      type: record.type,
      ts: record.eventTs,
      received_at: record.arrivalTime,
      ...(record.accountId ? { account_id: record.accountId } : {}),
    },
    response: record.errorCode
      ? { error: record.errorCode }
      : {
          decision: record.decision,
          reason_codes: record.reasonCodes,
          matched_rules: record.matchedRules,
          actions: record.hasFreezeAction && record.accountId ? [{ type: 'FREEZE', account_id: record.accountId }] : [],
          ...(record.balanceAfter !== null ? { balance_after: record.balanceAfter } : {}),
        },
    factsRead: null,
    ruleTrace: null,
    ledgerEffect:
      record.accountId && record.balanceAfter !== null
        ? { accountId: record.accountId, before: record.balanceAfter, delta: 0, after: record.balanceAfter, effect: record.decision ?? 'ERROR' }
        : null,
    timing: {
      eventTs: record.eventTs,
      receivedAt: record.arrivalTime,
      processingMs: record.latencyMs,
      outOfOrderWaitMs: record.processingState === 'OUT_OF_ORDER' ? 30 : 0,
    },
  };
}

export const DEMO_OVERVIEW: OverviewMetrics = {
  health: 'healthy',
  latencyMs: { p50: 1.6, p95: 2.8, p99: 3.5 },
  requestsPerMin: 142,
  activeSessions: 1,
  eventsProcessed: 11,
  duplicateEvents: 0,
  outOfOrderEvents: 2,
  openHolds: 3,
  frozenAccounts: 1,
  compileFailures: 1,
  decisionDistribution: { APPROVE: 1, HOLD: 1, DECLINE: 1, ACK: 6 },
  latencySeries: [
    { time: '23:10', p50: 1.2, p95: 2.1, p99: 2.9 },
    { time: '23:15', p50: 1.4, p95: 2.4, p99: 3.1 },
    { time: '23:20', p50: 1.6, p95: 2.8, p99: 3.5 },
    { time: '23:25', p50: 1.3, p95: 2.5, p99: 3.2 },
    { time: '23:30', p50: 1.5, p95: 2.7, p99: 3.4 },
    { time: '23:35', p50: 1.7, p95: 3.0, p99: 3.8 },
    { time: '23:40', p50: 1.6, p95: 2.8, p99: 3.5 },
  ],
  attentionItems: [
    {
      id: 'att-gap',
      severity: 'signal',
      summary: '1 session waiting on a sequence gap (S-019)',
      detail: 'Gap timeout 1500ms active on next expected seq 6',
      linkTo: '/sessions',
    },
    {
      id: 'att-cap',
      severity: 'hold',
      summary: '2 open holds at analyst capacity on S-019 (2/2 this hour)',
      detail: 'Subsequent HOLD on seq 5 converted to APPROVE (HOLD_CAPACITY_EXCEEDED)',
      linkTo: '/ledger',
    },
    {
      id: 'att-compile',
      severity: 'risk',
      summary: '1 ruleset compilation failure (422 COMPILATION_FAILED on S-022)',
      detail: 'Previous ruleset R-1 remains in force; inspect rule text',
      linkTo: '/rules',
    },
    {
      id: 'att-stale',
      severity: 'risk',
      summary: '1 stale-sequence rejection (409 STALE_SEQ on S-022 seq 2)',
      detail: 'Dropped event arrived after its slot was skipped',
      linkTo: '/events',
    },
  ],
  recentActivity: DEMO_EVENTS.slice(-8)
    .reverse()
    .map((e) => ({
      ts: e.eventTs,
      sessionId: e.sessionId,
      seq: e.seq,
      type: e.type,
      decision: e.decision,
      httpStatus: e.httpStatus,
      accountId: e.accountId,
      rulesetVersion: e.rulesetVersion,
      latencyMs: e.latencyMs,
    })),
  updatedAt: '23:44:05',
};

export const DEMO_DIAGNOSTICS: DiagnosticsSnapshot = {
  latencyHistogram: [
    { bucket: '0–1ms', count: 5 },
    { bucket: '1–2ms', count: 4 },
    { bucket: '2–5ms', count: 1 },
    { bucket: '5–50ms', count: 1 },
    { bucket: '50ms+', count: 0 },
  ],
  statusDistribution: [
    { status: '200', count: 9 },
    { status: '409', count: 1 },
    { status: '422', count: 1 },
  ],
  errorDistribution: [
    { code: 'STALE_SEQ', count: 1 },
    { code: 'COMPILATION_FAILED', count: 1 },
  ],
  compileFailures: 1,
  duplicateRatePct: 0.0,
  outOfOrderRatePct: 18.2,
  staleSeqRatePct: 9.1,
  activeSessionCount: 1,
  totalEventsInMemory: 11,
  slowestRequests: [...DEMO_EVENTS]
    .sort((a, b) => b.latencyMs - a.latencyMs)
    .slice(0, 5)
    .map((e) => ({
      ts: e.eventTs,
      sessionId: e.sessionId,
      seq: e.seq,
      type: e.type,
      decision: e.decision,
      httpStatus: e.httpStatus,
      accountId: e.accountId,
      rulesetVersion: e.rulesetVersion,
      latencyMs: e.latencyMs,
    })),
  recentLogs: DEMO_EVENTS.slice(-6)
    .reverse()
    .map((e) => ({
      ts: e.arrivalTime,
      level: e.httpStatus >= 400 ? 'WARN' : 'INFO',
      sessionId: e.sessionId,
      seq: e.seq,
      type: e.type,
      rulesetVersion: e.rulesetVersion,
      decision: e.decision,
      status: e.httpStatus,
      latencyMs: e.latencyMs,
      message: e.errorCode
        ? `Rejected ${e.type} seq=${e.seq} with ${e.httpStatus} ${e.errorCode}`
        : `Processed ${e.type} seq=${e.seq} -> ${e.decision}`,
    })),
};
