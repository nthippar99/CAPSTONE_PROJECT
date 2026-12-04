from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.db.models import AlertRow, DeviceRow


def test_empty_analytics(client):
    response = client.get('/analytics/devices', headers={'X-Request-ID': 'analytics-check'})
    assert response.status_code == 200
    assert response.headers['X-Request-ID'] == 'analytics-check'
    assert response.json() == {
        'total_devices': 0, 'online_devices': 0, 'offline_devices': 0,
        'by_device_type': [], 'total_alerts': 0, 'alerts_per_device': [],
        'repeated_alert_devices': [], 'latest_alerts': [],
    }


def test_analytics_groups_joins_and_latest_alerts(client, sqlite_database):
    _, session_factory = sqlite_database
    router_id, switch_id, orphan_id = uuid4(), uuid4(), uuid4()
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with session_factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=router_id, name='Router', device_type='router', ip_address='192.0.2.1', status='online'),
            DeviceRow(device_id=switch_id, name='Switch', device_type='switch', ip_address='192.0.2.2', status='offline'),
            AlertRow(device_id=router_id, message='first', timestamp=timestamp),
            AlertRow(device_id=router_id, message='second', timestamp=timestamp),
            AlertRow(device_id=orphan_id, message='orphan', timestamp=timestamp),
        ])
    response = client.get('/analytics/devices')
    assert response.status_code == 200
    result = response.json()
    assert (result['total_devices'], result['online_devices'], result['offline_devices'], result['total_alerts']) == (2, 1, 1, 3)
    assert result['by_device_type'] == [
        {'device_type': 'router', 'total': 1, 'online': 1, 'offline': 0},
        {'device_type': 'switch', 'total': 1, 'online': 0, 'offline': 1},
    ]
    assert result['alerts_per_device'] == [
        {'device_id': str(router_id), 'name': 'Router', 'alert_count': 2},
        {'device_id': str(switch_id), 'name': 'Switch', 'alert_count': 0},
    ]
    assert result['repeated_alert_devices'] == result['alerts_per_device'][:1]
    assert len(result['latest_alerts']) == 1
    assert result['latest_alerts'][0]['message'] == 'second'
    assert result['latest_alerts'][0]['timestamp'].endswith('Z')


def test_analytics_groups_statuses_and_selects_latest_timestamp(client, sqlite_database):
    _, session_factory = sqlite_database
    online_id, offline_id = uuid4(), uuid4()
    newest = datetime(2026, 1, 2, tzinfo=timezone.utc)
    with session_factory.begin() as session:
        session.add_all([
            DeviceRow(device_id=online_id, name='Online Router', device_type='router', ip_address='192.0.2.3', status='online'),
            DeviceRow(device_id=offline_id, name='Offline Router', device_type='router', ip_address='192.0.2.4', status='offline'),
            AlertRow(device_id=online_id, message='newest', timestamp=newest),
            AlertRow(device_id=online_id, message='older but inserted later', timestamp=newest - timedelta(days=1)),
        ])

    result = client.get('/analytics/devices').json()
    assert result['by_device_type'] == [
        {'device_type': 'router', 'total': 2, 'online': 1, 'offline': 1},
    ]
    assert len(result['latest_alerts']) == 1
    assert result['latest_alerts'][0]['message'] == 'newest'