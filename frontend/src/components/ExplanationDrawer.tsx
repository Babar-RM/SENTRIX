import React from 'react';
import { AlertCircle, ArrowDown, ArrowUp, X } from 'lucide-react';
import type { RecentPredictionItem } from '../types/api';

interface ExplanationDrawerProps {
  item: RecentPredictionItem | null;
  onClose: () => void;
}

export const ExplanationDrawer: React.FC<ExplanationDrawerProps> = ({ item, onClose }) => {
  if (!item) return null;

  return (
    <div className="fixed inset-y-0 right-0 w-full sm:w-[480px] bg-slate-900 border-l border-slate-800 shadow-2xl z-50 flex flex-col">
      {/* Header */}
      <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/80">
        <div>
          <h3 className="font-semibold text-white text-base flex items-center gap-2">
            <span>Transaction Review</span>
            <span
              className={`text-xs px-2 py-0.5 rounded font-bold uppercase border ${
                item.decision === 'block'
                  ? 'bg-rose-950 text-rose-300 border-rose-800'
                  : item.decision === 'review'
                  ? 'bg-amber-950 text-amber-300 border-amber-800'
                  : 'bg-emerald-950 text-emerald-300 border-emerald-800'
              }`}
            >
              {item.decision}
            </span>
          </h3>
          <p className="font-mono text-xs text-slate-400 mt-0.5">{item.transaction_id}</p>
        </div>
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Body Content */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {/* Core Attributes Card */}
        <div className="grid grid-cols-2 gap-3 bg-slate-950 p-4 rounded-xl border border-slate-800">
          <div>
            <div className="text-xs text-slate-400">Transaction Amount</div>
            <div className="text-lg font-bold font-mono text-white">${item.amount.toFixed(2)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-400">Risk Score</div>
            <div className="text-lg font-bold font-mono text-blue-400">{item.score.toFixed(4)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-400">Scoring Latency</div>
            <div className="text-sm font-mono text-slate-300">{item.latency_ms.toFixed(2)} ms</div>
          </div>
          <div>
            <div className="text-xs text-slate-400">Model Version</div>
            <div className="text-sm font-mono text-slate-300 truncate">{item.model_version}</div>
          </div>
        </div>

        {/* Mandatory Regulatory / SHAP Compliance Disclaimer (SENTRIX Rule 2.5) */}
        <div className="p-3.5 bg-blue-950/40 border border-blue-800/60 rounded-xl text-xs text-blue-300 flex items-start gap-2.5">
          <AlertCircle className="w-4 h-4 text-blue-400 flex-shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold text-blue-200">
              Key model drivers (statistical associations, not legal proof of fraud)
            </div>
            <p className="text-blue-300/80 mt-0.5">
              Features are derived via LightGBM TreeSHAP in log-odds contribution space relative to the base reference rate.
            </p>
          </div>
        </div>

        {/* TreeSHAP Explanation Factors */}
        <div>
          <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-3">
            Top Risk Contributors
          </h4>

          {!item.reasons || item.reasons.length === 0 ? (
            <div className="p-4 bg-slate-950 rounded-lg border border-slate-800 text-xs text-slate-400 text-center">
              No elevated risk drivers detected for this transaction tier.
            </div>
          ) : (
            <div className="space-y-3">
              {item.reasons.map((reason, idx) => {
                const isRisk = reason.direction === 'raises_risk';
                return (
                  <div
                    key={idx}
                    className="p-3.5 bg-slate-950 rounded-xl border border-slate-800/80 hover:border-slate-700 transition"
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="font-medium text-sm text-slate-200">{reason.label}</span>
                      <span
                        className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded font-mono font-semibold ${
                          isRisk
                            ? 'bg-rose-950 text-rose-300 border border-rose-800/60'
                            : 'bg-emerald-950 text-emerald-300 border border-emerald-800/60'
                        }`}
                      >
                        {isRisk ? <ArrowUp className="w-3 h-3 text-rose-400" /> : <ArrowDown className="w-3 h-3 text-emerald-400" />}
                        {(reason.contribution ?? 0) > 0 ? `+${(reason.contribution ?? 0).toFixed(3)}` : (reason.contribution ?? 0).toFixed(3)} log-odds
                      </span>
                    </div>

                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span className="font-mono text-slate-500">{reason.feature}</span>
                      <span>
                        Value: <strong className="text-slate-300 font-mono">{String(reason.value)}</strong>
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Footer Operator Actions */}
      <div className="p-4 border-t border-slate-800 bg-slate-950/80 flex items-center justify-end gap-3">
        <button
          onClick={onClose}
          className="px-4 py-2 rounded-lg text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800 transition"
        >
          Close Drawer
        </button>
      </div>
    </div>
  );
};
