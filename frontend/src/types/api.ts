export type DecisionTier = 'approve' | 'review' | 'block';

export interface ReasonItem {
  feature: string;
  label: string;
  value: string | number | null;
  contribution: number;
  direction: 'raises_risk' | 'lowers_risk';
}

export interface RecentPredictionItem {
  id: number;
  ts_utc: string;
  transaction_id: string;
  transaction_dt: number | null;
  amount: number;
  score: number;
  decision: DecisionTier;
  latency_ms: number;
  model_version: string;
  source: string;
  actual_label: number | null;
  reasons: ReasonItem[] | null;
}

export interface RecentPredictionsResponse {
  items: RecentPredictionItem[];
  total: number;
}

export interface DecisionStatsItem {
  count: number;
  percentage: number;
  total_amount: number;
}

export interface LatencyPercentiles {
  p50: number;
  p90: number;
  p95: number;
  p99: number;
  min: number;
  max: number;
  avg: number;
}

export interface ScoreHistogramBin {
  bin_start: number;
  bin_end: number;
  count: number;
  percentage: number;
}

export interface StatsResponse {
  total_transactions: number;
  window_minutes: number | null;
  counts_by_decision: Record<DecisionTier, number>;
  percentages_by_decision: Record<DecisionTier, number>;
  amount_by_decision: Record<DecisionTier, number>;
  latency_ms: LatencyPercentiles;
  score_distribution: ScoreHistogramBin[];
  updated_at: string;
}

export type SimulatorState = 'idle' | 'running' | 'paused' | 'stopped' | 'finished';

export interface SimulatorStatusResponse {
  state: SimulatorState;
  sent: number;
  total: number;
  rate_per_sec: number;
  pass: number;
  amount_multiplier: number;
  started_at: string | null;
}

export interface SimulatorStartPayload {
  rate_per_sec: number;
  loop: boolean;
  start_index: number;
  amount_multiplier: number;
}

export type DriftTier = 'ok' | 'warning' | 'alert' | 'insufficient_data';

export interface DriftFeatureItem {
  name: string;
  psi: number;
  level: DriftTier;
}

export interface DriftResponse {
  status: DriftTier;
  window_size: number;
  score_psi: number | null;
  flag_rate: {
    current: number;
    reference: number;
  } | null;
  features: DriftFeatureItem[];
  reference: {
    features: string;
    scores: string;
  };
  generated_at: string;
}

export interface ModelInfoResponse {
  service: string;
  model_version: string;
  checksum_sha256: string;
  feature_count: number;
  thresholds: {
    review: number;
    block: number;
  };
  test_metrics: {
    test_pr_auc: number;
    test_roc_auc: number;
    [key: string]: unknown;
  } | null;
}

export interface HealthResponse {
  status: string;
  service: string;
  model_loaded: boolean;
  version: string;
}
