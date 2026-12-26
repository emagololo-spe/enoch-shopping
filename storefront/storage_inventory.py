"""Read-only inventory of FileField references and measurable local media usage.

The inventory never exposes stored names, paths, signed URLs, or object contents.
Remote object sizes are deliberately not fetched: provider metrics are a separate
integration and should not trigger thousands of per-object network requests.
"""
import os

from django.apps import apps
from django.core.files.storage import FileSystemStorage
from django.db import models


DEFAULT_SCAN_LIMIT = 5000


def build_storage_inventory(scan_limit=DEFAULT_SCAN_LIMIT):
    """Return bounded database-backed file inventory and local size measurements."""
    remaining = max(0, int(scan_limit))
    rows = []
    total_references = 0
    total_scanned = 0
    total_size_bytes = 0
    total_missing_local = 0
    unknown_size_fields = 0
    scan_limit_reached = False

    for model in apps.get_models():
        if model._meta.proxy or model._meta.abstract:
            continue
        for field in model._meta.get_fields():
            if not isinstance(field, models.FileField):
                continue

            queryset = model._base_manager.all()
            queryset = queryset.exclude(**{field.name: ""}).exclude(
                **{f"{field.name}__isnull": True}
            )
            reference_count = queryset.count()
            storage = field.storage
            is_local = isinstance(storage, FileSystemStorage)
            scanned = 0
            size_bytes = 0
            missing_local = 0

            if reference_count and is_local and remaining:
                names = queryset.values_list(field.attname, flat=True)[:remaining]
                for stored_name in names:
                    if not stored_name:
                        continue
                    scanned += 1
                    try:
                        stored_path = storage.path(stored_name)
                        if os.path.isfile(stored_path):
                            size_bytes += os.path.getsize(stored_path)
                        else:
                            missing_local += 1
                    except (OSError, ValueError, NotImplementedError):
                        missing_local += 1
                remaining -= scanned
                total_scanned += scanned
                total_size_bytes += size_bytes
                total_missing_local += missing_local
                if scanned < reference_count and remaining == 0:
                    scan_limit_reached = True
            elif reference_count and is_local and not remaining:
                scan_limit_reached = True
            elif reference_count and not is_local:
                unknown_size_fields += 1

            if is_local:
                size_status = (
                    "measured"
                    if scanned == reference_count
                    else "bounded_sample"
                )
                backend_label = "Local filesystem"
            else:
                size_status = "provider_metrics_unavailable"
                backend_label = storage.__class__.__name__

            rows.append({
                "app_label": model._meta.app_label,
                "model_label": model._meta.verbose_name.title(),
                "field_label": str(field.verbose_name).title(),
                "reference_count": reference_count,
                "backend_label": backend_label,
                "size_bytes": size_bytes if is_local else None,
                "scanned_count": scanned,
                "missing_local_count": missing_local,
                "size_status": size_status,
            })
            total_references += reference_count

    rows.sort(key=lambda row: (
        row["app_label"], row["model_label"], row["field_label"]
    ))
    return {
        "rows": rows,
        "summary": {
            "file_field_count": len(rows),
            "file_reference_count": total_references,
            "scanned_file_count": total_scanned,
            "measured_local_size_bytes": total_size_bytes,
            "missing_local_file_count": total_missing_local,
            "remote_fields_without_size_metrics": unknown_size_fields,
            "scan_limit": max(0, int(scan_limit)),
            "scan_limit_reached": scan_limit_reached,
        },
    }
