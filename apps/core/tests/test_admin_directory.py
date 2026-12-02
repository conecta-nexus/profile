import uuid

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from apps.companies.models import CompanyProfile
from apps.core.authentication import StatelessJWTUser
from apps.students.models import StudentProfile

pytestmark = pytest.mark.django_db

DIRECTORY_URL = "/api/v1/profiles/admin/directory"


def _auth_client(*, role: str, scopes: tuple[str, ...]) -> APIClient:
    payload = {
        "sub": str(uuid.uuid4()),
        "role": role,
        "scope": " ".join(scopes),
        "is_active": True,
    }
    client = APIClient()
    client.force_authenticate(user=StatelessJWTUser(payload), token=payload)
    return client


def test_admin_directory_requires_admin_and_profile_read_all_scope() -> None:
    unauth = APIClient().get(DIRECTORY_URL)
    assert unauth.status_code == status.HTTP_401_UNAUTHORIZED

    student_client = _auth_client(role="STUDENT", scopes=("profile:student:read",))
    assert student_client.get(DIRECTORY_URL).status_code == status.HTTP_403_FORBIDDEN

    admin_missing_scope = _auth_client(role="ADMIN", scopes=("audit:read",))
    assert admin_missing_scope.get(DIRECTORY_URL).status_code == status.HTTP_403_FORBIDDEN


def test_admin_directory_searches_students_and_companies_and_filters_by_user_ids() -> None:
    student_id = uuid.uuid4()
    company_id = uuid.uuid4()

    StudentProfile.objects.create(
        user_id=student_id,
        full_name="Mateo Villamizar Contreras",
        student_code="1152104",
        academic_program="Ingeniería de Sistemas",
        current_semester=8,
        contact_email="mateo@ufps.edu.co",
        contact_phone="3145550111",
    )
    CompanyProfile.objects.create(
        user_id=company_id,
        nit="901402101-1",
        business_name="Andes Cloud Solutions SAS",
        economic_sector="Tecnología",
        description="Consultora cloud.",
        contact_name="Laura Quintero",
        contact_email="talento@andescloud.co",
        contact_phone="3105550401",
    )

    admin_client = _auth_client(role="ADMIN", scopes=("profile:read_all", "audit:read"))

    by_name = admin_client.get(DIRECTORY_URL, {"q": "Mateo"})
    assert by_name.status_code == status.HTTP_200_OK
    assert by_name.json()["results"] == [
        {
            "user_id": str(student_id),
            "profile_type": "STUDENT",
            "display_name": "Mateo Villamizar Contreras",
            "subtitle": "Cód. 1152104 · 8.° sem.",
        }
    ]

    by_nit = admin_client.get(DIRECTORY_URL, {"q": "901402101"})
    assert by_nit.status_code == status.HTTP_200_OK
    assert by_nit.json()["results"] == [
        {
            "user_id": str(company_id),
            "profile_type": "COMPANY",
            "display_name": "Andes Cloud Solutions SAS",
            "subtitle": "NIT 901402101-1 · Tecnología",
        }
    ]

    by_ids = admin_client.get(DIRECTORY_URL, {"user_ids": f"{student_id},{company_id}"})
    assert by_ids.status_code == status.HTTP_200_OK
    assert len(by_ids.json()["results"]) == 2
