import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DashboardShell } from '../App';
import { TrafficGridProvider } from '../context/TrafficGridContext';
import {
  SAMPLE_METRICS,
  SAMPLE_PERCEPTION,
  SAMPLE_SCENARIO,
} from '../fixtures/samples';
import type { TrafficGridService } from '../services/apiClient';
import { MockFixtureProvider } from '../services/mockProvider';

describe('TrafficGrid Dashboard UI', () => {
  it('navigates all five pages in mock mode, starts run, approves decision, and labels mock data', async () => {
    const mockService = new MockFixtureProvider();

    render(
      <TrafficGridProvider
        liveService={mockService}
        mockService={mockService}
        initialDataSourceMode="mock"
      >
        <DashboardShell />
      </TrafficGridProvider>
    );

    // Explicit mock badge is visible
    expect(await screen.findByTestId('mock-mode-banner')).toBeInTheDocument();

    // Start mock run from Command Centre
    const startBtn = screen.getByRole('button', { name: /Start Run/i });
    await waitFor(() => expect(startBtn).not.toBeDisabled());
    fireEvent.click(startBtn);

    // Vehicle marker v1 and junctions A..D appear on SVG map
    expect(await screen.findByTestId('vehicle-marker-v1')).toBeInTheDocument();
    expect(screen.getByTestId('junction-node-A')).toBeInTheDocument();
    expect(screen.getByTestId('junction-node-B')).toBeInTheDocument();

    // Approve decision1 directly from Command Centre
    const approveBtn = await screen.findByRole('button', { name: /Approve/i });
    fireEvent.click(approveBtn);
    await waitFor(() => {
      expect(screen.getByText('approved')).toBeInTheDocument();
    });

    // Navigate to CCTV Monitoring
    fireEvent.click(screen.getByRole('button', { name: /CCTV Monitoring/i }));
    expect(
      await screen.findByText(/Prerecorded CCTV Observations Only — Not Live Cameras/i)
    ).toBeInTheDocument();
    expect(screen.getByTestId('video-unavailable-placeholder')).toBeInTheDocument();

    // Navigate to Simulation Lab
    fireEvent.click(screen.getByRole('button', { name: /Simulation Lab/i }));
    expect(await screen.findByText(/24-Edge Telemetry Matrix/i)).toBeInTheDocument();

    // Navigate to Agent & Decision Centre
    fireEvent.click(screen.getByRole('button', { name: /Agent & Decision Centre/i }));
    expect(
      await screen.findByText(/Request upstream metering because the northbound exit is restricted\./i)
    ).toBeInTheDocument();

    // Navigate to Performance Analytics (comparison chart disabled in mock mode)
    fireEvent.click(screen.getByRole('button', { name: /Performance Analytics/i }));
    expect(await screen.findByText(/MOCK MODE — MEASURED METRICS DISABLED/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Mock fixture: no measured runs are available\./i)
    ).toBeInTheDocument();
  });

  it('surfaces backend offline banner when live health check fails and renders measured comparison in live mode', async () => {
    const failingLive: TrafficGridService = {
      isMock: false,
      getHealth: vi.fn().mockRejectedValue(new Error('Connection refused')),
      getScenarios: vi.fn().mockResolvedValue([SAMPLE_SCENARIO]),
      startRun: vi.fn(),
      pauseRun: vi.fn(),
      resumeRun: vi.fn(),
      stopRun: vi.fn(),
      getRunState: vi.fn(),
      getRunEvents: vi.fn(),
      getRunDecisions: vi.fn(),
      decideProposal: vi.fn(),
      getRunMetrics: vi.fn().mockResolvedValue(SAMPLE_METRICS),
      getComparison: vi.fn().mockResolvedValue({
        baseline: {
          active_vehicles: 20,
          completed_trips: 40,
          total_waiting_vehicle_s: 900,
          max_queue_vehicles: 18,
          departed_vehicles: 60,
          pending_departures: 4,
        },
        ai: {
          active_vehicles: 12,
          completed_trips: 52,
          total_waiting_vehicle_s: 520,
          max_queue_vehicles: 10,
          departed_vehicles: 64,
          pending_departures: 0,
        },
        comparable: true,
        warnings: [],
      }),
      getPerception: vi.fn().mockResolvedValue(SAMPLE_PERCEPTION),
    };

    render(
      <TrafficGridProvider liveService={failingLive} initialDataSourceMode="live">
        <DashboardShell />
      </TrafficGridProvider>
    );

    expect(await screen.findByTestId('backend-offline-banner')).toBeInTheDocument();

    // Navigate to Performance Analytics and trigger measured comparison
    fireEvent.click(screen.getByRole('button', { name: /Performance Analytics/i }));
    fireEvent.click(screen.getByRole('button', { name: /Compare Runs/i }));

    expect(await screen.findByText(/Comparable \(Same Scenario\/Seed\)/i)).toBeInTheDocument();
    expect(screen.getByText(/-380 veh·s/i)).toBeInTheDocument();
  });
});
