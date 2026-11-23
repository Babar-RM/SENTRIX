import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './api/client';
import type { RecentPredictionItem, SimulatorStartPayload } from './types/api';

import { Navbar } from './components/Navbar';
import { ControlBar } from './components/ControlBar';
import { KpiCards } from './components/KpiCards';
import { LiveFeed } from './components/LiveFeed';
import { ReviewQueue } from './components/ReviewQueue';
import { ScoreDistributionChart } from './components/ScoreDistributionChart';
import { DriftMonitorPanel } from './components/DriftMonitorPanel';
import { ExplanationDrawer } from './components/ExplanationDrawer';

export const App: React.FC = () => {
  const queryClient = useQueryClient();
  const [selectedPrediction, setSelectedPrediction] = useState<RecentPredictionItem | null>(null);

  // Queries
  const { data: health } = useQuery({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 5000,
  });

  const { data: modelInfo } = useQuery({
    queryKey: ['modelInfo'],
    queryFn: api.getModelInfo,
    staleTime: 60000,
  });

  const { data: simulator } = useQuery({
    queryKey: ['simulatorStatus'],
    queryFn: api.getSimulatorStatus,
    refetchInterval: 2000,
  });

  const { data: stats } = useQuery({
    queryKey: ['stats'],
    queryFn: () => api.getStats(),
    refetchInterval: 2000,
  });

  const { data: recentPredictions } = useQuery({
    queryKey: ['recentPredictions'],
    queryFn: () => api.getRecentPredictions({ limit: 50 }),
    refetchInterval: 1000,
  });

  const { data: drift, isLoading: isDriftLoading } = useQuery({
    queryKey: ['drift'],
    queryFn: () => api.getDrift({ window: 1000 }),
    refetchInterval: 10000,
  });

  // Simulator Mutations
  const startMutation = useMutation({
    mutationFn: (payload: SimulatorStartPayload) => api.startSimulator(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['simulatorStatus'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
      queryClient.invalidateQueries({ queryKey: ['recentPredictions'] });
    },
  });

  const stopMutation = useMutation({
    mutationFn: api.stopSimulator,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['simulatorStatus'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
      queryClient.invalidateQueries({ queryKey: ['recentPredictions'] });
    },
  });

  const predictionsList = recentPredictions?.items ?? [];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      <Navbar health={health} modelInfo={modelInfo} simulator={simulator} />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        <ControlBar
          status={simulator}
          onStart={(payload) => startMutation.mutate(payload)}
          onStop={() => stopMutation.mutate()}
          isPending={startMutation.isPending || stopMutation.isPending}
        />

        <KpiCards stats={stats} />

        {/* Dashboard Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Column: Feeds & Queues */}
          <div className="lg:col-span-7 flex flex-col gap-6">
            <div className="h-[480px]">
              <LiveFeed
                items={predictionsList}
                onSelect={(item) => setSelectedPrediction(item)}
                selectedId={selectedPrediction ? String(selectedPrediction.id) : undefined}
              />
            </div>
            <div className="h-[480px]">
              <ReviewQueue
                items={predictionsList}
                onSelect={(item) => setSelectedPrediction(item)}
                selectedId={selectedPrediction ? String(selectedPrediction.id) : undefined}
              />
            </div>
          </div>

          {/* Right Column: Visualizations & Drift */}
          <div className="lg:col-span-5 flex flex-col gap-6">
            <div className="h-[360px]">
              <ScoreDistributionChart
                data={stats?.score_distribution}
                reviewThreshold={modelInfo?.thresholds?.review}
                blockThreshold={modelInfo?.thresholds?.block}
              />
            </div>
            <div>
              <DriftMonitorPanel drift={drift} isLoading={isDriftLoading} />
            </div>
          </div>
        </div>
      </main>

      {/* Slide-Over TreeSHAP Explanation Drawer */}
      <ExplanationDrawer
        item={selectedPrediction}
        onClose={() => setSelectedPrediction(null)}
      />
    </div>
  );
};

export default App;
