from rest_framework import serializers

from .models import MidTermEvaluation


class MidTermEvaluationSerializer(serializers.ModelSerializer):
    advisor = serializers.PrimaryKeyRelatedField(read_only=True)
    advisor_user_id = serializers.IntegerField(source="advisor.user_id", read_only=True)
    advisor_name = serializers.CharField(source="advisor.user.full_name", read_only=True)
    student_number = serializers.CharField(
        source="placement.application.student.student_number", read_only=True
    )

    class Meta:
        model = MidTermEvaluation
        fields = [
            "id",
            "placement",
            "advisor",
            "advisor_user_id",
            "advisor_name",
            "student_number",
            "evaluation_date",
            "comments",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class MidTermEvaluationCreateSerializer(serializers.Serializer):
    placement = serializers.IntegerField(min_value=1)
    evaluation_date = serializers.DateField()
    comments = serializers.CharField(max_length=5000)
