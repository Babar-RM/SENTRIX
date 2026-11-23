import React from 'react';
import { Activity, AlertTriangle, Cpu, Radio, ShieldAlert } from 'lucide-react';
import type { HealthResponse, ModelInfoResponse, SimulatorStatusResponse } from '../types/api';

interface NavbarProps {
  health?: HealthResponse;
  modelInfo?: ModelInfoResponse;
  simulator?: SimulatorStatusResponse;
}

export const Navbar: React.FC<NavbarProps> = ({ health, modelInfo, simulator }) => {
  const isSimulating = simulator?.state === 'running';
  const hasDrift = (simulator?.amount_multiplier ?? 1.0) !== 1.0;

  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="p-2 bg-blue-600/20 text-blue-400 rounded-lg border border-blue-500/30">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-lg tracking-wider text-white">SENTRIX</span>
              <span className="text-xs px-2 py-0.5 rounded-full bg-blue-950 text-blue-400 border border-blue-800">
                PROD-SCORING
              </span>
            </div>
            <p className="text-xs text-slate-400 hidden sm:block">
              Real-Time Financial Fraud Decision Platform
            </p>
          </div>
        </div>

        {/* Center Indicators */}
        <div className="hidden md:flex items-center gap-3">
          {isSimulating && (
            <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-950/80 border border-indigo-700/60 text-indigo-300 text-xs font-medium animate-pulse">
              <Radio className="w-3.5 h-3.5 text-indigo-400" />
              <span>Simulation: replayed held-out test transactions</span>
            </div>
          )}
          {hasDrift && isSimulating && (
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-950/80 border border-amber-600 text-amber-300 text-xs font-medium">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
              <span>Synthetic drift active ({simulator?.amount_multiplier}x)</span>
            </div>
          )}
        </div>

        {/* System & Model Provenance Badges */}
        <div className="flex items-center gap-3 text-xs">
          {modelInfo && (
            <div className="hidden lg:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700 text-slate-300">
              <Cpu className="w-3.5 h-3.5 text-slate-400" />
              <span>{modelInfo.model_version}</span>
              <span className="text-slate-500">|</span>
              <span className="text-slate-400">432 features</span>
              <span className="text-slate-500">|</span>
              <span className="text-emerald-400 font-mono">
                PR-AUC {modelInfo.test_metrics?.test_pr_auc ?? '0.555'}
              </span>
            </div>
          )}

          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-800/80 border border-slate-700">
            <Activity className={`w-3.5 h-3.5 ${health?.status === 'healthy' ? 'text-emerald-400' : 'text-amber-400'}`} />
            <span className="text-slate-300 font-medium">
              {health?.status === 'healthy' ? 'System Ready' : 'Connecting...'}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};
