import React from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import type { ScoreHistogramBin } from '../types/api';

interface ScoreDistributionChartProps {
  data?: ScoreHistogramBin[];
  reviewThreshold?: number;
  blockThreshold?: number;
}

export const ScoreDistributionChart: React.FC<ScoreDistributionChartProps> = ({
  data = [],
  reviewThreshold = 0.02,
  blockThreshold = 0.4116,
}) => {
  const chartData = data.map((b) => ({
    range: `${b.bin_start.toFixed(2)}-${b.bin_end.toFixed(2)}`,
    midpoint: (b.bin_start + b.bin_end) / 2,
    count: b.count,
    percentage: b.percentage,
  }));

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow flex flex-col h-full">
      <div className="flex items-center justify-between mb-2">
        <div>
          <h3 className="font-semibold text-sm text-white">Risk Score Distribution</h3>
          <p className="text-xs text-slate-400">
            Histogram overlaid with operational triage thresholds (Review: {reviewThreshold}, Block: {blockThreshold})
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="flex items-center gap-1 text-amber-400 font-medium">
            <span className="w-2.5 h-0.5 bg-amber-400 inline-block" /> Review (&ge;{reviewThreshold})
          </span>
          <span className="flex items-center gap-1 text-rose-400 font-medium">
            <span className="w-2.5 h-0.5 bg-rose-400 inline-block" /> Block (&ge;{blockThreshold})
          </span>
        </div>
      </div>

      <div className="flex-1 min-h-[220px] w-full">
        {chartData.length === 0 ? (
          <div className="h-full flex items-center justify-center text-xs text-slate-500">
            Awaiting score statistics...
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 20 }}>
              <XAxis
                dataKey="range"
                stroke="#64748b"
                fontSize={10}
                tickLine={false}
                angle={-25}
                textAnchor="end"
              />
              <YAxis
                stroke="#64748b"
                fontSize={10}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                content={({ active, payload }) => {
                  if (active && payload && payload.length) {
                    const d = payload[0].payload;
                    return (
                      <div className="bg-slate-950 border border-slate-800 p-2.5 rounded-lg shadow-xl text-xs">
                        <div className="font-mono text-slate-300 font-semibold mb-1">
                          Risk Score: {d.range}
                        </div>
                        <div className="text-blue-400 font-mono">Count: {d.count.toLocaleString()}</div>
                        <div className="text-slate-400 font-mono">Share: {d.percentage.toFixed(1)}%</div>
                      </div>
                    );
                  }
                  return null;
                }}
              />
              <Bar dataKey="count" fill="#3B82F6" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
};
