import React from 'react';
import { CheckCircle2, Clock, DollarSign, Layers, ShieldCheck, ShieldX } from 'lucide-react';
import type { StatsResponse } from '../types/api';

interface KpiCardsProps {
  stats?: StatsResponse;
}

export const KpiCards: React.FC<KpiCardsProps> = ({ stats }) => {
  const total = stats?.total_transactions ?? 0;
  const approves = stats?.counts_by_decision?.approve ?? 0;
  const reviews = stats?.counts_by_decision?.review ?? 0;
  const blocks = stats?.counts_by_decision?.block ?? 0;

  const approvePct = total > 0 ? ((approves / total) * 100).toFixed(1) : '0.0';
  const reviewPct = total > 0 ? ((reviews / total) * 100).toFixed(1) : '0.0';
  const blockPct = total > 0 ? ((blocks / total) * 100).toFixed(1) : '0.0';

  const approveAmt = stats?.amount_by_decision?.approve ?? 0;
  const reviewAmt = stats?.amount_by_decision?.review ?? 0;
  const blockAmt = stats?.amount_by_decision?.block ?? 0;

  const p95Latency = stats?.latency_ms?.p95 ?? 0;
  const p50Latency = stats?.latency_ms?.p50 ?? 0;

  return (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-6">
      {/* 1. Total Scored */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-slate-400 mb-1">
          <span className="text-xs font-medium">Total Volume</span>
          <Layers className="w-4 h-4 text-blue-400" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-white">{total.toLocaleString()}</div>
          <div className="text-xs text-slate-400 mt-1">Total transactions</div>
        </div>
      </div>

      {/* 2. Approve Tier */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-emerald-400 mb-1">
          <span className="text-xs font-medium">Approve Tier</span>
          <CheckCircle2 className="w-4 h-4" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-emerald-400">
            {approves.toLocaleString()} <span className="text-xs font-normal text-slate-400">({approvePct}%)</span>
          </div>
          <div className="text-xs text-slate-400 mt-1 font-mono">${approveAmt.toLocaleString(undefined, { maximumFractionDigits: 0 })}</div>
        </div>
      </div>

      {/* 3. Review Tier */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-amber-400 mb-1">
          <span className="text-xs font-medium">Review Tier</span>
          <ShieldCheck className="w-4 h-4" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-amber-400">
            {reviews.toLocaleString()} <span className="text-xs font-normal text-slate-400">({reviewPct}%)</span>
          </div>
          <div className="text-xs text-slate-400 mt-1 font-mono">${reviewAmt.toLocaleString(undefined, { maximumFractionDigits: 0 })}</div>
        </div>
      </div>

      {/* 4. Block Tier */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-rose-400 mb-1">
          <span className="text-xs font-medium">Block Tier</span>
          <ShieldX className="w-4 h-4" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-rose-400">
            {blocks.toLocaleString()} <span className="text-xs font-normal text-slate-400">({blockPct}%)</span>
          </div>
          <div className="text-xs text-slate-400 mt-1 font-mono">${blockAmt.toLocaleString(undefined, { maximumFractionDigits: 0 })}</div>
        </div>
      </div>

      {/* 5. Latency Percentiles */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-cyan-400 mb-1">
          <span className="text-xs font-medium">p95 Latency</span>
          <Clock className="w-4 h-4" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-cyan-400">
            {p95Latency.toFixed(1)} <span className="text-xs font-normal text-slate-400">ms</span>
          </div>
          <div className="text-xs text-slate-400 mt-1">p50: {p50Latency.toFixed(1)} ms (budget &lt; 50ms)</div>
        </div>
      </div>

      {/* 6. Blocked Fraud Protection */}
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-3 shadow flex flex-col justify-between">
        <div className="flex items-center justify-between text-indigo-400 mb-1">
          <span className="text-xs font-medium">Blocked Fraud</span>
          <DollarSign className="w-4 h-4" />
        </div>
        <div>
          <div className="text-xl font-bold font-mono text-indigo-300">
            ${blockAmt.toLocaleString(undefined, { maximumFractionDigits: 0 })}
          </div>
          <div className="text-xs text-slate-400 mt-1">High-confidence prevention</div>
        </div>
      </div>
    </div>
  );
};
