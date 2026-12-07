from django.core.management.base import BaseCommand

from devices.models import Device

SEED_DEVICES = (
    ("RTR-001", "Chennai Core Router", "Router", "192.168.10.11", "Online", "Chennai"),
    ("RTR-002", "Bengaluru Branch Router", "Router", "192.168.20.11", "Offline", "Bengaluru"),
    ("RTR-003", "Hyderabad Edge Router", "Router", "192.168.30.11", "Online", "Hyderabad"),
    ("RTR-004", "Coimbatore Office Router", "Router", "192.168.40.11", "Online", "Coimbatore"),
    ("RTR-005", "Mumbai Lab Router", "Router", "192.168.50.11", "Offline", "Mumbai"),
    ("SWT-001", "Chennai Core Switch", "Switch", "10.10.10.21", "Online", "Chennai"),
    ("SWT-002", "Bengaluru Floor Switch", "Switch", "10.10.20.21", "Online", "Bengaluru"),
    ("SWT-003", "Hyderabad Branch Switch", "Switch", "10.10.30.21", "Offline", "Hyderabad"),
    ("SWT-004", "Coimbatore Lab Switch", "Switch", "10.10.40.21", "Online", "Coimbatore"),
    ("SWT-005", "Mumbai Access Switch", "Switch", "10.10.50.21", "Online", "Mumbai"),
    ("SRV-001", "Chennai Application Server", "Server", "172.16.10.31", "Online", "Chennai"),
    ("SRV-002", "Bengaluru Database Server", "Server", "172.16.20.31", "Online", "Bengaluru"),
    ("SRV-003", "Hyderabad Backup Server", "Server", "172.16.30.31", "Offline", "Hyderabad"),
    ("SRV-004", "Coimbatore File Server", "Server", "172.16.40.31", "Online", "Coimbatore"),
    ("SRV-005", "Mumbai Monitoring Server", "Server", "172.16.50.31", "Online", "Mumbai"),
)


class Command(BaseCommand):
    help = "Add the Hands-on 8 sample devices without changing existing records."

    def handle(self, *args, **options):
        created_count = 0
        for device_id, device_name, device_type, ip_address, status, location in SEED_DEVICES:
            _, created = Device.objects.get_or_create(
                device_id=device_id,
                defaults={
                    "device_name": device_name,
                    "device_type": device_type,
                    "ip_address": ip_address,
                    "status": status,
                    "location": location,
                },
            )
            created_count += int(created)
        self.stdout.write(
            f"Created: {created_count}; existing: {len(SEED_DEVICES) - created_count}; "
            f"total devices: {Device.objects.count()}"
        )