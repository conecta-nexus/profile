import uuid

from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.models import CompanyProfile
from apps.consents.models import DataConsent
from apps.core.permissions import (
    HasScope,
    IsAdmin,
    IsAuthenticatedStateless,
    IsInternalServiceOrAdmin,
)
from apps.students.models import StudentProfile


class InternalEligibilityView(APIView):
    """Synchronous internal endpoint consumed by inter-service clients (application microservice).

    Validates student semester eligibility (semesters 6-10), checks Law 1581 Habeas Data consent,
    and returns contact channels upon formal application acceptance (RB-05 / RF06 / RF31).
    """

    permission_classes = [IsAuthenticated, IsInternalServiceOrAdmin]

    def get(self, request, user_id, *args, **kwargs) -> Response:
        try:
            target_uuid = uuid.UUID(str(user_id))
        except (ValueError, TypeError):
            raise ValidationError({"user_id": ["Invalid UUID format."]})

        student = StudentProfile.objects.filter(user_id=target_uuid).first()
        if not student:
            raise NotFound("Student profile not found for the specified user.")

        has_consent = DataConsent.objects.filter(
            user_id=target_uuid,
            is_accepted=True,
        ).exists()

        current_semester = student.current_semester
        is_eligible = bool(has_consent and 6 <= current_semester <= 10)

        response_payload = {
            "user_id": str(target_uuid),
            "is_eligible": is_eligible,
            "current_semester": current_semester,
            "has_consent": has_consent,
            "contact_info": {
                "email": student.contact_email,
                "phone": student.contact_phone,
            },
        }

        return Response(response_payload, status=status.HTTP_200_OK)


class InternalCompanyContactView(APIView):
    """Synchronous internal endpoint returning corporate contact details for RB-05 reveal."""

    permission_classes = [IsAuthenticated, IsInternalServiceOrAdmin]

    def get(self, request, user_id, *args, **kwargs) -> Response:
        try:
            target_uuid = uuid.UUID(str(user_id))
        except (ValueError, TypeError):
            raise ValidationError({"user_id": ["Invalid UUID format."]})

        company = CompanyProfile.objects.filter(user_id=target_uuid).first()
        if not company:
            raise NotFound("Company profile not found for the specified user.")

        response_payload = {
            "user_id": str(target_uuid),
            "business_name": company.business_name,
            "contact_info": {
                "name": company.contact_name,
                "email": company.contact_email,
                "phone": company.contact_phone,
            },
        }
        return Response(response_payload, status=status.HTTP_200_OK)


class AdminProfileDirectoryView(APIView):
    """Administrative directory lookup matching students and companies by name, ID code, or user UUIDs."""

    permission_classes = (IsAuthenticatedStateless, IsAdmin, HasScope("profile:read_all"))

    def get(self, request, *args, **kwargs) -> Response:
        query = str(request.query_params.get("q", "")).strip()
        role_filter = str(request.query_params.get("role", "")).strip().upper()
        if role_filter and role_filter not in {"STUDENT", "COMPANY", "ADMIN"}:
            raise ValidationError({"role": ["Role filter must be STUDENT, COMPANY, or ADMIN."]})

        raw_id_values = [
            *request.query_params.getlist("user_id"),
            *request.query_params.getlist("user_ids"),
        ]
        parsed_user_ids: list[uuid.UUID] = []
        for entry in raw_id_values:
            for part in str(entry).split(","):
                cleaned = part.strip()
                if not cleaned:
                    continue
                try:
                    parsed_user_ids.append(uuid.UUID(cleaned))
                except ValueError as exc:
                    raise ValidationError({"user_ids": [f"Invalid UUID: {cleaned}"]}) from exc

        results: list[dict[str, str]] = []
        if role_filter == "ADMIN":
            return Response({"results": results}, status=status.HTTP_200_OK)

        if role_filter in {"", "STUDENT"}:
            student_qs = StudentProfile.objects.all()
            if parsed_user_ids:
                student_qs = student_qs.filter(user_id__in=parsed_user_ids)
            if query:
                student_qs = student_qs.filter(
                    Q(full_name__icontains=query)
                    | Q(student_code__icontains=query)
                    | Q(academic_program__icontains=query)
                )
            elif not parsed_user_ids:
                student_qs = student_qs[:200]
            for student in student_qs:
                results.append(
                    {
                        "user_id": str(student.user_id),
                        "profile_type": "STUDENT",
                        "display_name": student.full_name,
                        "subtitle": f"Cód. {student.student_code} · {student.current_semester}.° sem.",
                    }
                )

        if role_filter in {"", "COMPANY"}:
            company_qs = CompanyProfile.objects.all()
            if parsed_user_ids:
                company_qs = company_qs.filter(user_id__in=parsed_user_ids)
            if query:
                company_qs = company_qs.filter(
                    Q(business_name__icontains=query)
                    | Q(nit__icontains=query)
                    | Q(contact_name__icontains=query)
                    | Q(economic_sector__icontains=query)
                )
            elif not parsed_user_ids:
                company_qs = company_qs[:200]
            for company in company_qs:
                results.append(
                    {
                        "user_id": str(company.user_id),
                        "profile_type": "COMPANY",
                        "display_name": company.business_name,
                        "subtitle": f"NIT {company.nit} · {company.economic_sector}",
                    }
                )

        return Response({"results": results}, status=status.HTTP_200_OK)
