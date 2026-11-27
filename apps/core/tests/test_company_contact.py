import uuid

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.companies.models import CompanyProfile
from apps.core.authentication import StatelessJWTUser

pytestmark = pytest.mark.django_db


def _client(role: str = "SERVICE", scopes: tuple[str, ...] = ("profile:read_internal",)) -> APIClient:
    payload = {
        "sub": str(uuid.uuid4()),
        "role": role,
        "scope": " ".join(scopes),
        "is_active": True,
    }
    user = StatelessJWTUser(payload)
    client = APIClient()
    client.force_authenticate(user=user, token=payload)
    return client


def test_internal_company_contact_requires_auth():
    response = APIClient().get(f"/api/v1/profiles/internal/companies/{uuid.uuid4()}/contact")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_internal_company_contact_rejects_student_caller():
    client = _client(role="STUDENT", scopes=("profile:company:read_public",))
    response = client.get(f"/api/v1/profiles/internal/companies/{uuid.uuid4()}/contact")
    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_internal_company_contact_returns_unmasked_details_for_internal_service():
    company_user_id = uuid.uuid4()
    CompanyProfile.objects.create(
        user_id=company_user_id,
        nit="900123456-7",
        business_name="Acme Tech SAS",
        economic_sector="Tecnología",
        description="Desarrollo de software empresarial.",
        contact_name="Laura Gómez",
        contact_email="contacto@acme.co",
        contact_phone="+57 310 555 0199",
    )

    response = _client().get(f"/api/v1/profiles/internal/companies/{company_user_id}/contact")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "user_id": str(company_user_id),
        "business_name": "Acme Tech SAS",
        "contact_info": {
            "name": "Laura Gómez",
            "email": "contacto@acme.co",
            "phone": "+57 310 555 0199",
        },
    }


def test_internal_company_contact_returns_404_when_missing():
    response = _client().get(f"/api/v1/profiles/internal/companies/{uuid.uuid4()}/contact")
    assert response.status_code == status.HTTP_404_NOT_FOUND
