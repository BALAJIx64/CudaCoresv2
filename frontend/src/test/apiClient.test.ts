import { describe, expect, it, vi } from 'vitest';
import { SAMPLE_DECISION, SAMPLE_SCENARIO } from '../fixtures/samples';
import { ApiError, RestApiClient } from '../services/apiClient';

describe('RestApiClient', () => {
  it('calls exact API contract endpoints and parses FastAPI detail errors', async () => {
    const fetchMock = vi.fn<typeof fetch>();
    const client = new RestApiClient('http://localhost:8000/api', fetchMock);

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify([SAMPLE_SCENARIO]), { status: 200 })
    );
    const scenarios = await client.getScenarios();
    expect(scenarios).toHaveLength(1);
    expect(fetchMock).toHaveBeenLastCalledWith(
      'http://localhost:8000/api/scenarios',
      expect.objectContaining({ method: 'GET' })
    );

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ ...SAMPLE_DECISION, status: 'approved' }), { status: 200 })
    );
    const updated = await client.decideProposal('run1', 'decision1', { approve: true });
    expect(updated.status).toBe('approved');
    expect(fetchMock).toHaveBeenLastCalledWith(
      'http://localhost:8000/api/runs/run1/decisions/decision1',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ approve: true }),
      })
    );

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Run already active' }), { status: 409 })
    );
    await expect(
      client.startRun({ scenario_id: 'incident_b', mode: 'ai', seed: 42 })
    ).rejects.toEqual(new ApiError(409, 'Run already active'));
  });
});
