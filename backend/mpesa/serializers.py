from rest_framework import serializers

from .services import (
    MpesaValidationError,
    normalize_phone_number,
)


class MpesaSTKPushSerializer(serializers.Serializer):
    phone_number = serializers.CharField(
        max_length=20,
        trim_whitespace=True,
    )

    def validate_phone_number(self, value):
        try:
            return normalize_phone_number(value)
        except MpesaValidationError as exc:
            raise serializers.ValidationError(str(exc))