"""Signal handlers that write AuditLog rows for registered models."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models.fields.files import FieldFile
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .middleware import get_current_actor
from .registry import fields_for, is_registered, label_for

# Cache of pre-save snapshots keyed by id(instance) so we can compute `before`.
_PRE_SAVE: dict[int, dict[str, Any]] = {}


def _snapshot(instance, fields: frozenset[str]) -> dict[str, Any]:
    snap: dict[str, Any] = {}
    meta = instance._meta
    for name in fields:
        try:
            field = meta.get_field(name)
        except Exception:
            field = None
        # FKs & OneToOne → store the underlying _id so we don't pull the related row.
        if field is not None and field.is_relation and (field.many_to_one or field.one_to_one):
            snap[name] = getattr(instance, field.attname, None)
            continue
        try:
            value = getattr(instance, name)
        except Exception:
            continue
        if isinstance(value, Decimal):
            value = str(value)
        elif hasattr(value, "isoformat"):  # datetime / date
            value = value.isoformat()
        elif isinstance(value, FieldFile):
            value = value.name or ""
        snap[name] = value
    return snap


@receiver(pre_save)
def capture_pre_save(sender, instance, **kwargs):
    if not is_registered(sender):
        return
    if not instance.pk:
        # New row → no `before`.
        return
    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return
    _PRE_SAVE[id(instance)] = _snapshot(old, fields_for(sender))


@receiver(post_save)
def write_audit_on_save(sender, instance, created, **kwargs):
    if not is_registered(sender):
        return
    from .models import AuditLog  # local import — apps must be ready

    fields = fields_for(sender)
    after = _snapshot(instance, fields)
    before = _PRE_SAVE.pop(id(instance), {})

    AuditLog.objects.create(
        actor=_actor_or_none(),
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        object_type=label_for(sender),
        object_id=str(instance.pk),
        object_repr=str(instance)[:200],
        before=before,
        after=after,
    )


@receiver(post_delete)
def write_audit_on_delete(sender, instance, **kwargs):
    if not is_registered(sender):
        return
    from .models import AuditLog

    AuditLog.objects.create(
        actor=_actor_or_none(),
        action=AuditLog.Action.DELETE,
        object_type=label_for(sender),
        object_id=str(instance.pk),
        object_repr=str(instance)[:200],
        before=_snapshot(instance, fields_for(sender)),
        after={},
    )


def _actor_or_none():
    actor = get_current_actor()
    if actor is None or not getattr(actor, "is_authenticated", False):
        return None
    return actor
