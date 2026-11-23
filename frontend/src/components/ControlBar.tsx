import React, { useState } from 'react';
import { AlertCircle, Gauge, Pause, Play, RefreshCw, Zap } from 'lucide-react';
import type { SimulatorStartPayload, SimulatorStatusResponse } from '../types/api';

interface ControlBarProps {
  status?: SimulatorStatusResponse;
  onStart: (payload: SimulatorStartPayload) => void;
  onStop: () => void;
  isPending: boolean;
}

export const ControlBar: React.FC<ControlBarProps> = ({
  status,
  onStart,
  onStop,
  isPending,
}) => {
  const isRunning = status?.state === 'running';

  const [rate, setRate] = useState<number>(status?.rate_per_sec || 5);
  const [loop, setLoop] = useState<boolean>(true);
  const [multiplier, setMultiplier] = useState<number>(status?.amount_multiplier || 1.0);

  const handleToggle = () => {
    if (isRunning) {
      onStop();
    } else {
      onStart({
        rate_per_sec: rate,
        loop,
        start_index: 0,
        amount_multiplier: multiplier,
      });
    }
  };

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow-lg mb-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        {/* Left: Engine Status & Playback Trigger */}
        <div className="flex items-center gap-4">
          <button
            onClick={handleToggle}
            disabled={isPending}
            className={`px-5 py-2.5 rounded-lg font-semibold text-sm flex items-center gap-2 transition shadow-md ${
              isRunning
                ? 'bg-rose-600 hover:bg-rose-500 text-white shadow-rose-900/30'
                : 'bg-blue-600 hover:bg-blue-500 text-white shadow-blue-900/30'
            } disabled:opacity-50`}
          >
            {isRunning ? (
              <>
                <Pause className="w-4 h-4 fill-current" /> Stop Simulator
              </>
            ) : (
              <>
                <Play className="w-4 h-4 fill-current" /> Start Stream Replay
              </>
            )}
          </button>

          <div className="flex items-center gap-2 text-xs">
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                isRunning ? 'bg-emerald-400 animate-ping' : 'bg-slate-500'
              }`}
            />
            <span className="text-slate-300 font-medium capitalize">
              State: <strong className="text-white">{status?.state ?? 'idle'}</strong>
            </span>
            {status && (
              <span className="text-slate-400 ml-2">
                Processed: <strong className="text-slate-200">{status.sent}</strong> / {status.total} (Pass {status.pass})
              </span>
            )}
          </div>
        </div>

        {/* Right: Controls & Parameters */}
        <div className="flex flex-wrap items-center gap-6 text-xs text-slate-300">
          {/* Rate Dial */}
          <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <Gauge className="w-4 h-4 text-blue-400" />
            <label htmlFor="rate-input" className="font-medium text-slate-400">
              Throughput:
            </label>
            <input
              id="rate-input"
              type="range"
              min="1"
              max="50"
              value={rate}
              disabled={isRunning}
              onChange={(e) => setRate(Number(e.target.value))}
              className="w-24 accent-blue-500 cursor-pointer disabled:opacity-50"
            />
            <span className="font-mono font-semibold text-blue-400 w-12 text-right">
              {rate} tx/s
            </span>
          </div>

          {/* Synthetic Drift Perturbation */}
          <div className="flex items-center gap-2 bg-slate-950 px-3 py-1.5 rounded-lg border border-slate-800">
            <Zap className={`w-4 h-4 ${multiplier !== 1.0 ? 'text-amber-400' : 'text-slate-400'}`} />
            <label htmlFor="multiplier-input" className="font-medium text-slate-400">
              Amt Drift:
            </label>
            <select
              id="multiplier-input"
              value={multiplier}
              disabled={isRunning}
              onChange={(e) => setMultiplier(Number(e.target.value))}
              className="bg-slate-900 border border-slate-700 text-white rounded px-2 py-0.5 text-xs focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
            >
              <option value="1.0">1.0x (Normal)</option>
              <option value="1.5">1.5x (Moderate)</option>
              <option value="3.0">3.0x (Drift Alert)</option>
              <option value="5.0">5.0x (High Stress)</option>
              <option value="10.0">10.0x (Severe)</option>
            </select>
          </div>

          {/* Loop Option */}
          <div className="flex items-center gap-2">
            <input
              id="loop-toggle"
              type="checkbox"
              checked={loop}
              disabled={isRunning}
              onChange={(e) => setLoop(e.target.checked)}
              className="rounded bg-slate-900 border-slate-700 text-blue-600 focus:ring-blue-500 w-4 h-4"
            />
            <label htmlFor="loop-toggle" className="flex items-center gap-1 cursor-pointer">
              <RefreshCw className="w-3.5 h-3.5 text-slate-400" /> Loop dataset
            </label>
          </div>
        </div>
      </div>

      {isRunning && multiplier !== 1.0 && (
        <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center gap-2 text-xs text-amber-300">
          <AlertCircle className="w-4 h-4 text-amber-400 flex-shrink-0" />
          <span>
            Synthetic drift scale active at <strong>{multiplier}x</strong>. Notice population distribution shift in the Drift Monitor panel.
          </span>
        </div>
      )}
    </div>
  );
};
