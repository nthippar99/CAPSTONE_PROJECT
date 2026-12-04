import { useEffect, useState } from 'react'
import './App.css'

type DeviceStatus = 'online' | 'offline'

type Device = {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: DeviceStatus
}

type DashboardState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; devices: Device[] }

function isDevice(value: unknown): value is Device {
  if (typeof value !== 'object' || value === null) return false

  const record = value as Record<string, unknown>
  return (
    typeof record.device_id === 'string' &&
    typeof record.name === 'string' &&
    typeof record.device_type === 'string' &&
    typeof record.ip_address === 'string' &&
    (record.status === 'online' || record.status === 'offline')
  )
}

async function fetchDevices(signal: AbortSignal): Promise<Device[]> {
  const response = await fetch('/devices', {
    headers: { Accept: 'application/json' },
    signal,
  })

  if (!response.ok) {
    throw new Error(`The device API returned HTTP ${response.status}.`)
  }

  const payload: unknown = await response.json()
  if (!Array.isArray(payload) || !payload.every(isDevice)) {
    throw new Error('The device API returned an unexpected response.')
  }

  return payload
}

function App() {
  const [state, setState] = useState<DashboardState>({ kind: 'loading' })
  const [retryCount, setRetryCount] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    fetchDevices(controller.signal)
      .then((devices) => {
        if (active) setState({ kind: 'ready', devices })
      })
      .catch((error: unknown) => {
        if (!active || (error instanceof DOMException && error.name === 'AbortError')) {
          return
        }
        setState({
          kind: 'error',
          message:
            error instanceof Error
              ? error.message
              : 'Unable to load devices. Please try again.',
        })
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [retryCount])

  const devices = state.kind === 'ready' ? state.devices : []
  const onlineCount = devices.filter((device) => device.status === 'online').length
  const offlineCount = devices.filter((device) => device.status === 'offline').length

  return (
    <div className="dashboard-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="NetPulse home">
          <span className="brand-mark" aria-hidden="true">N</span>
          <span>NetPulse</span>
        </a>
        <div className="connection-state" aria-live="polite">
          <span
            className={`connection-dot ${state.kind === 'error' ? 'is-error' : ''}`}
            aria-hidden="true"
          />
          {state.kind === 'loading'
            ? 'Connecting to API'
            : state.kind === 'error'
              ? 'API unavailable'
              : 'API connected'}
        </div>
      </header>

      <main className="dashboard-content" aria-busy={state.kind === 'loading'}>
        <section className="page-heading" aria-labelledby="page-title">
          <div>
            <p className="eyebrow">NETWORK OPERATIONS</p>
            <h1 id="page-title">Device inventory</h1>
            <p className="page-description">
              Current status of registered network equipment.
            </p>
          </div>
          <span className="inventory-label">LIVE INVENTORY</span>
        </section>

        <section className="metrics" aria-label="Device totals">
          <article className="metric-card metric-total">
            <p>Total Devices</p>
            <strong>{state.kind === 'ready' ? devices.length : '--'}</strong>
            <span>Registered inventory</span>
          </article>
          <article className="metric-card metric-online">
            <p>Online Devices</p>
            <strong>{state.kind === 'ready' ? onlineCount : '--'}</strong>
            <span>Reporting online</span>
          </article>
          <article className="metric-card metric-offline">
            <p>Offline Devices</p>
            <strong>{state.kind === 'ready' ? offlineCount : '--'}</strong>
            <span>Currently offline</span>
          </article>
        </section>

        <section className="inventory-section" aria-labelledby="inventory-title">
          <div className="section-heading">
            <div>
              <h2 id="inventory-title">All devices</h2>
              <p>Inventory records from the device API</p>
            </div>
            {state.kind === 'ready' && (
              <span className="record-count">{devices.length} records</span>
            )}
          </div>

          {state.kind === 'loading' && (
            <div className="state-panel" role="status" aria-live="polite">
              <span className="loading-indicator" aria-hidden="true" />
              Loading device inventory...
            </div>
          )}

          {state.kind === 'error' && (
            <div className="state-panel error-panel" role="alert">
              <div>
                <strong>Could not load devices</strong>
                <p>{state.message}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setState({ kind: 'loading' })
                  setRetryCount((count) => count + 1)
                }}
              >
                Retry
              </button>
            </div>
          )}

          {state.kind === 'ready' && devices.length === 0 && (
            <div className="state-panel empty-panel" role="status">
              No devices are registered yet.
            </div>
          )}

          {state.kind === 'ready' && devices.length > 0 && (
            <div className="table-scroll">
              <table>
                <caption className="sr-only">Registered device inventory</caption>
                <thead>
                  <tr>
                    <th scope="col">ID</th>
                    <th scope="col">Name</th>
                    <th scope="col">Type</th>
                    <th scope="col">IP address</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {devices.map((device) => (
                    <tr key={device.device_id}>
                      <td><code className="device-id">{device.device_id}</code></td>
                      <td className="device-name">{device.name}</td>
                      <td><span className="type-label">{device.device_type}</span></td>
                      <td><code>{device.ip_address}</code></td>
                      <td>
                        <span className={`status-badge status-${device.status}`}>
                          <span className="status-dot" aria-hidden="true" />
                          {device.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>
      <footer className="dashboard-footer">
        <span>NETPULSE DEVICE MONITORING</span>
        <span>Data provided by FastAPI</span>
      </footer>
    </div>
  )
}

export default App
