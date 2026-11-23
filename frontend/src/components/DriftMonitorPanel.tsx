import React from 'react';
import { AlertTriangle, CheckCircle, ShieldAlert, TrendingUp } from 'lucide-react';
import type { DriftResponse, DriftTier } from '../types/api';

interface DriftMonitorPanelProps {
  drift?: DriftResponse;
  isLoading: boolean;
}

export const DriftMonitorPanel: React.FC<DriftMonitorPanelProps> = ({ drift, isLoading }) => {
  const getStatusBadge = (status?: DriftTier) => {
    switch (status) {
      case 'ok':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-950 text-emerald-300 border border-emerald-800">
            <CheckCircle className="w-3.5 h-3.5 text-emerald-400" /> STABLE (OK)
          </span>
        );
      case 'warning':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-950 text-amber-300 border border-amber-800 animate-pulse">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-400" /> MODERATE SHIFT
          </span>
        );
      case 'alert':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-950 text-rose-300 border border-rose-800 animate-pulse">
            <ShieldAlert className="w-3.5 h-3.5 text-rose-400" /> DRIFT ALERT
          </span>
        );
      case 'insufficient_data':
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700">
            INSUFFICIENT DATA (&lt;300 tx)
          </span>
        );
    }
  };

  const getTierPill = (level: DriftTier) => {
    switch (level) {
      case 'alert':
        return <span className="text-xs px-2 py-0.5 rounded bg-rose-950 text-rose-300 border border-rose-800 font-bold uppercase">ALERT</span>;
      case 'warning':
        return <span className="text-xs px-2 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800 font-semibold uppercase">WARN</span>;
      case 'ok':
      default:
        return <span className="text-xs px-2 py-0.5 rounded bg-emerald-950/80 text-emerald-300 border border-emerald-800/80 uppercase">OK</span>;
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow flex flex-col h-full">
      <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-3">
        <div className="flex items-center gap-2">
          <TrendingUp className="w-4 h-4 text-blue-400" />
          <h3 className="font-semibold text-sm text-white">Population Drift Monitor (PSI)</h3>
        </div>
        <div>{getStatusBadge(drift?.status)}</div>
      </div>

      {isLoading ? (
        <div className="p-8 text-center text-slate-500 text-xs">Evaluating statistical stability...</div>
      ) : !drift || drift.status === 'insufficient_data' ? (
        <div className="p-6 bg-slate-950/60 rounded-lg border border-slate-800 text-center text-xs text-slate-400">
          <p className="font-medium text-slate-300 mb-1">Insufficient Window Size</p>
          <p>Requires at least 300 processed transactions to calculate valid Population Stability Index.</p>
          <p className="mt-2 font-mono text-slate-500">Current sample: {drift?.window_size ?? 0} records</p>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Readout stats */}
          <div className="grid grid-cols-2 gap-3 bg-slate-950 p-3 rounded-lg border border-slate-800 text-xs">
            <div>
              <span className="text-slate-400">Score Distribution PSI:</span>
              <div className="text-sm font-mono font-bold text-white mt-0.5">
                {drift.score_psi !== null ? drift.score_psi.toFixed(4) : 'N/A'}
              </div>
            </div>
            <div>
              <span className="text-slate-400">Flag Rate (Live vs Baseline):</span>
              <div className="text-sm font-mono font-bold text-white mt-0.5">
                {((drift.flag_rate?.current ?? 0) * 100).toFixed(1)}%{' '}
                <span className="text-xs font-normal text-slate-400">
                  (ref: {((drift.flag_rate?.reference ?? 0.0582) * 100).toFixed(1)}%)
                </span>
              </div>
            </div>
          </div>

          {/* Feature Drift Table */}
          <div className="overflow-x-auto max-h-[160px] overflow-y-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-950 sticky top-0 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-1.5 px-2">Monitored Feature</th>
                  <th className="py-1.5 px-2">PSI</th>
                  <th className="py-1.5 px-2 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {drift.features.slice(0, 8).map((f) => (
                  <tr key={f.name} className="hover:bg-slate-800/40">
                    <td className="py-1.5 px-2 font-mono text-slate-300 font-medium">{f.name}</td>
                    <td className="py-1.5 px-2 font-mono text-slate-200">{f.psi.toFixed(4)}</td>
                    <td className="py-1.5 px-2 text-right">{getTierPill(f.level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
