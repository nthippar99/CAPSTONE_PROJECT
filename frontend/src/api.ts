export const deviceTypes = ['router', 'switch', 'server'] as const
export const deviceStatuses = ['online', 'offline'] as const

type DeviceType = typeof deviceTypes[number]
type DeviceStatus = typeof deviceStatuses[number]

export type Device = {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: DeviceStatus
}

type DeviceCreate = Pick<Device, 'name' | 'ip_address' | 'status'> & {
  device_type: DeviceType
}

type DeviceAlertCount = { device_id: string; alert_count: number }
type Alert = { device_id: string; message: string; timestamp: string }

export type DeviceAnalytics = {
  total_devices: number
  online_count: number
  offline_count: number
  counts_by_type: Record<string, number>
  counts_by_status: Record<string, number>
  total_alerts: number
  alert_counts_per_device: DeviceAlertCount[]
  repeated_alert_devices: DeviceAlertCount[]
  latest_alerts: Alert[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function isDeviceType(value: unknown): value is DeviceType {
  return deviceTypes.some((type) => type === value)
}

export function isDeviceStatus(value: unknown): value is DeviceStatus {
  return deviceStatuses.some((status) => status === value)
}

function isDevice(value: unknown): value is Device {
  return isRecord(value) &&
    typeof value.device_id === 'string' &&
    typeof value.name === 'string' &&
    typeof value.device_type === 'string' &&
    typeof value.ip_address === 'string' &&
    isDeviceStatus(value.status)
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isCountMap(value: unknown): value is Record<string, number> {
  return isRecord(value) && Object.values(value).every(isCount)
}

function isAlertCount(value: unknown): value is DeviceAlertCount {
  return isRecord(value) && typeof value.device_id === 'string' && isCount(value.alert_count)
}

function isAlert(value: unknown): value is Alert {
  return isRecord(value) &&
    typeof value.device_id === 'string' &&
    typeof value.message === 'string' &&
    typeof value.timestamp === 'string' &&
    Number.isFinite(Date.parse(value.timestamp))
}

function isAnalytics(value: unknown): value is DeviceAnalytics {
  return isRecord(value) &&
    isCount(value.total_devices) &&
    isCount(value.online_count) &&
    isCount(value.offline_count) &&
    isCountMap(value.counts_by_type) &&
    isCountMap(value.counts_by_status) &&
    isCount(value.total_alerts) &&
    Array.isArray(value.alert_counts_per_device) && value.alert_counts_per_device.every(isAlertCount) &&
    Array.isArray(value.repeated_alert_devices) && value.repeated_alert_devices.every(isAlertCount) &&
    Array.isArray(value.latest_alerts) && value.latest_alerts.every(isAlert)
}

async function fetchJson(path: string, label: string, signal: AbortSignal): Promise<unknown> {
  const response = await fetch(path, { headers: { Accept: 'application/json' }, signal })
  if (!response.ok) throw new Error(`The ${label} API returned HTTP ${response.status}.`)
  return response.json()
}

export async function fetchDevices(signal: AbortSignal): Promise<Device[]> {
  const payload = await fetchJson('/devices', 'device', signal)
  if (!Array.isArray(payload) || !payload.every(isDevice)) {
    throw new Error('The device API returned an unexpected response.')
  }
  return payload
}

export async function fetchAnalytics(signal: AbortSignal): Promise<DeviceAnalytics> {
  const payload = await fetchJson('/analytics/devices', 'analytics', signal)
  if (!isAnalytics(payload)) {
    throw new Error('The analytics API returned an unexpected response.')
  }
  return payload
}

export async function registerDevice(device: DeviceCreate): Promise<void> {
  const response = await fetch('/devices', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(device),
  })
  if (response.status === 422) {
    throw new Error('Check the device name and enter a valid IPv4 address.')
  }
  if (!response.ok) throw new Error(`Registration failed (HTTP ${response.status}).`)
}
