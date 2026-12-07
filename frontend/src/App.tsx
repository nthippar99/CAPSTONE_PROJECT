import { useCallback, useEffect, useState } from 'react'
import AddDeviceForm from './AddDeviceForm'
import { AlertAnalytics, DeviceAnalyticsBars } from './Analytics'
import { deviceStatuses, deviceTypes, isRequestAborted } from './api'
import type { Device } from './api'
import { useAuth } from './AuthContext.tsx'
import type { AuthSession } from './AuthContext.tsx'
import { AuthProvider } from './AuthProvider'
import LoginPage from './LoginPage'
import './App.css'

type LoadState<T> =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; data: T }

function useApiData<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [result, setResult] = useState<{ load: typeof load; state: LoadState<T> }>(
    () => ({ load, state: { kind: 'loading' } }),
  )
  const [retryCount, setRetryCount] = useState(0)
  const state: LoadState<T> = result.load === load ? result.state : { kind: 'loading' }

  useEffect(() => {
    const controller = new AbortController()
    let active = true

    load(controller.signal)
      .then((data) => {
        if (active) setResult({ load, state: { kind: 'ready', data } })
      })
      .catch((error: unknown) => {
        if (!active || isRequestAborted(error)) {
          return
        }
        setResult({
          load,
          state: {
            kind: 'error',
            message:
              error instanceof Error
                ? error.message
                : 'Unable to load data. Please try again.',
          },
        })
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [load, retryCount])

  function reload() {
    setResult({ load, state: { kind: 'loading' } })
    setRetryCount((count) => count + 1)
  }

  return { state, reload }
}

function RequestError({ title, message, retry }: { title: string; message: string; retry: () => void }) {
  return (
    <div className="state-panel error-panel" role="alert">
      <div><strong>{title}</strong><p>{message}</p></div>
      <button type="button" onClick={retry}>Retry</button>
    </div>
  )
}

function Dashboard({ session }: { session: AuthSession }) {
  const { signOut } = useAuth()
  const { api, profile, signal } = session
  const isAdmin = profile.role === 'admin'
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [type, setType] = useState('')
  const loadFilteredDevices = useCallback(
    (requestSignal: AbortSignal) => api.fetchDevices(requestSignal, { search, status, deviceType: type }),
    [api, search, status, type],
  )
  const inventory = useApiData(loadFilteredDevices)
  const fullInventory = useApiData(api.fetchDevices)
  const analytics = useApiData(api.fetchAnalytics)
  const { state } = inventory
  const [addingDevice, setAddingDevice] = useState(false)
  const [registrationNotice, setRegistrationNotice] = useState('')
  const [updatingId, setUpdatingId] = useState<string | null>(null)
  const [statusError, setStatusError] = useState('')
  const devices = fullInventory.state.kind === 'ready' ? fullInventory.state.data : []
  const visibleDevices = state.kind === 'ready' ? state.data : []
  const totals = analytics.state.kind === 'ready' ? analytics.state.data : null
  const hasFilters = Boolean(search.trim() || status || type)

  function onRegistered() {
    if (signal.aborted) return
    setAddingDevice(false)
    setRegistrationNotice('Device registered successfully.')
    inventory.reload()
    fullInventory.reload()
    analytics.reload()
  }

  async function changeStatus(device: Device) {
    if (updatingId) return
    const nextStatus = device.status === 'online' ? 'offline' : 'online'
    setUpdatingId(device.device_id)
    setStatusError('')
    setRegistrationNotice('')
    try {
      await api.updateDeviceStatus(device.device_id, nextStatus)
      if (signal.aborted) return
      setRegistrationNotice(`Device marked ${nextStatus}.`)
      inventory.reload()
      fullInventory.reload()
      analytics.reload()
    } catch (error: unknown) {
      if (!signal.aborted) {
        setStatusError(error instanceof Error ? error.message : 'Could not update status.')
      }
    } finally {
      if (!signal.aborted) setUpdatingId(null)
    }
  }

  return (
    <div className="dashboard-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">N</span>
          <span>NetPulse</span>
        </div>
        <div className="dashboard-session">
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
          <span className="account-label"><strong>{profile.username}</strong> ({profile.role})</span>
          <button className="dashboard-button" type="button" onClick={signOut}>Log out</button>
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
            <strong>{totals?.total_devices ?? '--'}</strong>
            <span>Registered inventory</span>
          </article>
          <article className="metric-card metric-online">
            <p>Online Devices</p>
            <strong>{totals?.online_count ?? '--'}</strong>
            <span>Reporting online</span>
          </article>
          <article className="metric-card metric-offline">
            <p>Offline Devices</p>
            <strong>{totals?.offline_count ?? '--'}</strong>
            <span>Currently offline</span>
          </article>
        </section>

        <section className="analytics-section" aria-labelledby="device-analytics-title">
          <div className="section-heading">
            <div>
              <h2 id="device-analytics-title">Device Analytics</h2>
              <p>Online and offline devices by type across the full inventory</p>
            </div>
          </div>
          {fullInventory.state.kind === 'loading' && <p className="analytics-empty" role="status">Loading device analytics...</p>}
          {fullInventory.state.kind === 'error' && (
            <RequestError title="Could not load device analytics" message={fullInventory.state.message} retry={fullInventory.reload} />
          )}
          {fullInventory.state.kind === 'ready' && <DeviceAnalyticsBars devices={fullInventory.state.data} />}
        </section>

        <section className="analytics-section" aria-labelledby="alert-analytics-title">
          <div className="section-heading">
            <div>
              <h2 id="alert-analytics-title">Alert Analytics</h2>
              <p>Alert totals, repeat activity, and the latest alert per device</p>
            </div>
          </div>
          {analytics.state.kind === 'loading' && <p className="analytics-empty" role="status">Loading alert analytics...</p>}
          {analytics.state.kind === 'error' && (
            <RequestError title="Could not load alert analytics or device totals" message={analytics.state.message} retry={analytics.reload} />
          )}
          {totals && <AlertAnalytics analytics={totals} devices={devices} />}
        </section>

        <section className="inventory-section" aria-labelledby="inventory-title">
          <div className="section-heading">
            <div>
              <h2 id="inventory-title">All devices</h2>
              <p>Inventory records from the device API</p>
            </div>
            <div className="inventory-actions">
              {state.kind === 'ready' && (
                <span className="record-count">
                  {hasFilters && totals
                    ? `${visibleDevices.length} of ${totals.total_devices} records`
                    : `${visibleDevices.length} records`}
                </span>
              )}
              {isAdmin && <button
                className="dashboard-button primary-button"
                type="button"
                aria-expanded={addingDevice}
                aria-controls={addingDevice ? 'add-device-form' : undefined}
                onClick={() => {
                  setRegistrationNotice('')
                  setAddingDevice(true)
                }}
              >
                Add Device
              </button>}
            </div>
          </div>
          {registrationNotice && <p className="registration-notice" role="status">{registrationNotice}</p>}
          {statusError && <p className="form-error" role="alert">{statusError}</p>}
          {isAdmin && addingDevice && <AddDeviceForm registerDevice={api.registerDevice}
            onRegistered={onRegistered} onCancel={() => setAddingDevice(false)} />}

          <div className="control-row inventory-filters" role="group" aria-label="Inventory filters">
            <label>
              Search devices
              <input type="search" value={search} maxLength={100} onChange={(event) => setSearch(event.target.value)} />
            </label>
            <label>
              Status
              <select value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="">All statuses</option>
                {deviceStatuses.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>
              Type
              <select value={type} onChange={(event) => setType(event.target.value)}>
                <option value="">All types</option>
                {deviceTypes.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <button
              className="dashboard-button"
              type="button"
              disabled={!search && !status && !type}
              onClick={() => {
                setSearch('')
                setStatus('')
                setType('')
              }}
            >
              Clear Filters
            </button>
          </div>

          {state.kind === 'loading' && (
            <div className="state-panel" role="status" aria-live="polite">
              <span className="loading-indicator" aria-hidden="true" />
              Loading device inventory...
            </div>
          )}

          {state.kind === 'error' && (
            <RequestError title="Could not load devices" message={state.message} retry={inventory.reload} />
          )}

          {state.kind === 'ready' && !hasFilters && visibleDevices.length === 0 && (
            <div className="state-panel empty-panel" role="status">
              No devices are registered yet.
            </div>
          )}

          {state.kind === 'ready' && hasFilters && visibleDevices.length === 0 && (
            <div className="state-panel empty-panel" role="status">
              No devices match the current search and filters.
            </div>
          )}

          {state.kind === 'ready' && visibleDevices.length > 0 && (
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
                    {isAdmin && <th scope="col">Actions</th>}
                  </tr>
                </thead>
                <tbody>
                  {visibleDevices.map((device) => (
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
                      {isAdmin && <td>
                        <button className="dashboard-button" type="button" disabled={updatingId !== null}
                          aria-label={`Mark ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}
                          onClick={() => void changeStatus(device)}>
                          {updatingId === device.device_id ? 'Updating...' : 'Change status'}
                        </button>
                      </td>}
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

function AuthenticatedApp() {
  const { session } = useAuth()
  return session ? <Dashboard session={session} /> : <LoginPage />
}

function App() {
  return <AuthProvider><AuthenticatedApp /></AuthProvider>
}

export default App
