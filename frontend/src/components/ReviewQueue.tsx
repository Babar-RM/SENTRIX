import React, { useState } from 'react';
import { ChevronRight, ShieldAlert } from 'lucide-react';
import type { RecentPredictionItem } from '../types/api';

interface ReviewQueueProps {
  items: RecentPredictionItem[];
  onSelect: (item: RecentPredictionItem) => void;
  selectedId?: string;
}

export const ReviewQueue: React.FC<ReviewQueueProps> = ({ items, onSelect, selectedId }) => {
  const [tierFilter, setTierFilter] = useState<'all' | 'review' | 'block'>('review');

  const filteredItems = items.filter((item) => {
    if (tierFilter === 'all') return item.decision === 'review' || item.decision === 'block';
    return item.decision === tierFilter;
  });

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl shadow overflow-hidden flex flex-col h-full">
      <div className="px-4 py-3 border-b border-slate-800 bg-slate-900/90 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-amber-400" />
          <h2 className="font-semibold text-sm text-white">Analyst Triage Queue</h2>
          <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 font-mono">
            {filteredItems.length} flagged
          </span>
        </div>

        {/* Filter Pill */}
        <div className="flex items-center gap-1 bg-slate-950 p-0.5 rounded-lg border border-slate-800 text-xs">
          <button
            onClick={() => setTierFilter('review')}
            className={`px-2.5 py-1 rounded font-medium transition ${
              tierFilter === 'review'
                ? 'bg-amber-950 text-amber-300 border border-amber-800'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Review ({items.filter((i) => i.decision === 'review').length})
          </button>
          <button
            onClick={() => setTierFilter('block')}
            className={`px-2.5 py-1 rounded font-medium transition ${
              tierFilter === 'block'
                ? 'bg-rose-950 text-rose-300 border border-rose-800'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            Block ({items.filter((i) => i.decision === 'block').length})
          </button>
          <button
            onClick={() => setTierFilter('all')}
            className={`px-2 py-1 rounded font-medium transition ${
              tierFilter === 'all'
                ? 'bg-slate-800 text-slate-200'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            All
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto max-h-[460px]">
        {filteredItems.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-xs">
            Queue clear. No transactions currently require operator inspection.
          </div>
        ) : (
          <div className="divide-y divide-slate-800/60">
            {filteredItems.map((item) => {
              const isSelected = selectedId === item.transaction_id;
              const topReason = item.reasons && item.reasons.length > 0 ? item.reasons[0] : null;

              return (
                <div
                  key={item.id}
                  onClick={() => onSelect(item)}
                  className={`p-3 cursor-pointer transition flex items-center justify-between gap-3 ${
                    isSelected
                      ? 'bg-blue-950/40 border-l-4 border-blue-500'
                      : 'hover:bg-slate-800/40'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-mono font-medium text-slate-200 text-xs truncate">
                        {item.transaction_id}
                      </span>
                      <span
                        className={`text-xs px-2 py-0.5 rounded-full font-semibold border ${
                          item.decision === 'block'
                            ? 'bg-rose-950/80 text-rose-300 border-rose-800'
                            : 'bg-amber-950/80 text-amber-300 border-amber-800'
                        }`}
                      >
                        {item.decision.toUpperCase()}
                      </span>
                      <span className="text-xs font-mono text-slate-400">
                        ${item.amount.toFixed(2)}
                      </span>
                    </div>

                    {topReason ? (
                      <p className="text-xs text-slate-400 truncate">
                        Primary driver: <span className="text-slate-300 font-medium">{topReason.label}</span>{' '}
                        <span className="text-rose-400 font-mono">
                          (+{(topReason.contribution ?? 0).toFixed(2)} log-odds)
                        </span>
                      </p>
                    ) : (
                      <p className="text-xs text-slate-500">TreeSHAP breakdown ready for inspection</p>
                    )}
                  </div>

                  <div className="text-right flex items-center gap-3">
                    <div>
                      <div className="text-xs text-slate-400">Risk Score</div>
                      <div className="text-sm font-bold font-mono text-white">
                        {item.score.toFixed(4)}
                      </div>
                    </div>
                    <ChevronRight className="w-5 h-5 text-slate-500" />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
