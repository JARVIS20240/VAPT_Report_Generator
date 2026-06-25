"""Registry of models whose mutations should be written to AuditLog.

Each later phase imports `register(Model, fields=[...])` from this module to opt
its models in. Keeping this explicit avoids logging every framework-internal
write (sessions, celery results, etc.).
"""
from __future__ import annotations

from typing import Iterable

from django.db.models import Model

# model_dotted_path → frozenset of field names to capture in before/after dicts.
_REGISTRY: dict[str, frozenset[str]] = {}


def register(model: type[Model], fields: Iterable[str] | None = None) -> None:
    label = f"{model._meta.app_label}.{model.__name__}"
    if fields is None:
        # All concrete fields except auto/foreign-key columns we can't json-encode.
        fields = [
            f.name for f in model._meta.fields
            if not f.auto_created and f.name != "password"
        ]
    _REGISTRY[label] = frozenset(fields)


def is_registered(model: type[Model]) -> bool:
    label = f"{model._meta.app_label}.{model.__name__}"
    return label in _REGISTRY


def fields_for(model: type[Model]) -> frozenset[str]:
    label = f"{model._meta.app_label}.{model.__name__}"
    return _REGISTRY.get(label, frozenset())


def label_for(model: type[Model]) -> str:
    return f"{model._meta.app_label}.{model.__name__}"
