import type { LoginCredentials, UserProfile } from './authTypes'

export const deviceTypes = ['router', 'switch', 'server'] as const
export const deviceStatuses = ['online', 'offline'] as const

type DeviceType = typeof deviceTypes[number]
export type DeviceStatus = typeof deviceStatuses[number]

export type Device = {
  device_id: string
  name: string
  device_type: string
  ip_address: string
  status: DeviceStatus
}

export type DeviceCreate = Pick<Device, 'name' | 'ip_address' | 'status'> & {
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

type ApiPath = '/auth/login' | '/auth/me' | '/devices' | `/devices?${string}` | '/analytics/devices' | `/devices/${string}/status`
type DeviceFilters = { search?: string; status?: string; deviceType?: string }
type RequestOptions = {
  signal: AbortSignal
  method?: 'POST' | 'PATCH'
  body?: unknown
  token?: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export function isRequestAborted(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

async function request(path: ApiPath, { signal, method, body, token }: RequestOptions) {
  const headers = new Headers({ Accept: 'application/json' })
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
      mode: 'same-origin',
      credentials: 'omit',
      redirect: 'error',
      cache: 'no-store',
    })
  } catch (error) {
    if (signal.aborted || isRequestAborted(error)) throw error
    throw new Error('Could not reach NetPulse. Check your connection and try again.')
  }
  if (response.ok) return response
  const message = response.status === 403 ? 'You do not have permission to perform this action.'
    : response.status === 422 ? 'Check the submitted values and try again.'
    : response.status === 409 ? 'That record already exists.'
    : 'NetPulse could not complete the request. Please try again.'
  throw new ApiError(response.status, message)
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch (error) {
    if (isRequestAborted(error)) throw error
    throw new Error('NetPulse returned an unexpected response.')
  }
}

export async function login(credentials: LoginCredentials, signal: AbortSignal): Promise<string> {
  const payload = await readJson(await request('/auth/login', { method: 'POST', body: credentials, signal }))
  if (!isRecord(payload) || payload.token_type !== 'bearer' ||
      typeof payload.access_token !== 'string' || !/^[\w.-]+$/.test(payload.access_token)) {
    throw new Error('NetPulse returned an unexpected sign-in response.')
  }
  return payload.access_token
}

export async function fetchProfile(token: string, signal: AbortSignal): Promise<UserProfile> {
  const payload = await readJson(await request('/auth/me', { token, signal }))
  if (!isRecord(payload) || !isCount(payload.id) || typeof payload.username !== 'string' ||
      (payload.role !== 'admin' && payload.role !== 'viewer') || payload.is_active !== true ||
      typeof payload.created_at !== 'string' || !Number.isFinite(Date.parse(payload.created_at))) {
    throw new Error('NetPulse returned an unexpected profile.')
  }
  return {
    id: payload.id,
    username: payload.username,
    role: payload.role,
    is_active: payload.is_active,
    created_at: payload.created_at,
  }
}

export function createAuthenticatedApi(token: string, sessionSignal: AbortSignal, onUnauthorized: () => void) {
  async function authenticated(path: ApiPath, options: Omit<RequestOptions, 'token' | 'signal'> & {
    signal?: AbortSignal
  } = {}) {
    const signal = options.signal ? AbortSignal.any([sessionSignal, options.signal]) : sessionSignal
    try {
      return await request(path, { ...options, signal, token })
    } catch (error) {
      if (!signal.aborted && error instanceof ApiError && error.status === 401) onUnauthorized()
      throw error
    }
  }

  return {
    async fetchDevices(signal: AbortSignal, filters: DeviceFilters = {}): Promise<Device[]> {
      const params = new URLSearchParams()
      if (filters.search?.trim()) params.set('search', filters.search.trim())
      if (filters.status) params.set('status', filters.status)
      if (filters.deviceType) params.set('device_type', filters.deviceType)
      const query = params.toString()
      const path: ApiPath = query ? `/devices?${query}` : '/devices'
      const payload = await readJson(await authenticated(path, { signal }))
      if (!Array.isArray(payload) || !payload.every(isDevice)) {
        throw new Error('The device API returned an unexpected response.')
      }
      return payload
    },
    async fetchAnalytics(signal: AbortSignal): Promise<DeviceAnalytics> {
      const payload = await readJson(await authenticated('/analytics/devices', { signal }))
      if (!isAnalytics(payload)) throw new Error('The analytics API returned an unexpected response.')
      return payload
    },
    async registerDevice(device: DeviceCreate, signal: AbortSignal): Promise<void> {
      await authenticated('/devices', { method: 'POST', body: device, signal })
    },
    async updateDeviceStatus(deviceId: string, status: DeviceStatus): Promise<void> {
      await authenticated(`/devices/${encodeURIComponent(deviceId)}/status`, {
        method: 'PATCH', body: { status },
      })
    },
  }
}

export type AuthenticatedApi = ReturnType<typeof createAuthenticatedApi>
