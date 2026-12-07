import { deviceTypes } from './api'
import type { Device, DeviceAnalytics } from './api'

export function DeviceAnalyticsBars({ devices }: { devices: Device[] }) {
  if (!devices.length) {
    return <p className="analytics-empty">No registered devices to chart yet.</p>
  }

  const counts = {
    router: { online: 0, offline: 0 },
    switch: { online: 0, offline: 0 },
    server: { online: 0, offline: 0 },
  }
  for (const { device_type, status } of devices) {
    if (device_type === 'router' || device_type === 'switch' || device_type === 'server') {
      counts[device_type][status] += 1
    }
  }
  const max = Math.max(1, ...deviceTypes.map((type) => counts[type].online + counts[type].offline))

  return (
    <ul className="bar-list" aria-label="Device status counts by type">
      {deviceTypes.map((type) => {
        const { online, offline } = counts[type]
        return (
          <li className="bar-row" key={type}>
            <strong className="type-label">{type}</strong>
            <div className="bar-track" aria-hidden="true">
              <span className="bar-online" style={{ width: `${online / max * 100}%` }} />
              <span className="bar-offline" style={{ width: `${offline / max * 100}%` }} />
            </div>
            <div className="bar-counts">
              <span className="online-count">{online} online</span>
              <span className="offline-count">{offline} offline</span>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

export function AlertAnalytics({
  analytics,
  devices,
}: {
  analytics: DeviceAnalytics
  devices: Device[]
}) {
  const namesById = new Map(devices.map((device) => [device.device_id, device.name]))
  const repeated = analytics.repeated_alert_devices
  return (
    <>
      <dl className="alert-totals">
        <div><dt>Total alerts</dt><dd>{analytics.total_alerts}</dd></div>
        <div><dt>Devices with repeated alerts</dt><dd>{repeated.length}</dd></div>
      </dl>
      <div className="alert-details">
        <section aria-labelledby="repeated-alerts-title">
          <h3 id="repeated-alerts-title">Repeated alerts</h3>
          {repeated.length === 0 ? (
            <p className="analytics-empty">No devices with two or more alerts.</p>
          ) : (
            <div className="table-scroll alert-table">
              <table aria-labelledby="repeated-alerts-title">
                <thead>
                  <tr><th scope="col">Device</th><th scope="col">Alert count</th></tr>
                </thead>
                <tbody>
                  {repeated.map(({ device_id, alert_count }) => (
                    <tr key={device_id}>
                      <td>{namesById.get(device_id) ?? <code>{device_id}</code>}</td>
                      <td>{alert_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <section aria-labelledby="latest-alerts-title">
          <h3 id="latest-alerts-title">Latest alerts</h3>
          {analytics.latest_alerts.length === 0 ? (
            <p className="analytics-empty">No alerts for current devices yet.</p>
          ) : (
            <ul className="latest-alerts">
              {analytics.latest_alerts.map(({ device_id, message, timestamp }) => (
                <li key={device_id}>
                  <strong>{message}</strong>
                  <span>{namesById.get(device_id) ?? <code>{device_id}</code>}</span>
                  <time dateTime={timestamp}>{new Date(timestamp).toLocaleString()}</time>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  )
}
