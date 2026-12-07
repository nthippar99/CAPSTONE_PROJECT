import { useState } from 'react'
import type { FormEvent } from 'react'
import { deviceStatuses, deviceTypes, isDeviceStatus, isDeviceType, registerDevice } from './api'

export default function AddDeviceForm({
  onRegistered,
  onCancel,
}: {
  onRegistered: () => void
  onCancel: () => void
}) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const name = String(data.get('name') ?? '').trim()
    const ip_address = String(data.get('ip_address') ?? '').trim()
    const device_type = data.get('device_type')
    const status = data.get('status')
    if (!name || !ip_address || !isDeviceType(device_type) || !isDeviceStatus(status)) {
      setError('All device fields are required.')
      return
    }

    setError('')
    setPending(true)
    try {
      await registerDevice({ name, ip_address, device_type, status })
      onRegistered()
    } catch (error: unknown) {
      setError(error instanceof Error ? error.message : 'Could not register the device.')
    } finally {
      setPending(false)
    }
  }

  return (
    <form className="registration-form" id="add-device-form" onSubmit={submit}>
      <fieldset disabled={pending}>
        <legend>Register a device</legend>
        <div className="control-row">
          <label>Device name<input name="name" required maxLength={100} /></label>
          <label>IPv4 address<input name="ip_address" required placeholder="192.168.1.1" /></label>
          <label>
            Device type
            <select name="device_type">
              {deviceTypes.map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
          </label>
          <label>
            Initial status
            <select name="status" defaultValue="online">
              {deviceStatuses.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
          </label>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="form-actions">
          <button className="dashboard-button primary-button" type="submit">
            {pending ? 'Registering...' : 'Register device'}
          </button>
          <button className="dashboard-button" type="button" onClick={onCancel}>Cancel</button>
        </div>
      </fieldset>
    </form>
  )
}
