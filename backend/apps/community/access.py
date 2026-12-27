"""Membership checks shared by Training Pods and Find Your Pack member endpoints."""
from apps.core.api import ApiError


def require_active_membership(member: dict) -> None:
    if member.get("role") != "admin" and member.get("membership_status") != "active":
        raise ApiError(403, "An active membership is required to access Training Pods and Find Your Pack")
