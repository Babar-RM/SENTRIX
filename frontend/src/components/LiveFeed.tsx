import React from 'react';
import { CheckCircle2, ChevronRight, ShieldAlert, ShieldCheck } from 'lucide-react';
import type { DecisionTier, RecentPredictionItem } from '../types/api';

interface LiveFeedProps {
  items: RecentPredictionItem[];
  onSelect: (item: RecentPredictionItem) => void;
  selectedId?: string;
}

export const LiveFeed: React.FC<LiveFeedProps> = ({ items, onSelect, selectedId }) => {
  const getBadge = (decision: DecisionTier) => {
    switch (decision) {
      case 'approve':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-950/80 text-emerald-300 border border-emerald-800">
            <CheckCircle2 className="w-3 h-3 text-emerald-400" /> Approve
          </span>
        );
      case 'review':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-950/80 text-amber-300 border border-amber-800">
            <ShieldCheck className="w-3 h-3 text-amber-400" /> Review
          </span>
        );
      case 'block':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-rose-950/80 text-rose-300 border border-rose-800">
            <ShieldAlert className="w-3 h-3 text-rose-400" /> Block
          </span>
        );
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl shadow overflow-hidden flex flex-col h-full">
      <div className="px-4 py-3 border-b border-slate-800 bg-slate-900/90 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <h2 className="font-semibold text-sm text-white">Live Authorization Stream</h2>
        </div>
        <span className="text-xs text-slate-400 font-mono">1s poll</span>
      </div>

      <div className="flex-1 overflow-y-auto max-h-[460px]">
        {items.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-xs">
            Awaiting streaming transactions. Start stream replay above to observe live scoring.
          </div>
        ) : (
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-slate-950/60 sticky top-0 border-b border-slate-800 text-slate-400 font-medium">
              <tr>
                <th className="py-2.5 px-3">Tx ID</th>
                <th className="py-2.5 px-3">Amount</th>
                <th className="py-2.5 px-3">Risk Score</th>
                <th className="py-2.5 px-3">Decision</th>
                <th className="py-2.5 px-3">Latency</th>
                <th className="py-2.5 px-2 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {items.map((item) => {
                const isSelected = selectedId === item.transaction_id;
                return (
                  <tr
                    key={item.id}
                    onClick={() => onSelect(item)}
                    className={`cursor-pointer transition-colors ${
                      isSelected
                        ? 'bg-blue-950/40 border-l-2 border-blue-500'
                        : 'hover:bg-slate-800/40'
                    }`}
                  >
                    <td className="py-2.5 px-3 font-mono text-slate-300 font-medium truncate max-w-[120px]">
                      {item.transaction_id}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-200">
                      ${item.amount.toFixed(2)}
                    </td>
                    <td className="py-2.5 px-3 font-mono">
                      <span
                        className={
                          item.score >= 0.4116
                            ? 'text-rose-400 font-bold'
                            : item.score >= 0.02
                            ? 'text-amber-400 font-bold'
                            : 'text-emerald-400'
                        }
                      >
                        {item.score.toFixed(4)}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">{getBadge(item.decision)}</td>
                    <td className="py-2.5 px-3 font-mono text-slate-400">
                      {item.latency_ms.toFixed(1)}ms
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <button
                        type="button"
                        aria-label={`Inspect ${item.transaction_id}`}
                        className="p-1 hover:text-blue-400 text-slate-500 transition"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};
