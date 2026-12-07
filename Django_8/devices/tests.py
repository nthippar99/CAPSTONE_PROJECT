from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .admin import DeviceAdmin
from .models import Device


class DeviceModelTests(TestCase):
    def test_default_status_and_string_representation(self):
        device = Device.objects.create(
            device_id="RTR-001", device_name="Core Router", device_type=Device.DeviceType.ROUTER,
            ip_address="192.168.10.1", location="Chennai",
        )
        self.assertEqual(device.status, Device.Status.ONLINE)
        self.assertEqual(str(device), "RTR-001 - Core Router")
        self.assertIsNotNone(device.created_at)

    def test_device_id_is_unique(self):
        values = {
            "device_id": "RTR-001", "device_name": "Router", "device_type": Device.DeviceType.ROUTER,
            "ip_address": "192.168.10.1", "location": "Chennai",
        }
        Device.objects.create(**values)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Device.objects.create(**values)

    def test_admin_registration(self):
        self.assertIsInstance(admin.site.get_model_admin(Device), DeviceAdmin)


class DashboardTests(TestCase):
    def test_empty_dashboard_and_inventory(self):
        dashboard = self.client.get(reverse("devices:dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.context["totals"], {"total": 0, "online": 0, "offline": 0, "locations": 0})
        self.assertContains(dashboard, "No devices registered yet.")
        inventory = self.client.get(reverse("devices:device_list"))
        self.assertContains(inventory, "No devices registered yet.")
        self.assertContains(inventory, reverse("admin:devices_device_add"))

    def test_counts_search_and_combined_filters(self):
        Device.objects.create(device_id="RTR-001", device_name="Core Router", device_type="Router",
                              ip_address="192.168.10.1", status="Online", location="Chennai")
        Device.objects.create(device_id="SWT-001", device_name="Floor Switch", device_type="Switch",
                              ip_address="192.168.10.2", status="Offline", location="Mumbai")
        dashboard = self.client.get(reverse("devices:dashboard"))
        self.assertEqual(dashboard.context["totals"], {"total": 2, "online": 1, "offline": 1, "locations": 2})

        for search in ("Core", "RTR-001", "192.168.10.1", "Chennai"):
            response = self.client.get(reverse("devices:device_list"), {"search": search})
            self.assertContains(response, "Core Router")
            self.assertNotContains(response, "Floor Switch")

        response = self.client.get(reverse("devices:device_list"), {
            "search": "Mumbai", "device_type": "Switch", "status": "Offline",
        })
        self.assertContains(response, "Floor Switch")
        self.assertNotContains(response, "Core Router")
        response = self.client.get(reverse("devices:device_list"), {"device_type": "Router", "status": "Offline"})
        self.assertContains(response, "No devices match the current filters.")


class DeviceAdminTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_superuser(username="admin-test", email="", password=None)
        self.client.force_login(user)

    def test_admin_create_search_filter_change_and_delete(self):
        values = {
            "device_id": "RTR-900", "device_name": "Test Router", "device_type": "Router",
            "ip_address": "192.168.90.1", "status": "Online", "location": "Chennai",
        }
        response = self.client.post(reverse("admin:devices_device_add"), values)
        self.assertEqual(response.status_code, 302)
        device = Device.objects.get(device_id="RTR-900")
        listing = self.client.get(reverse("admin:devices_device_changelist"), {"q": "RTR-900", "status__exact": "Online"})
        self.assertContains(listing, "Test Router")
        response = self.client.post(reverse("admin:devices_device_change", args=[device.pk]), {**values, "status": "Offline"})
        self.assertEqual(response.status_code, 302)
        device.refresh_from_db()
        self.assertEqual(device.status, "Offline")
        response = self.client.post(reverse("admin:devices_device_delete", args=[device.pk]), {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Device.objects.filter(pk=device.pk).exists())


class SeedDevicesTests(TestCase):
    def test_seed_is_idempotent_and_produces_expected_counts(self):
        first = StringIO()
        second = StringIO()
        call_command("seed_devices", stdout=first)
        call_command("seed_devices", stdout=second)
        self.assertIn("Created: 15; existing: 0; total devices: 15", first.getvalue())
        self.assertIn("Created: 0; existing: 15; total devices: 15", second.getvalue())
        self.assertEqual(Device.objects.filter(status="Online").count(), 11)
        self.assertEqual(Device.objects.filter(status="Offline").count(), 4)
        self.assertEqual(Device.objects.values("location").distinct().count(), 5)
        for device_type in Device.DeviceType.values:
            self.assertEqual(Device.objects.filter(device_type=device_type).count(), 5)

    def test_seed_preserves_existing_and_unrelated_devices(self):
        existing = Device.objects.create(device_id="RTR-001", device_name="Learner Router", device_type="Router",
                                         ip_address="192.0.2.1", status="Offline", location="Existing")
        Device.objects.create(device_id="OTHER-001", device_name="Other Device", device_type="Server",
                              ip_address="192.0.2.2", location="Existing")
        output = StringIO()
        call_command("seed_devices", stdout=output)
        existing.refresh_from_db()
        self.assertEqual(existing.device_name, "Learner Router")
        self.assertEqual(existing.status, "Offline")
        self.assertEqual(existing.ip_address, "192.0.2.1")
        self.assertEqual(Device.objects.count(), 16)
        self.assertIn("Created: 14; existing: 1; total devices: 16", output.getvalue())