import type {
  DriftResponse,
  HealthResponse,
  ModelInfoResponse,
  RecentPredictionsResponse,
  SimulatorStartPayload,
  SimulatorStatusResponse,
  StatsResponse,
} from '../types/api';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

async function fetchJson<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!res.ok) {
    let errorDetail = `HTTP ${res.status}: ${res.statusText}`;
    try {
      const errJson = await res.json();
      if (errJson && errJson.detail) {
        errorDetail = errJson.detail;
      }
    } catch {
      // Keep default error text
    }
    throw new Error(errorDetail);
  }

  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => fetchJson<HealthResponse>('/health'),

  getModelInfo: () => fetchJson<ModelInfoResponse>('/model-info'),

  getStats: (windowMinutes?: number) => {
    const query = windowMinutes ? `?window_minutes=${windowMinutes}` : '';
    return fetchJson<StatsResponse>(`/stats${query}`);
  },

  getRecentPredictions: (params?: {
    limit?: number;
    decision?: string;
    since_id?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.limit) q.set('limit', String(params.limit));
    if (params?.decision) q.set('decision', params.decision);
    if (params?.since_id !== undefined) q.set('since_id', String(params.since_id));
    const qs = q.toString() ? `?${q.toString()}` : '';
    return fetchJson<RecentPredictionsResponse>(`/predictions/recent${qs}`);
  },

  getSimulatorStatus: () => fetchJson<SimulatorStatusResponse>('/simulator/status'),

  startSimulator: (payload: SimulatorStartPayload) =>
    fetchJson<SimulatorStatusResponse>('/simulator/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  stopSimulator: () =>
    fetchJson<SimulatorStatusResponse>('/simulator/stop', {
      method: 'POST',
    }),

  getDrift: (params?: { window?: number; source?: string }) => {
    const q = new URLSearchParams();
    if (params?.window) q.set('window', String(params.window));
    if (params?.source) q.set('source', params.source);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return fetchJson<DriftResponse>(`/drift${qs}`);
  },
};
