import { describe, expect, it, vi, afterEach } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import TopBar from '../components/TopBar'
import AgentFeed from '../components/AgentFeed'
import SupplyPanel from '../components/SupplyPanel'
import SupplyDialog from '../components/SupplyDialog'

afterEach(() => cleanup())

const SAMPLE_WORLD = {
  districts: [
    { code: 'BLR', name: 'Bengaluru', lat: 12.97, lon: 77.59 },
    { code: 'MGK', name: 'Madikeri (Kodagu)', lat: 12.42, lon: 75.73 },
  ],
  roads: [{ id: 'BLR-MYS', a: 'BLR', b: 'MYS', km: 145, blocked: false }],
  supply: {
    warehouses: [
      {
        id: 'WH-BLR-01',
        name: 'Bengaluru Central Relief Depot',
        district: 'BLR',
        inventory: {
          water_kits: { label: 'Water Kits', total: 800, reserved: 100, available: 700 },
        },
      },
    ],
    fleet: [{ id: 'TRK-BLR-01', base: 'BLR', kind: 'supply_truck', capacity: 500, status: 'available', free_in_s: 0 }],
    dispatches: [
      {
        id: 'DSP-1',
        vehicle_id: 'TRK-BLR-01',
        warehouse_id: 'WH-BLR-01',
        target_district: 'MGK',
        item_type: 'water_kits',
        quantity: 100,
        route_path: ['BLR', 'CKM', 'MGK'],
        eta_min: 120,
        status: 'rerouted',
        reroute_count: 1,
        reroute_history: [{ reason: 'BLR-MYS closed' }],
      },
    ],
    requests: [],
  },
}

describe('Emergency Dashboard Accessibility & UI', () => {
  it('TopBar shows fallback mode indicator when Google keys are absent', () => {
    render(
      <TopBar
        connected={true}
        llm={{ active: 'rules', providers: [] }}
        services={{ google_maps: { mode: 'local_fallback' } }}
        simulation={{ running: true }}
        onToggleFeed={() => {}}
        onOpenHazard={() => {}}
        onOpenRelief={() => {}}
        onOpenReport={() => {}}
      />,
    )
    expect(screen.getByRole('banner')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: /operations controls/i })).toBeInTheDocument()
    expect(screen.getByText('Fallback mode')).toBeInTheDocument()
  })

  it('AgentFeed announces live updates with aria-live and filters roles', () => {
    const thoughts = [
      {
        id: 'TH-1',
        timestamp: '2026-12-10T10:00:00Z',
        agent: 'Re-Routing Watchdog Agent',
        role: 'Live Route Monitor',
        phase: 'watchdog_reroute',
        summary: 'Re-routed DSP-1 via CKM',
        reasoning: 'BLR-MYS closed',
        provider: 'rules',
      },
      {
        id: 'TH-2',
        timestamp: '2026-12-10T09:59:00Z',
        agent: 'Inventory & Supplier Agent',
        role: 'Regional Stock',
        phase: 'inventory_match',
        summary: 'Matched 100 units from WH-BLR-01',
        reasoning: 'Closest stock',
        provider: 'gemini',
        model: 'gemini-3.5-flash-lite',
      },
    ]
    const { container } = render(<AgentFeed thoughts={thoughts} />)
    const feedList = container.querySelector('[aria-live="polite"]')
    expect(feedList).toBeInTheDocument()
    expect(screen.getByText('Re-routed DSP-1 via CKM')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Watchdog' }))
    expect(screen.getByText('Re-routed DSP-1 via CKM')).toBeInTheDocument()
    expect(screen.queryByText('Matched 100 units from WH-BLR-01')).not.toBeInTheDocument()
  })

  it('SupplyPanel displays rerouted dispatches, warehouses, and watchdog trigger', () => {
    render(<SupplyPanel world={SAMPLE_WORLD} onOpenRequest={() => {}} onOpenHazard={() => {}} onToast={() => {}} />)
    expect(screen.getByText('Bengaluru Central Relief Depot')).toBeInTheDocument()
    expect(screen.getByText('BLR → CKM → MGK')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /run re-routing watchdog check/i })).toBeInTheDocument()
  })

  it('SupplyDialog traps modal semantics, validates quantity bounds, and closes on Escape', () => {
    const onClose = vi.fn()
    render(
      <SupplyDialog
        open={true}
        mode="relief"
        onModeChange={() => {}}
        onClose={onClose}
        world={SAMPLE_WORLD}
        onSubmitted={() => {}}
      />,
    )
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveAttribute('aria-modal', 'true')

    const qtyInput = screen.getByLabelText(/quantity/i)
    fireEvent.change(qtyInput, { target: { value: '0' } })
    fireEvent.submit(dialog.querySelector('form'))
    expect(screen.getByRole('alert')).toHaveTextContent(/between 1 and 5000/i)

    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
