"""Compatibility exports for version-specific user adapters."""

from maya.api.users import UserAdapter, V1UserAdapter, V2UserAdapter, get_user_adapter

__all__ = ["UserAdapter", "V1UserAdapter", "V2UserAdapter", "get_user_adapter"]
