import { render, screen, fireEvent } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { Navbar } from '../components/Navbar';
import { KpiCards } from '../components/KpiCards';
import { LiveFeed } from '../components/LiveFeed';
import { ReviewQueue } from '../components/ReviewQueue';
import { ExplanationDrawer } from '../components/ExplanationDrawer';
import type { RecentPredictionItem, StatsResponse } from '../types/api';

describe('SENTRIX Dashboard Components', () => {
  describe('Navbar', () => {
    it('renders platform branding and active model hash', () => {
      render(
        <Navbar
          health={{ status: 'healthy', service: 'SENTRIX', model_loaded: true, version: '1.0.0' }}
          modelInfo={{
            service: 'SENTRIX',
            model_version: 'v1.0.0',
            checksum_sha256: 'abc1234',
            feature_count: 432,
            thresholds: { review: 0.02, block: 0.4116 },
            test_metrics: {
              test_pr_auc: 0.555,
              test_roc_auc: 0.903,
            },
          }}
        />
      );

      expect(screen.getByText('SENTRIX')).toBeInTheDocument();
      expect(screen.getByText('PROD-SCORING')).toBeInTheDocument();
      expect(screen.getByText('432 features')).toBeInTheDocument();
      expect(screen.getByText(/PR-AUC 0.555/)).toBeInTheDocument();
      expect(screen.getByText('System Ready')).toBeInTheDocument();
    });

    it('displays simulation banner and synthetic drift banner when simulator is running with drift', () => {
      render(
        <Navbar
          simulator={{
            state: 'running',
            rate_per_sec: 10,
            sent: 150,
            total: 5000,
            pass: 1,
            amount_multiplier: 2.5,
            started_at: '2026-11-23T08:00:00Z',
          }}
        />
      );

      expect(screen.getByText('Simulation: replayed held-out test transactions')).toBeInTheDocument();
      expect(screen.getByText(/Synthetic drift active/)).toBeInTheDocument();
    });
  });

  describe('KpiCards', () => {
    it('renders accurate counts, percentages, and latencies from stats response', () => {
      const mockStats: StatsResponse = {
        total_transactions: 1000,
        window_minutes: null,
        counts_by_decision: { approve: 900, review: 70, block: 30 },
        percentages_by_decision: { approve: 90.0, review: 7.0, block: 3.0 },
        amount_by_decision: { approve: 90000, review: 15000, block: 5000 },
        latency_ms: { p50: 12.4, p90: 22.0, p95: 28.1, p99: 45.0, min: 2.0, max: 62.0, avg: 15.0 },
        score_distribution: [
          { bin_start: 0.0, bin_end: 0.1, count: 920, percentage: 92.0 },
          { bin_start: 0.1, bin_end: 0.2, count: 30, percentage: 3.0 },
          { bin_start: 0.2, bin_end: 0.4, count: 20, percentage: 2.0 },
          { bin_start: 0.4, bin_end: 1.0, count: 30, percentage: 3.0 },
        ],
        updated_at: '2026-11-23T08:00:00Z',
      };

      render(<KpiCards stats={mockStats} />);

      expect(screen.getByText('1,000')).toBeInTheDocument();
      expect(screen.getByText(/90.0%/)).toBeInTheDocument();
      expect(screen.getByText(/7.0%/)).toBeInTheDocument();
      expect(screen.getByText(/3.0%/)).toBeInTheDocument();
      expect(screen.getByText('28.1')).toBeInTheDocument();
    });
  });

  describe('LiveFeed & ReviewQueue', () => {
    const mockItems: RecentPredictionItem[] = [
      {
        id: 1,
        transaction_id: 'tx-100',
        score: 0.005,
        decision: 'approve',
        latency_ms: 10.2,
        amount: 50.0,
        reasons: null,
        ts_utc: '2026-11-23T08:00:00Z',
        transaction_dt: 1000,
        model_version: 'v1.0.0',
        source: 'test_sample',
        actual_label: 0,
      },
      {
        id: 2,
        transaction_id: 'tx-101',
        score: 0.085,
        decision: 'review',
        latency_ms: 15.4,
        amount: 450.0,
        reasons: [
          {
            feature: 'card1',
            label: 'Payment Card Number (BIN / Issuer Pool)',
            value: 1234,
            contribution: 0.45,
            direction: 'raises_risk',
          },
        ],
        ts_utc: '2026-11-23T08:00:01Z',
        transaction_dt: 1001,
        model_version: 'v1.0.0',
        source: 'test_sample',
        actual_label: 0,
      },
      {
        id: 3,
        transaction_id: 'tx-102',
        score: 0.85,
        decision: 'block',
        latency_ms: 18.0,
        amount: 1200.0,
        reasons: [
          {
            feature: 'C1',
            label: 'Payment Card Usage Count / Velocity (C1)',
            value: 15,
            contribution: 0.88,
            direction: 'raises_risk',
          },
        ],
        ts_utc: '2026-11-23T08:00:02Z',
        transaction_dt: 1002,
        model_version: 'v1.0.0',
        source: 'test_sample',
        actual_label: 1,
      },
    ];

    it('renders live feed items and responds to item selection', () => {
      const handleSelect = vi.fn();
      render(<LiveFeed items={mockItems} onSelect={handleSelect} />);

      expect(screen.getByText('tx-100')).toBeInTheDocument();
      expect(screen.getByText('tx-101')).toBeInTheDocument();
      expect(screen.getByText('tx-102')).toBeInTheDocument();

      fireEvent.click(screen.getByText('tx-101'));
      expect(handleSelect).toHaveBeenCalledWith(mockItems[1]);
    });

    it('filters review queue by decision tier', () => {
      const handleSelect = vi.fn();
      render(<ReviewQueue items={mockItems} onSelect={handleSelect} />);

      // Default tier is 'review'
      expect(screen.queryByText('tx-100')).not.toBeInTheDocument(); // approve
      expect(screen.getByText('tx-101')).toBeInTheDocument(); // review
      expect(screen.queryByText('tx-102')).not.toBeInTheDocument(); // block

      // Switch filter to 'block'
      fireEvent.click(screen.getByText(/Block \(1\)/));
      expect(screen.getByText('tx-102')).toBeInTheDocument();
      expect(screen.queryByText('tx-101')).not.toBeInTheDocument();
    });
  });

  describe('ExplanationDrawer', () => {
    it('renders TreeSHAP drivers with log-odds impact and disclaimer', () => {
      const itemWithReasons: RecentPredictionItem = {
        id: 2,
        transaction_id: 'tx-101',
        score: 0.125,
        decision: 'review',
        latency_ms: 15.4,
        amount: 450.0,
        reasons: [
          {
            feature: 'card1',
            label: 'Payment Card Number (BIN / Issuer Pool)',
            value: 1234,
            contribution: 0.45,
            direction: 'raises_risk',
          },
          {
            feature: 'TransactionAmt',
            label: 'Transaction Payment Amount (USD)',
            value: 450.0,
            contribution: 0.32,
            direction: 'raises_risk',
          },
        ],
        ts_utc: '2026-11-23T08:00:01Z',
        transaction_dt: 1001,
        model_version: 'v1.0.0',
        source: 'test_sample',
        actual_label: 0,
      };

      const handleClose = vi.fn();
      render(<ExplanationDrawer item={itemWithReasons} onClose={handleClose} />);

      expect(screen.getByText('tx-101')).toBeInTheDocument();
      expect(screen.getByText('Payment Card Number (BIN / Issuer Pool)')).toBeInTheDocument();
      expect(screen.getByText('+0.450 log-odds')).toBeInTheDocument();
      expect(
        screen.getByText(/Key model drivers \(statistical associations, not legal proof of fraud\)/)
      ).toBeInTheDocument();
    });
  });
});
