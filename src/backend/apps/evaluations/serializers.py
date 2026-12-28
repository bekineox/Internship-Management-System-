from rest_framework import serializers

from .models import EvaluationCriterion, EvaluationScore, MidTermEvaluation, SupervisorEvaluation


class EvaluationCriterionSerializer(serializers.ModelSerializer):
    code = serializers.CharField(max_length=50)
    name = serializers.CharField(max_length=150)
    description = serializers.CharField(required=False, allow_blank=True)
    max_score = serializers.DecimalField(max_digits=5, decimal_places=2)
    display_order = serializers.IntegerField(required=False, min_value=0)
    is_active = serializers.BooleanField(required=False)

    class Meta:
        model = EvaluationCriterion
        fields = [
            "id",
            "code",
            "name",
            "description",
            "max_score",
            "display_order",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []


class EvaluationScoreInputSerializer(serializers.Serializer):
    criterion = serializers.IntegerField(min_value=1)
    score = serializers.DecimalField(max_digits=5, decimal_places=2)


class EvaluationScoreSerializer(serializers.ModelSerializer):
    criterion_code = serializers.CharField(source="criterion.code", read_only=True)
    criterion_name = serializers.CharField(source="criterion.name", read_only=True)
    criterion_max_score = serializers.DecimalField(
        source="criterion.max_score",
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = EvaluationScore
        fields = [
            "id",
            "criterion",
            "criterion_code",
            "criterion_name",
            "criterion_max_score",
            "score",
        ]
        read_only_fields = fields


class SupervisorEvaluationSerializer(serializers.ModelSerializer):
    placement = serializers.PrimaryKeyRelatedField(read_only=True)
    supervisor = serializers.PrimaryKeyRelatedField(read_only=True)
    supervisor_name = serializers.CharField(source="supervisor.user.full_name", read_only=True)
    student_number = serializers.CharField(
        source="placement.application.student.student_number", read_only=True
    )
    student_name = serializers.CharField(
        source="placement.application.student.user.full_name", read_only=True
    )
    company_name = serializers.CharField(
        source="placement.application.position.company.name", read_only=True
    )
    scores = EvaluationScoreSerializer(many=True, read_only=True)

    class Meta:
        model = SupervisorEvaluation
        fields = [
            "id",
            "placement",
            "student_number",
            "student_name",
            "company_name",
            "supervisor",
            "supervisor_name",
            "status",
            "evaluation_date",
            "comments",
            "scores",
            "submitted_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SupervisorEvaluationCreateSerializer(serializers.Serializer):
    placement = serializers.IntegerField(min_value=1)
    evaluation_date = serializers.DateField(required=False, allow_null=True)
    comments = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
        default="",
    )
    scores = EvaluationScoreInputSerializer(many=True, required=False)


class SupervisorEvaluationUpdateSerializer(serializers.Serializer):
    evaluation_date = serializers.DateField(required=False, allow_null=True)
    comments = serializers.CharField(required=False, allow_blank=True, max_length=5000)
    scores = EvaluationScoreInputSerializer(many=True, required=False)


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
