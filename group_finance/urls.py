from django.urls import path

from payments.cod_views import (
    CODDepositCreateView, CODReconciliationQueueView,
    CODReconciliationApproveView, CODReconciliationRejectView, CODDepositReverseView,
    CODDepositAllocationCreateView, CODDepositAllocationDecisionView,
)

from .payroll_views import (
    EmployeePaymentProfileSelfView, FinancePaymentProfileVerificationView,
    StaffCompensationListCreateView, StaffCompensationApproveView, StaffCompensationDeactivateView,
    PayrollRunListCreateView, PayrollRunApproveView, PayrollLineSettleView,
)
from .payout_destination_views import VerifySellerPayoutDestinationView, VerifyCourierPayoutDestinationView
from .courier_earning_views import CourierEarningFinanceQueueView, CourierEarningHoldResolveView, CourierEarningReviewView, CourierEarningSettleView
from .views import (
    DivisionListView, DeliveryFeePostingView, ExpenseCategoryListView, BudgetListCreateView, FinanceOperationsQueueView, SellerPayoutReviewView, SellerPayoutSettleView,
    BudgetApproveView, SellerSettlementReadinessView, ExpenseListCreateView, ExpenseReviewView,
    ExpenseSettleView, FinanceAuditEventListView, GroupFinanceDashboardView,
    IncomeRecordListCreateView, IncomeRecordReviewView, AssetRecordListCreateView, AssetEventListCreateView, AssetEventReviewView,
    LedgerAccountListCreateView, JournalEntryListCreateView, JournalEntryPostView, LedgerTrialBalanceView, LedgerReconciliationView, LedgerProfitAndLossView, LedgerBalanceSheetView, AccountingPeriodListCreateView, AccountingPeriodCloseView,
)

urlpatterns = [
    path("cod-deposits/", CODDepositCreateView.as_view(), name="cod-central-deposit-create"),
    path("cod-deposits/<int:pk>/reverse/", CODDepositReverseView.as_view(), name="cod-central-deposit-reverse"),
    path("cod-reconciliations/", CODReconciliationQueueView.as_view(), name="cod-reconciliation-queue"),
    path("cod-reconciliations/<int:pk>/allocations/", CODDepositAllocationCreateView.as_view(), name="cod-deposit-allocation-create"),
    path("cod-allocations/<int:pk>/<str:decision>/", CODDepositAllocationDecisionView.as_view(), name="cod-deposit-allocation-decision"),
    path("cod-reconciliations/<int:pk>/approve/", CODReconciliationApproveView.as_view(), name="cod-reconciliation-approve"),
    path("cod-reconciliations/<int:pk>/reject/", CODReconciliationRejectView.as_view(), name="cod-reconciliation-reject"),
    path("payout-destinations/sellers/<int:seller_id>/verify/", VerifySellerPayoutDestinationView.as_view(), name="group-finance-verify-seller-payout-destination"),
    path("payout-destinations/couriers/<int:user_id>/verify/", VerifyCourierPayoutDestinationView.as_view(), name="group-finance-verify-courier-payout-destination"),
    path("delivery-fees/orders/<int:order_id>/post/", DeliveryFeePostingView.as_view(), name="group-finance-delivery-fee-post"),
    path("staff/payment-profile/", EmployeePaymentProfileSelfView.as_view(), name="etg-staff-payment-profile"),
    path("staff/payment-profiles/<int:user_id>/verify/", FinancePaymentProfileVerificationView.as_view(), name="etg-staff-payment-profile-verify"),
    path("staff/compensation/", StaffCompensationListCreateView.as_view(), name="etg-staff-compensation"),
    path("staff/compensation/<int:pk>/approve/", StaffCompensationApproveView.as_view(), name="etg-staff-compensation-approve"),
    path("staff/compensation/<int:pk>/deactivate/", StaffCompensationDeactivateView.as_view(), name="etg-staff-compensation-deactivate"),
    path("payroll/runs/", PayrollRunListCreateView.as_view(), name="etg-payroll-runs"),
    path("payroll/runs/<int:pk>/approve/", PayrollRunApproveView.as_view(), name="etg-payroll-run-approve"),
    path("payroll/lines/<int:pk>/settle/", PayrollLineSettleView.as_view(), name="etg-payroll-line-settle"),
    path("operations/queues/", FinanceOperationsQueueView.as_view(), name="group-finance-operations-queues"),
    path("seller-settlement-readiness/", SellerSettlementReadinessView.as_view(), name="group-finance-seller-settlement-readiness"),
    path("courier-earnings/", CourierEarningFinanceQueueView.as_view(), name="group-finance-courier-earnings"),
    path("courier-earnings/<int:pk>/resolve-hold/", CourierEarningHoldResolveView.as_view(), name="group-finance-courier-earning-resolve-hold"),
    path("courier-earnings/<int:pk>/review/", CourierEarningReviewView.as_view(), name="group-finance-courier-earning-review"),
    path("courier-earnings/<int:pk>/settle/", CourierEarningSettleView.as_view(), name="group-finance-courier-earning-settle"),
    path("seller-payouts/<int:pk>/review/", SellerPayoutReviewView.as_view(), name="group-finance-seller-payout-review"),
    path("seller-payouts/<int:pk>/settle/", SellerPayoutSettleView.as_view(), name="group-finance-seller-payout-settle"),
    path("dashboard/", GroupFinanceDashboardView.as_view(), name="group-finance-dashboard"),
    path("divisions/", DivisionListView.as_view(), name="group-finance-divisions"),
    path("categories/", ExpenseCategoryListView.as_view(), name="group-finance-categories"),
    path("budgets/", BudgetListCreateView.as_view(), name="group-finance-budgets"),
    path("budgets/<int:pk>/approve/", BudgetApproveView.as_view(), name="group-finance-budget-approve"),
    path("expenses/", ExpenseListCreateView.as_view(), name="group-finance-expenses"),
    path("expenses/<int:pk>/review/", ExpenseReviewView.as_view(), name="group-finance-expense-review"),
    path("expenses/<int:pk>/settle/", ExpenseSettleView.as_view(), name="group-finance-expense-settle"),
    path("income/", IncomeRecordListCreateView.as_view(), name="group-finance-income"),
    path("income/<int:pk>/review/", IncomeRecordReviewView.as_view(), name="group-finance-income-review"),
    path("assets/", AssetRecordListCreateView.as_view(), name="group-finance-assets"),
    path("asset-events/", AssetEventListCreateView.as_view(), name="group-finance-asset-events"),
    path("asset-events/<int:pk>/review/", AssetEventReviewView.as_view(), name="group-finance-asset-event-review"),
    path("ledger/accounts/", LedgerAccountListCreateView.as_view(), name="group-finance-ledger-accounts"),
    path("ledger/journals/", JournalEntryListCreateView.as_view(), name="group-finance-journals"),
    path("ledger/journals/<int:pk>/post/", JournalEntryPostView.as_view(), name="group-finance-journal-post"),
    path("ledger/trial-balance/", LedgerTrialBalanceView.as_view(), name="group-finance-trial-balance"),
    path("ledger/profit-and-loss/", LedgerProfitAndLossView.as_view(), name="group-finance-profit-and-loss"),
    path("ledger/balance-sheet/", LedgerBalanceSheetView.as_view(), name="group-finance-balance-sheet"),
    path("ledger/periods/", AccountingPeriodListCreateView.as_view(), name="group-finance-accounting-periods"),
    path("ledger/periods/<int:pk>/close/", AccountingPeriodCloseView.as_view(), name="group-finance-accounting-period-close"),
    path("ledger/reconciliation/", LedgerReconciliationView.as_view(), name="group-finance-ledger-reconciliation"),
    path("audit-events/", FinanceAuditEventListView.as_view(), name="group-finance-audit-events"),
]
