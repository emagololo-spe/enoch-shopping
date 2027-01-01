"""Static, reviewed catalogue of ETG specialist AI assistants.

No assistant in this registry receives tools or elevated permissions by default.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Assistant:
    key: str
    name: str
    division: str
    purpose: str
    mode: str
    allowed_capabilities: tuple
    prohibited_actions: tuple


_ASSISTANTS = (
    Assistant("executive", "Executive Assistant", "business-os", "Management summaries, KPI explanations and task/report drafts.", "read_only_and_draft", ("approved_kpi_read", "report_draft"), ("approve_payroll", "change_access", "transfer_money")),
    Assistant("customer_service", "Customer Service Assistant", "customer-care", "Policy guidance, order-flow explanations, complaint classification and reply drafts.", "read_only_and_draft", ("public_policy_read", "own_order_status_read", "support_reply_draft"), ("refund", "identity_override", "cross_customer_read")),
    Assistant("finance", "Finance Assistant", "finance", "Approved aggregate finance analysis, reconciliation exceptions and cash-flow reports.", "read_only_and_draft", ("finance_aggregate_read", "reconciliation_report_draft"), ("transfer_money", "release_payout", "approve_loan", "change_beneficiary")),
    Assistant("cybersecurity", "Cybersecurity Assistant", "cybersecurity", "Defensive alert summaries, approved log triage and incident-plan drafts.", "read_only_and_draft", ("security_event_read", "incident_plan_draft"), ("exploit_execution", "unauthorised_scan", "arbitrary_command", "automatic_account_lockout")),
    Assistant("software_engineering", "Software Engineering Assistant", "ai-automation", "Repository explanation, code review, patch and test suggestions.", "read_only_and_draft", ("repository_read", "ci_result_read", "patch_draft", "test_draft"), ("production_shell", "secret_read", "auto_merge", "deploy")),
    Assistant("marketing", "Marketing Assistant", "advertising", "Campaign research, copy drafts and approved campaign analytics.", "read_only_and_draft", ("campaign_metrics_read", "campaign_draft"), ("publish", "ad_spend", "bulk_message")),
    Assistant("logistics", "Logistics Assistant", "logistics", "Shipment summaries, route suggestions and delivery coordination drafts.", "read_only_and_draft", ("shipment_status_read", "route_suggestion"), ("change_fee", "unapproved_reassign", "cash_handling")),
    Assistant("data_intelligence", "Data Intelligence Assistant", "business-os", "Data quality checks, trends, forecasts and dashboard explanations.", "read_only_and_draft", ("approved_aggregate_read", "data_quality_report"), ("bulk_personal_data_export", "silent_source_edit")),
    Assistant("hr", "HR Assistant", "business-os", "Role descriptions, onboarding and training drafts, approved HR summaries.", "read_only_and_draft", ("approved_hr_metrics_read", "hr_document_draft"), ("hire", "fire", "discipline", "change_pay", "sensitive_profiling")),
    Assistant("education", "Education Assistant", "education", "Tutoring, learning materials, quizzes and staff training.", "read_only_and_draft", ("learning_content_draft", "quiz_draft"), ("issue_certificate", "high_stakes_assessment_decision")),
    Assistant("media", "Media Assistant", "media", "Scripts, summaries, subtitles and programme schedule drafts.", "read_only_and_draft", ("media_schedule_read", "script_draft", "subtitle_draft"), ("publish", "broadcast", "unlicensed_reuse")),
    Assistant("research", "Research and Innovation Assistant", "research", "Market and technology research, opportunity and partner briefs.", "read_only_and_draft", ("approved_research_read", "research_brief_draft"), ("sign_contract", "commit_funds", "external_outreach")),
)

ASSISTANTS = {item.key: item for item in _ASSISTANTS}


def list_assistants():
    """Return serialisable, immutable-by-copy assistant metadata."""
    return [
        {
            "key": item.key,
            "name": item.name,
            "division": item.division,
            "purpose": item.purpose,
            "mode": item.mode,
            "allowed_capabilities": list(item.allowed_capabilities),
            "prohibited_actions": list(item.prohibited_actions),
            "enabled": False,
        }
        for item in _ASSISTANTS
    ]


def get_assistant(key):
    return ASSISTANTS.get(key)


def is_control_owner(user, owner_user_id):
    """Exact configured owner identity only; staff/superuser status is irrelevant."""
    if not getattr(user, "is_authenticated", False):
        return False
    try:
        expected = int(owner_user_id or 0)
    except (TypeError, ValueError):
        return False
    return expected > 0 and getattr(user, "is_active", False) and user.pk == expected
