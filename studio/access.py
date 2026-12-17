from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import FieldDoesNotExist
from django.db.models import Q
from django.shortcuts import get_object_or_404

from .models import DataAccess


def accessible(queryset, user, permission=DataAccess.VIEW):
    if user.is_superuser:
        return queryset
    try:
        queryset.model._meta.get_field("owner")
    except FieldDoesNotExist:
        return queryset
    content_type = ContentType.objects.get_for_model(queryset.model)
    grants = DataAccess.objects.filter(
        user=user,
        content_type=content_type,
        permission__in=([DataAccess.VIEW, DataAccess.EDIT]
                        if permission == DataAccess.VIEW else [DataAccess.EDIT]),
    ).values("object_id")
    scope = Q(owner=user) | Q(pk__in=grants)
    if queryset.model._meta.label_lower == "studio.sidargumen":
        from .models import SidPerkara
        scope |= Q(perkara_id__in=accessible(
            SidPerkara.objects.all(), user, permission).values("pk"))
    return queryset.filter(scope).distinct()


def get_accessible_or_404(queryset, user, pk, permission=DataAccess.VIEW):
    return get_object_or_404(accessible(queryset, user, permission), pk=pk)


def grantable_models():
    from analytics.models import AnalysisHistory
    from .models import (AdatDampak, AdatFpic, AdatIstilah, JurnalNaskah, Manuskrip,
                         PolPeristiwa, PolRegulasi, Rujukan, SidPerkara, SidPreseden)

    return {
        model._meta.label_lower: model for model in (
            Manuskrip, JurnalNaskah, AnalysisHistory, Rujukan, PolRegulasi, PolPeristiwa,
            AdatIstilah, AdatDampak, AdatFpic, SidPerkara, SidPreseden,
        )
    }
