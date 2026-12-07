from django.db.models import Count, Q
from django.shortcuts import render

from .models import Device


def dashboard(request):
    totals = Device.objects.aggregate(
        total=Count("pk"),
        online=Count("pk", filter=Q(status=Device.Status.ONLINE)),
        offline=Count("pk", filter=Q(status=Device.Status.OFFLINE)),
        locations=Count("location", distinct=True),
    )
    recent_devices = Device.objects.order_by("-created_at", "device_id")[:5]
    return render(request, "devices/dashboard.html", {"totals": totals, "recent_devices": recent_devices})


def device_list(request):
    search = request.GET.get("search", "").strip()[:100]
    device_type = request.GET.get("device_type", "")
    status = request.GET.get("status", "")
    if device_type not in Device.DeviceType.values:
        device_type = ""
    if status not in Device.Status.values:
        status = ""

    devices = Device.objects.order_by("device_id")
    if search:
        devices = devices.filter(
            Q(device_name__icontains=search) | Q(device_id__icontains=search)
            | Q(ip_address__icontains=search) | Q(location__icontains=search)
        )
    if device_type:
        devices = devices.filter(device_type=device_type)
    if status:
        devices = devices.filter(status=status)

    return render(request, "devices/device_list.html", {
        "devices": devices,
        "search": search,
        "selected_type": device_type,
        "selected_status": status,
        "device_types": Device.DeviceType.choices,
        "statuses": Device.Status.choices,
    })